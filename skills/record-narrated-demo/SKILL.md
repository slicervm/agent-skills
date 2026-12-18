---
name: record-narrated-demo
description: Record a real graphical Linux application, browser or terminal in a headless Slicer microVM and add an English Kokoro stock voiceover and optional captions. Use for narrated walkthroughs, screencasts and product demos with post-recorded narration.
---

# Record a narrated demo in Slicer

Run the desktop, application, capture, speech synthesis and final render inside a
dedicated headless Slicer microVM. The host controls the run and retrieves the
artifacts. If Slicer is unavailable, report the prerequisite. Never fall back to
recording the host desktop. This workflow captures video only and adds a single
stock voice afterwards. It needs no microphone, speech service or GPU.

## Prepare a fresh guest

Run the shell examples from this skill directory on the host. Check the available
groups and choose one with a Debian or Ubuntu image, Python 3.10–3.13 and enough
room for the app, packages, models and takes. Use a fresh name and keep it for
every command. Only proceed if creation succeeds.

```bash
slicer vm group
group=vm  # replace with a group from the listing
vm="demo-$(date +%s)"
slicer vm add "$group" --name "$vm" --rm --wait
slicer vm exec "$vm" -- 'mkdir -p /tmp/demo'
slicer vm cp -r "$PWD/scripts" "$vm:/tmp/demo/"
slicer vm exec "$vm" -- 'sudo apt-get update &&
  sudo DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
  xvfb xauth fonts-dejavu-core openbox imagemagick xdotool ffmpeg \
  python3-venv curl xterm &&
  bash /tmp/demo/scripts/setup.sh'
```

Setup downloads Python packages and about 338 MiB of checksum-verified Kokoro
model and voice files. It lists the English voices available in the guest.
Reuse that guest for retakes. Once installed, synthesis is local to the VM.

## Stage the application

Give the guest user an authenticated display. Use the same user and DISPLAY
throughout. The fixed display number is private to this fresh VM.

```bash
slicer vm exec "$vm" -- 'touch ~/.Xauthority && chmod 600 ~/.Xauthority &&
  xauth add :99 . "$(mcookie)"'
slicer vm bg exec "$vm" --shell=/bin/bash -- \
  'exec Xvfb :99 -screen 0 1280x720x24 -nolisten tcp -auth "$HOME/.Xauthority"'
slicer vm exec "$vm" -- 'DISPLAY=:99 xdotool getdisplaygeometry'
slicer vm bg exec "$vm" -- env DISPLAY=:99 openbox
```

Wait for the geometry check to succeed before launching windows. For 1080p,
use 1920x1080x24 at startup. The recorder reads the display size. Inspect
`slicer vm bg logs "$vm" EXEC_ID` if a background process fails.

Install or copy the target application and demo data into the guest. Launch
each GUI with `slicer vm bg exec "$vm" -- env DISPLAY=:99` followed by its
executable and arguments. For a web app, run the server inside the VM and
open its guest-local URL in a headed browser with a fresh profile. Dismiss
first-run dialogs before recording. Use sample accounts and check for secrets.

For a reproducible smoke test, launch this terminal instead of the target app.

```bash
slicer vm bg exec "$vm" -- env DISPLAY=:99 xterm -fa Monospace -fs 18 \
  -geometry 80x22 -bg navy -fg white
slicer vm exec "$vm" -- 'DISPLAY=:99 timeout 10s xdotool search --sync --onlyvisible --class XTerm windowactivate --sync'
```

If using captions, leave space at the bottom of the display. Check the
rendered frames to make sure captions leave controls, content and results
visible.

Rehearse the interaction. Inspect the screenshot, confirm focus, send one
action with xdotool and inspect again. Use a fresh host output directory.

```bash
out=$(mktemp -d "$HOME/narrated-demo.XXXXXXXX")
slicer vm exec "$vm" -- 'export DISPLAY=:99; xdotool getactivewindow getwindowname
  import -window root /tmp/stage.png'
slicer vm cp "$vm:/tmp/stage.png" "$out/stage.png"
```

If the user wants to watch or take over, install x11vnc in the guest, set a
password interactively and forward only over loopback in a separate terminal.
Keep the password out of scripts and logs.

```bash
slicer vm exec "$vm" -- 'sudo apt-get install -y --no-install-recommends x11vnc'
slicer vm shell "$vm" --bootstrap 'exec x11vnc -storepasswd'
slicer vm bg exec "$vm" --shell=/bin/bash -- \
  'exec x11vnc -display :99 -localhost -rfbport 5900 -rfbauth "$HOME/.vnc/passwd" -forever -shared'
slicer vm forward "$vm" -L 127.0.0.1:15900:127.0.0.1:5900
```

Connect a VNC viewer to 127.0.0.1:15900. VNC is optional.

## Capture a take

After rehearsal, restore the application to its intended starting state.
Check window focus, running processes and browser caches for anything that
could change the recorded behaviour.

Plan enough time for each action and its explanation.
Start a bounded background recording and save its exec ID. Schedule repeatable
actions in the guest to avoid host round trips. For the terminal example,
run these commands together after confirming the terminal has focus.

```bash
slicer vm bg exec "$vm" -- env DISPLAY=:99 bash /tmp/demo/scripts/record.sh 12 /tmp/take.mp4
slicer vm exec "$vm" -- 'export DISPLAY=:99
  sleep 2
  xdotool type --delay 100 "uname -sr"
  xdotool key Return
  sleep 3
  xdotool type --delay 100 "nproc"
  xdotool key Return'
```

Run `slicer vm bg wait "$vm" EXEC_ID` with the recorder ID before rendering.
Use a new filename for each take. Review frames around the actions and write
short lines that match what actually happened. Leave room at the end for
the last line.

## Narrate and verify

Create `$out/narration.json` on the host. Adapt this terminal example to
the recorded actions. Each `start` is measured in seconds from the first
video frame. Use one English stock voice listed by setup. British voices
start with `bf_` or `bm_` and American voices with `af_` or `am_`.
The default is `bm_lewis`.

```json
{
  "voice": "bm_lewis",
  "cues": [
    {"start": 0.5, "text": "Let's check which Linux kernel is running."},
    {"start": 6, "text": "Now we can count the available processors."}
  ]
}
```

Copy the narration file into the guest and render the take.

```bash
slicer vm cp "$out/narration.json" "$vm:/tmp/demo/narration.json"
slicer vm exec "$vm" -- 'cd /tmp/demo &&
  "${XDG_CACHE_HOME:-$HOME/.cache}/record-narrated-demo/venv/bin/python" \
  scripts/render.py /tmp/take.mp4 narration.json /tmp/final.mp4 --captions &&
  ffprobe -v error -show_entries stream=codec_name,width,height,duration /tmp/final.mp4'
slicer vm cp "$vm:/tmp/final.mp4" "$out/final.mp4"
```

Omit `--captions` for voice only. If lines overlap or overrun the video,
shorten them or adjust their starts and render again. Check for H.264 video
and AAC audio, inspect frames during each cue and check speech timing and
legibility before delivery. Copy out the raw take and cue file if needed.
Stop any VNC forward with Ctrl+C. After verifying the retrieved files, delete
only the disposable VM created for this run with `slicer vm delete "$vm"`.
