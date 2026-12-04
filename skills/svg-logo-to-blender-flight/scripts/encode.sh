#!/usr/bin/env bash
# Encode the rendered loop for the web.
#   encode.sh <out dir from flight.py> [fps]
# Writes in that folder:
#   flight.webm  VP9 with alpha: transparent background, for websites (Chrome, Firefox, Edge)
#   flight.mp4   H.264 on white, BT.709-tagged: for Safari, social media and chat
#   flight.gif   small preview for READMEs and chat
# Prints one JSON line with the sizes, so an agent can check the result.
set -euo pipefail
dir=$(cd "$1" && pwd); fps=${2:-24}
[ -d "$dir/frames" ] || { echo '{"ok": false, "error": "no frames/ folder: run flight.py without --preview-only"}'; exit 1; }
n=$(ls "$dir"/frames/*.png | wc -l)
[ "$n" -gt 1 ] || { echo '{"ok": false, "error": "fewer than 2 frames"}'; exit 1; }
in=(-framerate "$fps" -i "$dir/frames/%04d.png")
ffmpeg -loglevel error -y "${in[@]}" -c:v libvpx-vp9 -pix_fmt yuva420p -b:v 0 -crf 32 -row-mt 1 \
  "$dir/flight.webm"
ffmpeg -loglevel error -y -f lavfi -i "color=white:s=$(ffprobe -v error -select_streams v -show_entries stream=width,height -of csv=s=x:p=0 "$dir/frames/0001.png")" \
  "${in[@]}" -filter_complex "[0][1]overlay=shortest=1,format=yuv420p" \
  -c:v libx264 -crf 20 -movflags +faststart -colorspace bt709 -color_primaries bt709 -color_trc bt709 \
  "$dir/flight.mp4"
ffmpeg -loglevel error -y "${in[@]}" \
  -vf "scale=360:-1:flags=lanczos,split[a][b];[a]palettegen=reserve_transparent=1[p];[b][p]paletteuse" \
  -loop 0 "$dir/flight.gif"
size() { stat -c %s "$1"; }
printf '{"ok": true, "frames": %d, "fps": %d, "webm": "%s", "webm_bytes": %d, "mp4": "%s", "mp4_bytes": %d, "gif": "%s", "gif_bytes": %d}\n' \
  "$n" "$fps" "$dir/flight.webm" "$(size "$dir/flight.webm")" "$dir/flight.mp4" "$(size "$dir/flight.mp4")" \
  "$dir/flight.gif" "$(size "$dir/flight.gif")"
