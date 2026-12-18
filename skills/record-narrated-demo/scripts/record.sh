#!/usr/bin/env bash
# Record a bounded take from the already staged desktop.
set -euo pipefail
: "${DISPLAY:?Set DISPLAY to the staged X11 display}"
size=$(xdotool getdisplaygeometry | tr ' ' x)
exec ffmpeg -nostdin -n -loglevel warning -f x11grab -video_size "$size" \
    -framerate 25 -i "$DISPLAY" -t "${1:?duration in seconds}" -an \
    -c:v libx264 -preset veryfast -crf 18 -pix_fmt yuv420p "${2:?output.mp4}"
