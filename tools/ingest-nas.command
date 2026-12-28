#!/bin/bash
# Ingest a single-file .ts recording straight from the NAS, without a local .ts copy.
# Usage (in the app's Terminal panel: Claude's own Bash can't read the NAS):
#   tools/ingest-nas.command 2026-10-04 [runs]      runs: only if the file holds several encoder runs (all, 2, 2-3 or 1,3; tools/runs.py)
# Needs only one stream's worth of free disk (process-stream.command needs two). The NAS file is read once:
# the same bytes feed the seam scan and the remux. The remux is only accepted if the scan finds no seams.
# Never changes anything on the NAS.
set -uo pipefail
DATE="${1:?date YYYY-MM-DD}"; RUNS="${2:-}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VARS="$("$ROOT/tools/brand.py" sh)" || { echo "STATUS: FAILED"; exit 1; }; eval "$VARS"   # PROJECTS, RECORDINGS (backup folder), SD_RECORDING, RELABEL
. "$ROOT/tools/runs.sh"   # choose_runs
NASDIR="$RECORDINGS"; [ -n "$NASDIR" ] || { echo "no recordings_dir set in the brand's config.json"; echo "STATUS: FAILED"; exit 1; }
# RELABEL ("relabel_ts_2997" in brands/machine.json): the recorder labels 29.97 fps video as 30; fix the label.
BSF=(); [ -n "$RELABEL" ] && BSF=(-bsf:v h264_metadata=tick_rate=60000/1001 -video_track_timescale 30000)
SRCS=( "$NASDIR/$DATE "*.ts )
[ ${#SRCS[@]} -eq 1 ] && [ -f "${SRCS[0]}" ] || { echo "Need exactly one '$DATE <title>.ts' in $NASDIR"; echo "STATUS: FAILED"; exit 1; }
SRC="${SRCS[0]}"; NAME="$(basename "$SRC" .ts)"
STREAM="$PROJECTS/$NAME/work"; RAW="$STREAM/raw"; MP4="$RAW/$NAME.mp4"
MODEL="$ROOT/tools/models/ggml-large-v3-turbo.bin"
mkdir -p "$RAW"
exec > >(tee -a "$STREAM/process.log") 2>&1
step(){ echo; echo "=== [$(date '+%H:%M:%S')] $* ==="; }
die(){ echo "!!! STOPPED: $*"; echo "STATUS: FAILED"; exit 1; }
caffeinate -dimsu -w $$ &

step "0 Source"
SIZE=$(stat -f%z "$SRC"); FREE=$(( $(df -k "$ROOT" | tail -1 | awk '{print $4}') * 1024 ))
echo "$SRC"; echo "$SIZE bytes; free on this Mac: $FREE bytes"
ffprobe -v error -show_entries format=duration:stream=codec_name,width,height,r_frame_rate,sample_rate -of compact=p=0 "$SRC"

if [ -f "$RAW/.copy-complete" ] && [ -f "$MP4" ]; then
  step "1/3 Remux already done"; ls -l "$RAW"
else
  [ "$FREE" -gt $((SIZE + 10000000000)) ] || die "not enough free disk (need the recording's size plus 10 GB)"
  step "1/3 Encoder runs, then remux NAS -> local .mp4 at 29.97"
  choose_runs "$SRC" "$RUNS"
  if [ "${INPUT[0]}" = "-f" ]; then   # several runs in the file: read just the chosen ones
    ffmpeg -hide_banner -loglevel warning -nostats -y "${INPUT[@]}" -map 0:v -map '0:a?' -c copy \
      ${BSF[@]+"${BSF[@]}"} -bsf:a aac_adtstoasc -movflags +faststart "$MP4.part.mp4" || die "read or remux failed (run again to retry)"
  else
  SEAMS="$STREAM/.seams.txt"; rm -f "$SEAMS"
  cat "$SRC" | tee >(ffprobe -v error -select_streams v:0 -show_entries packet=dts_time,pos -of csv=p=0 pipe:0 \
      | awk -F, '$1!="N/A"{ if (n++ && $1<p-1) print "seam at byte", $2, ":", p, "->", $1; p=$1 } END{print "packets", n, "last dts", p}' > "$SEAMS") \
    | ffmpeg -hide_banner -loglevel warning -nostats -y -i pipe:0 -map 0:v -map '0:a?' -c copy \
      ${BSF[@]+"${BSF[@]}"} -bsf:a aac_adtstoasc \
      -movflags +faststart "$MP4.part.mp4" || die "read or remux failed (run again to retry)"
  for i in $(seq 60); do grep -q '^packets' "$SEAMS" && break; sleep 1; done
  cat "$SEAMS"
  grep -q '^packets' "$SEAMS" || die "seam scan didn't finish"
  grep -q '^seam' "$SEAMS" && die "the full read found an encoder restart the quick scan missed: copy the .ts here and use process-stream.command"
  fi
  DT=$EXPECT
  DM=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$MP4.part.mp4")
  echo "durations: NAS $DT  mp4 $DM"
  awk -v a="$DT" -v b="$DM" 'BEGIN{d=a-b; if (d<0) d=-d; exit !(b>0 && d<0.3)}' || die "duration mismatch"
  TICK=$(ffmpeg -hide_banner -t 1 -i "$MP4.part.mp4" -map 0:v -c copy -bsf:v trace_headers -f null - 2>&1 | grep -m1 num_units_in_tick | awk '{print $NF}')
  [ -z "$RELABEL" ] || [ "$TICK" = "1001" ] || die "relabel failed (num_units_in_tick=$TICK)"
  ffmpeg -v error -sseof -30 -i "$MP4.part.mp4" -t 5 -f null - || die "tail doesn't decode"
  mv "$MP4.part.mp4" "$MP4"
  # Normalize (normalize.py): converts or rewraps the file only if the cutting tools can't use it as it is. What it replaced goes to work/original/.
  "$ROOT/tools/normalize.py" "$MP4" || die "normalize failed"
  [ -d "$STREAM/original" ] && { mkdir -p "$HOME/.Trash/pre-normalize"; mv "$STREAM/original/"* "$HOME/.Trash/pre-normalize/" && rmdir "$STREAM/original" && echo "The file from before normalizing is in the Trash (the backup has the recording)"; }
  touch "$RAW/.copy-complete"
  ls -l "$RAW"
fi

step "2/3 Gap-filled audio.wav"
cd "$STREAM"
[ -s audio.wav ] || ffmpeg -hide_banner -loglevel warning -nostats -y -i "$MP4" -vn -af "aresample=async=1:first_pts=0" \
  -ac 1 -ar 16000 -c:a pcm_s16le audio.wav || die "audio extract failed"
echo "audio $(ffprobe -v error -show_entries format=duration -of csv=p=0 audio.wav) s, video $(ffprobe -v error -show_entries format=duration -of csv=p=0 "$MP4") s"

step "3/3 Whisper (~6.5 min)"
whisper-cli -m "$MODEL" -f audio.wav -l en -t 8 -mc 0 -pp -osrt -ojf -of transcript > /dev/null 2>&1 || die "whisper failed"
awk 'BEGIN{RS="";FS="\n"}{split($2,a," --> "); t=substr(a[1],1,8); txt=""; for(i=3;i<=NF;i++) txt=txt $i; print t txt}' transcript.srt > transcript.txt
wc -l transcript.txt
[ -x "$ROOT/tools/.venv/bin/python" ] && { "$ROOT/tools/.venv/bin/python" "$ROOT/tools/sounds.py" scan "$DATE" 2>/dev/null && "$ROOT/tools/.venv/bin/python" "$ROOT/tools/sounds.py" mark "$DATE" 2>/dev/null || echo "WARNING: sound scan failed (sounds.py scan $DATE)"; }
# Picture scan (visual.py): scene labels, faces and people every ~2 s -> visual.tsv, for finding shots. Local, optional.
python3 "$ROOT/tools/visual.py" scan "$DATE" || echo "WARNING: picture scan failed (tools/visual.py scan $DATE)"
ls -lh "$STREAM"
echo "STATUS: DONE (check the audio clock: clips-media step 3)"
