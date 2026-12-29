---
name: use-blood-browser
description: Run Blood Browser in a Slicer microVM for screenshots of static or animated pages, Markdown, DOM extraction, and scripted clicks. Use for Blood Browser CLI tasks or Puppeteer sessions over its Chrome DevTools Protocol (CDP) server.
allowed-tools: Bash
---

# Use Blood Browser in a Slicer microVM

Start with the CLI. It can run JavaScript and click through a page without
Node.js or a server. Use CDP for existing Puppeteer code or to keep a browser
available between commands.

Use `use-slicer` to select a daemon and a suitable Linux VM. Set `VM_NAME` to
its name on the host. These examples use the default Ubuntu guest user.
Keep the browser in a disposable guest without credentials and limit egress
to the destinations needed for the task.

## Install once

Check for an existing install first. The Linux binaries need glibc 2.28+
and AVX2 on x86-64 or `asimddp` on arm64. Check the guest CPU flags if
the [upstream installer](https://github.com/context-dot-dev/blood-browser) refuses to run.

```bash
BB=/home/ubuntu/.local/bin/blood-browser
slicer vm exec "$VM_NAME" -- "$BB" version
```

If missing, install as the guest user. Run the commands below from the host.
For finite installs, `--follow` streams logs and returns the exit status.
Remove completed entries with `slicer vm bg remove "$VM_NAME" EXEC_ID` after checking them.

```bash
slicer vm bg exec "$VM_NAME" --follow -- bash -ec '
  installer=$(mktemp)
  trap "rm -f $installer" EXIT
  curl -fsSL https://raw.githubusercontent.com/context-dot-dev/blood-browser/main/install.sh -o "$installer"
  sh "$installer"
'
slicer vm exec "$VM_NAME" -- "$BB" doctor
```

Our Ubuntu image had zero fonts. If the font count is low or text is missing,
install fonts and recheck. Clang is only needed to rebuild from source.

```bash
slicer vm bg exec "$VM_NAME" --uid 0 --follow -- bash -ec '
  apt-get update -qq
  DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends fonts-liberation fonts-dejavu-core
'
slicer vm exec "$VM_NAME" -- "$BB" doctor
```

## Click a button and read the result

`run` takes an async JavaScript function body with a built-in `page` object.
Use a unique selector. This example opens the React dialog on slicervm.com.

```bash
cat > dialog.js <<'JS'
await page.goto("https://slicervm.com/")
await page.click("nav button:first-child")
return await page.extract({ title: '[role="dialog"] h2' })
JS
slicer vm cp ./dialog.js "$VM_NAME:/home/ubuntu/dialog.js"
slicer vm exec "$VM_NAME" -- "$BB" run dialog.js --allow-origin https://slicervm.com
```

Expect `{"title":"Backed by OpenFaaS Ltd"}`. Check extracted values explicitly.
A missing selector can return `null`, and a click that navigates can return
whilst the old page is still visible.

## Capture a page

Use `--shell=""` to pass JSON, selectors, and URLs as literal arguments.
Use `--wait-for` with a selector that appears when the content is ready.
Try `--viewport 390x844` for a phone layout. The URL must be reachable
from the VM. Loopback addresses refer to the guest.

```bash
URL=https://slicervm.com/
slicer vm exec "$VM_NAME" --shell="" -- "$BB" extract "$URL" --spec '{"title":"h1","about":"p"}'
slicer vm exec "$VM_NAME" --shell="" -- "$BB" markdown "$URL" -o page.md
slicer vm exec "$VM_NAME" --shell="" -- "$BB" screenshot "$URL" --wait-for h1 --viewport 1280x800 -o page.png
slicer vm cp "$VM_NAME:/home/ubuntu/page.png" ./page.png
slicer vm cp "$VM_NAME:/home/ubuntu/page.md" ./page.md
```

### Animated pages, dashboards, and WebGL

Blood waits for a page to settle by default. A continuous render loop can
hit that deadline partway through a frame. If a capture is blank or missing
layers, or Blood reports `page did not settle`, try capturing at load.

```bash
slicer vm exec "$VM_NAME" --shell="" -- "$BB" screenshot "$URL" \
  --wait-until load --viewport 1280x720 -o frame.png
slicer vm cp "$VM_NAME:/home/ubuntu/frame.png" ./frame.png
```

If the app draws after load, add a bounded wait for an application signal,
such as `--wait-function 'document.querySelector("[data-ready=true]") !== null'`
when the app sets that attribute to `true` after drawing. A canvas can exist before
its first frame. Inspect the PNG for the expected content. For diagnostics,
use `render --json --timings --outputs data --script 'document.title'`
with the same URL and wait flags and check `notes` for script timeouts.

For a Chrome or Firefox comparison, see `references/headless-browser.md`
in `use-slicer`. Keep the URL, viewport, and readiness condition the same.

## Drive it with Puppeteer

Keep the unauthenticated control port on guest loopback. Check `slicer vm bg list "$VM_NAME"`
and reuse a known Blood Browser session if appropriate. To start your own,
use `serve --cdp` (plain `serve` starts the rendering API). Save the exec ID.

```bash
set -o pipefail
EX=$(slicer vm bg exec "$VM_NAME" --json -- "$BB" serve --cdp --host=127.0.0.1 --port=9222 \
  | jq -er '.exec_id | select(type == "string" and length > 0)') || exit 1
slicer vm exec "$VM_NAME" -- curl -fsS --retry 5 --retry-connrefused --retry-delay 1 http://127.0.0.1:9222/json/version
```

Check for `webSocketDebuggerUrl` and `blood-browser` in the user agent.
If startup fails, inspect `slicer vm bg logs "$VM_NAME" "$EX"`.
The Puppeteer version below requires Node.js 22.12 or newer. Check the
guest with `slicer vm exec "$VM_NAME" -- node --version`. If needed, run
`slicer vm bg exec "$VM_NAME" --uid 0 --follow -- arkade system install node`.

Run from this skill's directory. [scripts/capture.mjs](scripts/capture.mjs)
connects to the existing server, clicks a selector, waits for a visible result,
prints its text, and disconnects. Omit both selectors for a plain screenshot.

```bash
DIR=/home/ubuntu/bb-skill
slicer vm exec "$VM_NAME" -- mkdir -p "$DIR"
slicer vm cp ./scripts/capture.mjs "$VM_NAME:$DIR/capture.mjs"
slicer vm bg exec "$VM_NAME" --follow -- npm install --prefix "$DIR" --ignore-scripts --no-fund --no-audit puppeteer-core@26.3.0
slicer vm exec "$VM_NAME" --cwd "$DIR" --shell="" -- node capture.mjs \
  https://slicervm.com/ dialog.png 'nav button:first-child' '[role="dialog"] h2'
slicer vm cp "$VM_NAME:$DIR/dialog.png" ./dialog.png
```

Inspect the PNG. Blood Browser has partial CSS, JavaScript, and CDP support.
Use the requested target browser for engine-specific checks.

When finished, stop only the server you started. A wait after TERM can
return a non-zero status. Confirm the process exited before removing its logs.

```bash
slicer vm bg kill "$VM_NAME" "$EX" --signal TERM
slicer vm bg wait "$VM_NAME" "$EX" --timeout 10s
slicer vm bg remove "$VM_NAME" "$EX"
```
