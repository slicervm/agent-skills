import { writeFile } from "node:fs/promises";
import { chromium } from "playwright";

const [engine, url, ready] = process.argv.slice(2);
if (!["chrome", "chromium"].includes(engine) || !url) {
  console.error("Usage: node chromium-capture.mjs chrome|chromium URL [READY_SELECTOR]");
  process.exit(2);
}

const software = process.env.SWIFTSHADER === "1";
const browser = await chromium.launch({
  channel: engine === "chrome" ? "chrome" : undefined,
  chromiumSandbox: true,
  // Some Playwright versions opt in to software WebGL by default.
  ignoreDefaultArgs: ["--enable-unsafe-swiftshader"],
  args: software ? ["--use-gl=angle", "--use-angle=swiftshader"] : [],
});

try {
  const page = await browser.newPage({ viewport: { width: 1280, height: 720 } });
  page.on("pageerror", error => console.error(error.message));

  if (software) {
    // Probe a blank document so we never claim the application's canvas.
    const renderer = await page.evaluate(() => {
      const gl = document.createElement("canvas").getContext("webgl2");
      if (!gl) return null;
      const ext = gl.getExtension("WEBGL_debug_renderer_info");
      return gl.getParameter(ext ? ext.UNMASKED_RENDERER_WEBGL : gl.RENDERER);
    });
    if (!renderer) throw new Error("WebGL 2 context creation failed");
    console.log("WebGL 2 renderer:", renderer);
  }

  const response = await page.goto(url, { waitUntil: "load" });
  if (response && !response.ok()) throw new Error(`HTTP ${response.status()}`);
  if (ready) await page.locator(ready).waitFor({ state: "visible" });
  await page.waitForFunction(() => document.fonts.status === "loaded");
  await page.screenshot({ path: "page.png" });
  await writeFile("page.dom.html", await page.content());
  console.log(JSON.stringify({ engine, version: browser.version(), title: await page.title() }));
} finally {
  await browser.close();
}
