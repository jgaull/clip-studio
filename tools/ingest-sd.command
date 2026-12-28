#!/bin/bash
# Ingest a recording from a stream recorder's SD card (one .ts file; "sd_recording" in brands/machine.json).
# Usage (in the app's Terminal panel, because the NAS step needs it):
#   tools/ingest-sd.command 2026-12-13 "Sunday Ride" [runs]
# The recorder may append every encoder start to one file. Runs from one recording are joined; if it isn't clear which belong,
# the script stops with a picture of each and you name them: all, 2, 2-3 or 1,3 (tools/runs.py). The backup is always the whole file.
# Order matters: the card reads at only ~100 MB/s, so one card reader at a time
# (seam scan -> remux from card -> NAS rsync from card, with audio + whisper running off the local .mp4).
# Never deletes or changes anything on the card.
set -uo pipefail
DATE="${1:?date YYYY-MM-DD}"; TITLE="${2:?stream title, emoji dropped}"; RUNS="${3:-}"
NAME="$DATE $TITLE"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VARS="$("$ROOT/tools/brand.py" sh)" || { echo "STATUS: FAILED"; exit 1; }; eval "$VARS"   # PROJECTS, RECORDINGS (backup folder), SD_RECORDING, RELABEL
. "$ROOT/tools/runs.sh"   # choose_runs
CARD="$SD_RECORDING"; NASDIR="$RECORDINGS"
# RELABEL ("relabel_ts_2997" in brands/machine.json): the recorder labels 29.97 fps video as 30; fix the label.
BSF=(); [ -n "$RELABEL" ] && BSF=(-bsf:v h264_metadata=tick_rate=60000/1001 -video_track_timescale 30000)
STREAM="$PROJECTS/$NAME/work"; RAW="$STREAM/raw"; MP4="$RAW/$NAME.mp4"   # folder named "<date> <title>" like the recording; working files in its work/
MODEL="$ROOT/tools/models/ggml-large-v3-turbo.bin"
mkdir -p "$RAW"
exec > >(tee -a "$STREAM/process.log") 2>&1
step(){ echo; echo "=== [$(date '+%H:%M:%S')] $* ==="; }
die(){ echo "!!! STOPPED: $*"; echo "STATUS: FAILED"; exit 1; }
caffeinate -dimsu -w $$ &

step "0 Source"
[ -n "$CARD" ] || die "no sd_recording set in brands/machine.json"
[ -f "$CARD" ] || die "no $CARD (is the card mounted?)"
[ -n "$NASDIR" ] || echo "!!! No backup folder set (recordings_dir in the brand's config.json): NO BACKUP will be made"
[ -z "$NASDIR" ] || [ -d "$NASDIR" ] || die "backup folder not mounted: $NASDIR"
stat -f 'rec.ts born %SB  modified %Sm  %z bytes' "$CARD"
ffprobe -v error -show_entries format=duration:stream=codec_name,width,height,r_frame_rate,sample_rate -of compact=p=0 "$CARD"
df -h "$ROOT" | tail -1

if [ -f "$RAW/.copy-complete" ] && [ -f "$MP4" ]; then
  step "2/5 Remux already done"; ls -l "$RAW"
else
  step "1/5 Encoder runs in the file (reads the whole card, ~14 min for 78 GB)"
  choose_runs "$CARD" "$RUNS" --full
  step "2/5 Remux card -> local .mp4 at 29.97 (~16 min)"
  ffmpeg -hide_banner -loglevel warning -nostats -y "${INPUT[@]}" -map 0:v -map '0:a?' -c copy \
    ${BSF[@]+"${BSF[@]}"} -bsf:a aac_adtstoasc \
    -movflags +faststart "$MP4.part.mp4" || die "remux failed"
  DT=$EXPECT
  DM=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$MP4.part.mp4")
  echo "durations: card $DT  mp4 $DM"
  awk -v a="$DT" -v b="$DM" 'BEGIN{d=a-b; if (d<0) d=-d; exit !(b>0 && d<0.3)}' || die "duration mismatch"
  TICK=$(ffmpeg -hide_banner -t 1 -i "$MP4.part.mp4" -map 0:v -c copy -bsf:v trace_headers -f null - 2>&1 | grep -m1 num_units_in_tick | awk '{print $NF}')
  [ -z "$RELABEL" ] || [ "$TICK" = "1001" ] || die "relabel failed (num_units_in_tick=$TICK)"
  ffmpeg -v error -sseof -30 -i "$MP4.part.mp4" -t 5 -f null - || die "tail doesn't decode"
  mv "$MP4.part.mp4" "$MP4"
  # Normalize (normalize.py): converts or rewraps the file only if the cutting tools can't use it as it is. What it replaced goes to work/original/.
  "$ROOT/tools/normalize.py" "$MP4" || die "normalize failed"
  touch "$RAW/.copy-complete"
  ls -l "$RAW"
fi

step "3/5 Backup in the background (card -> backup folder)"
NAS="$NASDIR/$NAME.ts"; RSYNC=""
[ -z "$NASDIR" ] || { ( rsync -t --partial "$CARD" "$NAS" && [ "$(stat -f%z "$CARD")" = "$(stat -f%z "$NAS")" ] \
    && echo "NAS backup OK: $NAS" || { echo "!!! NAS backup FAILED: rerun this script to retry"; exit 1; } ) &
RSYNC=$!; }

step "4/5 Gap-filled audio.wav"
cd "$STREAM"
[ -s audio.wav ] || ffmpeg -hide_banner -loglevel warning -nostats -y -i "$MP4" -vn -af "aresample=async=1:first_pts=0" \
  -ac 1 -ar 16000 -c:a pcm_s16le audio.wav || die "audio extract failed"
echo "audio $(ffprobe -v error -show_entries format=duration -of csv=p=0 audio.wav) s, video $(ffprobe -v error -show_entries format=duration -of csv=p=0 "$MP4") s"

step "5/5 Whisper (~6.5 min)"
whisper-cli -m "$MODEL" -f audio.wav -l en -t 8 -mc 0 -pp -osrt -ojf -of transcript > /dev/null 2>&1 || die "whisper failed"
awk 'BEGIN{RS="";FS="\n"}{split($2,a," --> "); t=substr(a[1],1,8); txt=""; for(i=3;i<=NF;i++) txt=txt $i; print t txt}' transcript.srt > transcript.txt
wc -l transcript.txt
# Sound scan (sounds.py, ~25 s): all 521 YAMNet sound types -> sounds.npz, then [laugh] lines in transcript.txt. Optional: skipped if the venv is missing.
[ -x "$ROOT/tools/.venv/bin/python" ] && { "$ROOT/tools/.venv/bin/python" "$ROOT/tools/sounds.py" scan "$DATE" 2>/dev/null && "$ROOT/tools/.venv/bin/python" "$ROOT/tools/sounds.py" mark "$DATE" 2>/dev/null || echo "WARNING: sound scan failed (sounds.py scan $DATE)"; }
# Picture scan (visual.py): scene labels, faces and people every ~2 s -> visual.tsv, for finding shots. Local, optional.
python3 "$ROOT/tools/visual.py" scan "$DATE" || echo "WARNING: picture scan failed (tools/visual.py scan $DATE)"

[ -n "$RSYNC" ] && { step "Waiting for the backup"; wait $RSYNC && BACKED=1; }
[ -n "${BACKED:-}" ] && [ -d "$STREAM/original" ] && { mkdir -p "$HOME/.Trash/pre-normalize"; mv "$STREAM/original/"* "$HOME/.Trash/pre-normalize/" && rmdir "$STREAM/original" && echo "The file from before normalizing is in the Trash (the backup has the recording)"; }
ls -lh "$STREAM"
echo "STATUS: DONE (check the audio clock: clips-media step 3)"
