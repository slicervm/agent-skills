# Headless browser and DOM rendering

Run these commands on the host from the `use-slicer` skill directory. Set
`VM_NAME` to a disposable Ubuntu VM. Check what is installed before adding
packages. The URL must be reachable from the guest. For a local app, run its
server inside the VM and use its guest-local port. The BiDi example uses
`jq` on the host to save a background job ID.

## Choose a browser

- Use the requested browser for compatibility checks. [Google Chrome and
  Chromium](#google-chrome-and-chromium) can render WebGL on the CPU.
- Use [Firefox](#lean-default-official-firefox) for a small install and
  WebDriver BiDi when you need the rendered DOM without Node.js.
- For quick screenshots, Markdown, or scripted clicks, see the companion
  `use-blood-browser` skill. It covers animated pages and Puppeteer over CDP.
- For native windows, desktop input, or VNC, use [headless X11](headless-x11.md)
  and the [desktop walkthrough](https://docs.slicervm.com/examples/agent-desktop/).
  A headless browser alone needs no X server.

For live dashboards and continuous animation, wait for the content you need.
Use a visible result or an application signal set after drawing. A canvas
element, a completed navigation, or an idle network alone cannot establish
that the right frame was captured. Inspect the PNG and check a known DOM value.

## Disk usage

| Route | Clean disk delta | Use when |
|---|---:|---|
| Official Firefox + WebDriver BiDi | 378.8 MiB | Engine-neutral DOM and screenshot evidence; lean default |
| Playwright Chromium headless shell + minimal libraries | 544.8 MiB | Chromium-specific rendering with a smaller install |
| Playwright Chromium + `install-deps` | 651.0 MiB | Convenience matters more than footprint |

These figures were measured in fresh Ubuntu 24.04 arm64 SlicerVMs on
2026-08-08, after removing apt indexes and npm caches. Browser versions,
distribution packages, and architectures will change the result.

Do not select `wkhtmltoimage` merely because it is smaller. Version 0.12.6
added 325.8 MiB in the same test, but failed modern JavaScript syntax, and its
upstream project is archived. It is not a comparable modern-browser result.

## Lean default: official Firefox

Download Mozilla's stable build for the guest architecture. The packages
below cover Ubuntu 22.04 and 24.04.

```bash
slicer vm bg exec "$VM_NAME" --uid 0 --follow -- bash -ec '
  apt-get update -qq
  suffix=
  if apt-cache show libasound2t64 >/dev/null 2>&1; then suffix=t64; fi
  DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    curl xz-utils "libgtk-3-0$suffix" "libasound2$suffix" libx11-xcb1 libdbus-glib-1-2 fonts-liberation
'
slicer vm bg exec "$VM_NAME" --cwd /home/ubuntu --follow -- bash -ec '
  case "$(uname -m)" in
    x86_64) os=linux64 ;;
    aarch64) os=linux64-aarch64 ;;
    *) echo "Unsupported guest architecture" >&2; exit 1 ;;
  esac
  curl -fsSL "https://download.mozilla.org/?product=firefox-latest&os=$os&lang=en-US" \
    -o /tmp/firefox.tar.xz
  tar -xJf /tmp/firefox.tar.xz
  rm /tmp/firefox.tar.xz
'
```

Use Firefox's CLI for a screenshot of a simple page.

```bash
URL=http://127.0.0.1:8080/

slicer vm exec "$VM_NAME" -- mkdir -p /tmp/firefox-profile
slicer vm exec "$VM_NAME" --shell="" -- \
  env -u DISPLAY MOZ_HEADLESS=1 MOZ_WEBRENDER=0 LIBGL_ALWAYS_SOFTWARE=1 \
  /home/ubuntu/firefox/firefox --headless --no-remote --profile /tmp/firefox-profile \
  --window-size 1280,720 --screenshot /tmp/page.png "$URL"

slicer vm cp "$VM_NAME":/tmp/page.png ./page.png
```

The CLI can capture a page before late images or fonts appear. For both
rendered HTML and a screenshot, use WebDriver BiDi on a free loopback
port. The clients wait for navigation to complete. The Python client
allows three extra seconds for assets. Check dynamic results explicitly.
Choose Python 3 (standard library only) or Node.js with a global `WebSocket`.

```bash
# Node.js client (when node is available):
slicer vm cp scripts/firefox-bidi.mjs \
  "$VM_NAME":/tmp/firefox-bidi.mjs

# Python stdlib client (no Node.js required):
slicer vm cp scripts/firefox-bidi.py \
  "$VM_NAME":/tmp/firefox-bidi.py

slicer vm exec "$VM_NAME" -- mkdir -p /tmp/firefox-profile
set -o pipefail
FF=$(slicer vm bg exec "$VM_NAME" --json -- \
  env -u DISPLAY MOZ_HEADLESS=1 MOZ_WEBRENDER=0 LIBGL_ALWAYS_SOFTWARE=1 \
  /home/ubuntu/firefox/firefox --headless --no-remote --profile /tmp/firefox-profile \
  --remote-debugging-port 9222 about:blank \
  | jq -er '.exec_id | select(type == "string" and length > 0)') || exit 1

# Wait for the debugging port to be ready.
slicer vm exec "$VM_NAME" -- 'timeout 10 bash -c "until ss -ltn | grep -q :9222; do sleep 0.1; done"'

# Capture with whichever client is available:
slicer vm exec "$VM_NAME" -- \
  "node /tmp/firefox-bidi.mjs \
     'https://example.com' /tmp/page.dom.html /tmp/page.png"
# or:
slicer vm exec "$VM_NAME" -- \
  "python3 /tmp/firefox-bidi.py \
     'https://example.com' /tmp/page.dom.html /tmp/page.png"

slicer vm cp "$VM_NAME":/tmp/page.png ./page.png
slicer vm cp "$VM_NAME":/tmp/page.dom.html ./page.dom.html
```

The script ends the BiDi session. If Firefox is still running, stop the
job you started with `slicer vm bg kill "$VM_NAME" "$FF" --signal TERM`.
Confirm exit with `slicer vm bg info "$VM_NAME" "$FF"`, then run
`slicer vm bg remove "$VM_NAME" "$FF"`. Keep the unauthenticated endpoint
on guest loopback. Stop Firefox before reusing port 9222 for another browser.

## Google Chrome and Chromium

The [capture script](../scripts/chromium-capture.mjs) uses Playwright to
launch one browser, save the rendered HTML and a 1280×720 PNG, and close
the browser even if a check fails. Run as the guest user with the browser
sandbox enabled. Check for current Node.js LTS and npm in the VM first.
If missing, run `slicer vm bg exec "$VM_NAME" --uid 0 --follow -- arkade system install node`.

```bash
DIR=/home/ubuntu/browser
slicer vm bg exec "$VM_NAME" --follow -- npm install --prefix "$DIR" \
  --ignore-scripts --no-fund --no-audit playwright
slicer vm cp scripts/chromium-capture.mjs "$VM_NAME:$DIR/chromium-capture.mjs"
```

Choose one of the following installations. Keep the same `DIR` and `ENGINE`
for capture. The Chromium headless shell and branded Google Chrome are
[separate Playwright targets](https://playwright.dev/docs/browsers).

### Google Chrome stable on Ubuntu amd64

Check `slicer vm exec "$VM_NAME" -- google-chrome --version` first. Install
Google's amd64 package only if missing on an amd64 guest.

```bash
ENGINE=chrome
slicer vm bg exec "$VM_NAME" --uid 0 --follow -- bash -ec '
  test "$(dpkg --print-architecture)" = amd64
  deb=$(mktemp --suffix=.deb)
  trap "rm -f $deb" EXIT
  curl -fsSL https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb -o "$deb"
  apt-get update -qq
  DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    "$deb" fonts-liberation
'
```

### Playwright Chromium on Ubuntu amd64 or arm64

Use the installed Playwright CLI to fetch the matching headless shell and
its OS dependencies. The default Ubuntu guest user has sudo access.

```bash
ENGINE=chromium
slicer vm bg exec "$VM_NAME" --cwd "$DIR" --follow -- \
  ./node_modules/.bin/playwright install --with-deps --only-shell chromium
```

For a smaller installation, omit `--with-deps` and install only the missing
libraries. For Playwright headless shell 151.0.7922.34 on Ubuntu 24.04 arm64,
this tested set was sufficient.

```bash
slicer vm exec "$VM_NAME" --uid 0 -- \
  "DEBIAN_FRONTEND=noninteractive apt-get update && \
   DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
     libnspr4 libnss3 libatk1.0-0t64 libx11-6 libxcomposite1 \
     libxdamage1 libxext6 libxfixes3 libxrandr2 libgbm1 libxcb1 \
     libxkbcommon0 libasound2t64 libatspi2.0-0t64 fonts-liberation"
```

### Capture the page

Pass a URL and optionally a unique CSS selector to wait for. Use
`--shell=""` to preserve query strings and quoted selectors.

```bash
URL=https://slicervm.com/
slicer vm exec "$VM_NAME" --cwd "$DIR" --shell="" -- \
  node chromium-capture.mjs "$ENGINE" "$URL" h1 &&
  slicer vm cp "$VM_NAME:$DIR/page.png" ./page.png &&
  slicer vm cp "$VM_NAME:$DIR/page.dom.html" ./page.dom.html
```

### WebGL on a CPU-only VM

For trusted content, opt into [SwiftShader](https://chromium.googlesource.com/chromium/src/+/main/docs/gpu/swiftshader.md)
with `SWIFTSHADER=1`. This runs shaders on the CPU with lower security
guarantees. The script checks WebGL 2 on a blank page and prints the renderer.
Check for `SwiftShader`, then verify the application itself. Replace the
example URL and selector with the app's own readiness signal.

```bash
URL=http://127.0.0.1:8080/
slicer vm exec "$VM_NAME" --cwd "$DIR" --env SWIFTSHADER=1 --shell="" -- \
  node chromium-capture.mjs "$ENGINE" "$URL" '[data-ready="true"]' &&
  slicer vm cp "$VM_NAME:$DIR/page.png" ./chart.png &&
  slicer vm cp "$VM_NAME:$DIR/page.dom.html" ./chart.dom.html
```

Each run reuses the output paths. Only copy results from a successful run.
For repeated interactions, keep one browser open and put actions and
assertions before the screenshot. Keep the `finally` block for cleanup.

## Clean and measure

On a disposable VM only, reclaim transient data before measuring disk usage.

```bash
slicer vm exec "$VM_NAME" --uid 0 -- \
  "rm -rf /home/ubuntu/.npm /root/.npm /var/lib/apt/lists/*"
```

When measuring an installation with timestamp markers, do not trust only
`find -newer`: apt packages preserve archive mtimes, so it undercounts newly
created files. Keep the requested mtime result, but use ctime and filesystem
usage for the defensible delta:

```bash
touch /tmp/before
# perform installation
sync
touch /tmp/after

# mtime window: useful, but apt package contents may be missed
find / -xdev -type f -newer /tmp/before ! -newer /tmp/after -printf '%b\n'

# ctime window: captures newly extracted package files
find / -xdev -type f -cnewer /tmp/before ! -cnewer /tmp/after -printf '%b\n'

# compare this before and after as the filesystem-level cross-check
df -B1 --output=used /
```

Sum `%b` values and multiply by 512 for allocated bytes. Use `%s` instead when
apparent file size is required.
