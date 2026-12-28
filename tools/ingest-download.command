#!/bin/bash
# Ingest a single video file already on this Mac: a VOD download, a camera or phone file.
# Usage (in the app's Terminal panel, if the backup folder is on a network drive):
#   tools/ingest-download.command 2026-10-18 "Title of the video" ~/Downloads/file.mp4
# The file is MOVED (instant on the same disk) to raw/"<date> <title>.<ext>" and backed up to the brand's
# recordings_dir under the same name. No remux: for a stream recorder's .ts use ingest-sd or ingest-nas.
set -uo pipefail
DATE="${1:?date YYYY-MM-DD}"; TITLE="${2:?stream title, emoji dropped}"; SRC="${3:?downloaded .mp4}"
NAME="$DATE $TITLE"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VARS="$("$ROOT/tools/brand.py" sh)" || { echo "STATUS: FAILED"; exit 1; }; eval "$VARS"   # PROJECTS, RECORDINGS (backup folder), SD_RECORDING, RELABEL
NASDIR="$RECORDINGS"; EXT="$(echo "${SRC##*.}" | tr A-Z a-z)"
STREAM="$PROJECTS/$NAME/work"; RAW="$STREAM/raw"; MP4="$RAW/$NAME.$EXT"   # working files live in work/
MODEL="$ROOT/tools/models/ggml-large-v3-turbo.bin"
mkdir -p "$RAW"
exec > >(tee -a "$STREAM/process.log") 2>&1
step(){ echo; echo "=== [$(date '+%H:%M:%S')] $* ==="; }
die(){ echo "!!! STOPPED: $*"; echo "STATUS: FAILED"; exit 1; }
caffeinate -dimsu -w $$ &

if [ -f "$RAW/.copy-complete" ] && [ -f "$MP4" ]; then
  step "1/4 Already ingested"; ls -l "$RAW"
else
  step "1/4 Source"
  [ -f "$SRC" ] || die "no $SRC"
  mdls -name kMDItemWhereFroms "$SRC" | tr -d '\n '; echo
  ffprobe -v error -show_entries format=duration,size:stream=codec_name,width,height,r_frame_rate,sample_rate -of compact=p=0 "$SRC"
  "$ROOT/tools/source-check.py" "$SRC" || echo "!!! The cutting tools can't use this file as it is: see tools/README.md, Source format"
  ffprobe -v error -show_entries format=duration -of csv=p=0 "$SRC" > "$RAW/.src-duration"
  mv -n "$SRC" "$MP4" || die "move failed"
  ffmpeg -v error -sseof -30 -i "$MP4" -t 5 -f null - || die "tail doesn't decode (incomplete download?)"
  touch "$RAW/.copy-complete"; ls -l "$RAW"
fi

step "2/4 Backup in the background"
NAS="$NASDIR/$NAME.$EXT"
if [ -n "$NASDIR" ] && [ -d "$NASDIR" ]; then
  ( rsync -t --partial "$MP4" "$NAS" && [ "$(stat -f%z "$MP4")" = "$(stat -f%z "$NAS")" ] \
      && echo "NAS backup OK: $NAS" || echo "!!! NAS backup FAILED: rerun this script to retry" ) &
  RSYNC=$!
else
  echo "!!! NO BACKUP MADE: backup folder not set or not mounted (${NASDIR:-recordings_dir is empty}). Fix it and rerun."; RSYNC=""
fi

step "3/4 Gap-filled audio.wav"
cd "$STREAM"
[ -s audio.wav ] || ffmpeg -hide_banner -loglevel warning -nostats -y -i "$MP4" -vn -af "aresample=async=1:first_pts=0" \
  -ac 1 -ar 16000 -c:a pcm_s16le audio.wav || die "audio extract failed"
echo "audio $(ffprobe -v error -show_entries format=duration -of csv=p=0 audio.wav) s, video $(ffprobe -v error -show_entries format=duration -of csv=p=0 "$MP4") s"

step "4/4 Whisper (~6 min for 3 h)"
[ -s transcript.srt ] || whisper-cli -m "$MODEL" -f audio.wav -l en -t 8 -mc 0 -pp -osrt -ojf -of transcript > /dev/null 2>&1 || die "whisper failed"
awk 'BEGIN{RS="";FS="\n"}{split($2,a," --> "); t=substr(a[1],1,8); txt=""; for(i=3;i<=NF;i++) txt=txt $i; print t txt}' transcript.srt > transcript.txt
wc -l transcript.txt
# Sound scan (sounds.py, ~25 s): all 521 YAMNet sound types -> sounds.npz, then [laugh] lines in transcript.txt. Optional: skipped if the venv is missing.
[ -x "$ROOT/tools/.venv/bin/python" ] && { "$ROOT/tools/.venv/bin/python" "$ROOT/tools/sounds.py" scan "$DATE" 2>/dev/null && "$ROOT/tools/.venv/bin/python" "$ROOT/tools/sounds.py" mark "$DATE" 2>/dev/null || echo "WARNING: sound scan failed (sounds.py scan $DATE)"; }

[ -n "$RSYNC" ] && { step "Waiting for the backup"; wait $RSYNC; }
ls -lh "$STREAM"
echo "STATUS: DONE (check the audio clock: clips-media step 3)"
