#!/bin/bash
# Tile frames into one JPEG to look at (framing checks, B-roll hunting, picture quality).
# Usage: tools/contact-sheet.sh <video> <out.jpg> <cols> "<vf before scale or 'null'>" <tile_w> <tile_h> <t1> [t2 ...]
#   Times are seconds in <video>. For a stream recording, pass the raw file (seeks are from the file start).
#   Vertical framing check:  tools/contact-sheet.sh final.mp4 out.jpg 8 null 162 288 1 4 9 15 ...
#   (adds a red 3x3 thirds grid). Even sampling of a stretch is easier with a single filter:
#   ffmpeg -ss T -t D -i SRC -vf "fps=4,crop=...,scale=255:144,format=yuvj420p,tile=8x2" -frames:v 1 out.jpg
# Sheets carry no labels yet (ffmpeg now has drawtext, so they could): keep the time list next to the image.
# JPEG output needs format=yuvj420p before tiling.
set -euo pipefail
V="$1"; OUT="$2"; COLS="$3"; PRE="$4"; TW="$5"; TH="$6"; shift 6
TMP=$(mktemp -d); n=0
for t in "$@"; do
  ffmpeg -v error -y -ss "$t" -i "$V" -frames:v 1 -vf "$PRE,scale=$TW:$TH,drawgrid=w=$((TW/3)):h=$((TH/3)):t=1:c=red@0.8,format=yuvj420p" "$TMP/$(printf %03d $n).jpg"; n=$((n+1))
done
ROWS=$(( (n + COLS - 1) / COLS ))
ffmpeg -v error -y -pattern_type glob -i "$TMP/*.jpg" -vf "tile=${COLS}x${ROWS},format=yuvj420p" -frames:v 1 "$OUT"
rm -rf "$TMP"; echo "$OUT ($n frames)"
