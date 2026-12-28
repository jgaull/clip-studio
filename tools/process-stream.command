#!/bin/bash
# Copy a recording from the brand's backup folder (recordings_dir) to this Mac and transcribe it.
# Usage: tools/process-stream.command 2026-12-06 ["title"] [runs]     runs: see ingest-sd.command
# The stream folder is "<date> <title>"; an existing one is found by its date.
set -uo pipefail
DATE="${1:?date YYYY-MM-DD}"
Y=${DATE:0:4}; M=${DATE:5:2}; D=${DATE:8:2}
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VARS="$("$ROOT/tools/brand.py" sh)" || { echo "STATUS: FAILED"; exit 1; }; eval "$VARS"   # PROJECTS, RECORDINGS (backup folder), SD_RECORDING, RELABEL
. "$ROOT/tools/runs.sh"   # choose_runs
# RELABEL ("relabel_ts_2997" in brands/machine.json): the recorder labels 29.97 fps video as 30; fix the label.
BSF=(); [ -n "$RELABEL" ] && BSF=(-bsf:v h264_metadata=tick_rate=60000/1001 -video_track_timescale 30000)
TITLE="${2:-}"; RUNS="${3:-}"; FOUND=( "$PROJECTS/$DATE "* )   # not M: that is the month
if [ -d "${FOUND[0]}" ]; then STREAM="${FOUND[0]}"; else STREAM="$PROJECTS/$DATE${TITLE:+ $TITLE}"; fi
STREAM="$STREAM/work"   # the stream folder holds only approved finals; all working files live in work/
TOOLS="$ROOT/tools"; RAW="$STREAM/raw"
mkdir -p "$RAW" "$TOOLS/models"
LOG="$STREAM/process.log"
exec > >(tee -a "$LOG") 2>&1
step(){ echo; echo "=== [$(date '+%H:%M:%S')] $* ==="; }
die(){ echo "!!! STOPPED: $*"; echo "STATUS: FAILED"; read -p "Press Return to close"; exit 1; }
caffeinate -dimsu -w $$ &   # keep the Mac awake while this runs

step "1/5 Homebrew, ffmpeg, whisper.cpp"
for b in /opt/homebrew/bin/brew /usr/local/bin/brew "$HOME/.homebrew/bin/brew"; do [ -x "$b" ] && BREW="$b" && break; done
[ -n "${BREW:-}" ] || die "Homebrew not found"
eval "$("$BREW" shellenv)"
command -v ffmpeg >/dev/null || { brew install ffmpeg-full && brew link --force ffmpeg-full; } || die "ffmpeg install failed"
command -v whisper-cli >/dev/null || command -v whisper-cpp >/dev/null || brew install whisper-cpp || die "whisper-cpp install failed"
WHISPER=$(command -v whisper-cli || command -v whisper-cpp)
echo "ffmpeg: $(command -v ffmpeg)"; echo "whisper: $WHISPER"

step "2/5 Whisper model (large-v3-turbo, ~1.6 GB, one time)"
MODEL="$TOOLS/models/ggml-large-v3-turbo.bin"
if [ ! -s "$MODEL" ]; then
  curl -L --fail -o "$MODEL.part" "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-large-v3-turbo.bin" && mv "$MODEL.part" "$MODEL" || die "model download failed"
fi
ls -lh "$MODEL"

step "3/5 Find the $DATE recording in the backup folder"
# Only skip when a previous copy finished and was size-checked (a dropped
# connection can leave a half-size file with the final name in raw/)
if [ -f "$RAW/.copy-complete" ]; then
  echo "Already copied:"; ls -lh "$RAW"
else
  [ -n "$RECORDINGS" ] || die "no recordings_dir set in the brand's config.json"
  [ -d "$RECORDINGS" ] || die "Not reachable: $RECORDINGS. Is the drive mounted in Finder?"
  BC_DIRS=("$RECORDINGS")
  echo "Backup folder:"; printf '  %s\n' "${BC_DIRS[@]}"
  MATCHES=()
  while IFS= read -r f; do MATCHES+=("$f"); done < <(
    for bc in "${BC_DIRS[@]}"; do
      find "$bc" -mindepth 1 -maxdepth 1 \( -iname "*$Y-$M-$D*" -o -iname "*${Y}_${M}_${D}*" -o -iname "*$Y$M$D*" -o -iname "*$((10#$M))-$((10#$D))-$Y*" \) ! -name "._*" 2>/dev/null
    done | sort -u)
  if [ ${#MATCHES[@]} -eq 0 ]; then
    echo "No match. Newest items in the backup folder (for fixing the search):"
    for bc in "${BC_DIRS[@]}"; do ls -lt "$bc" 2>/dev/null | head -20; done
    die "Nothing dated $DATE found in the backup folder"
  fi
  echo "Matches:"; printf '  %s\n' "${MATCHES[@]}"
  FILES=()
  for mt in "${MATCHES[@]}"; do
    if [ -d "$mt" ]; then
      while IFS= read -r f; do FILES+=("$f"); done < <(find "$mt" -type f \( -iname "*.mp4" -o -iname "*.mov" -o -iname "*.mkv" -o -iname "*.ts" -o -iname "*.flv" \) ! -name "._*" | sort)
    else
      lc=$(echo "$mt" | tr 'A-Z' 'a-z')
      case "$lc" in *.mp4|*.mov|*.mkv|*.ts|*.flv) FILES+=("$mt");; esac
    fi
  done
  [ ${#FILES[@]} -gt 0 ] || die "Matched paths contain no video files"
  step "4/5 Copy ${#FILES[@]} file(s) to this Mac"
  for f in "${FILES[@]}"; do
    echo "Copying $f ($(du -h "$f" | cut -f1))"
    rsync -h -t --progress --partial "$f" "$RAW/" || die "copy failed: $f (run the script again to retry)"
    SRC_SIZE=$(stat -f%z "$f"); DST_SIZE=$(stat -f%z "$RAW/$(basename "$f")" 2>/dev/null || echo 0)
    [ "$SRC_SIZE" = "$DST_SIZE" ] || die "size mismatch for $(basename "$f"): NAS $SRC_SIZE vs local $DST_SIZE (run again to retry)"
  done
  touch "$RAW/.copy-complete"
fi
ls -lh "$RAW"

step "4b Remux .ts to .mp4 at the true 29.97 fps"
# The stream encoder labels the H.264 stream 30 fps (num_units_in_tick 1000, time_scale 60000) but the
# frames are timestamped at 29.97. A lossless remux (-c copy) relabels it 30000/1001 and gives the file an
# index, so -ss lands on the exact frame (in the .ts it lands on the next keyframe). Frame timestamps and
# the audio/video offset are copied unchanged, so transcript times stay the same. The NAS keeps the .ts.
for TS in "$RAW"/*.ts; do
  [ -e "$TS" ] || continue
  MP4="${TS%.*}.mp4"
  choose_runs "$TS" "$RUNS" --full
  echo "Remuxing $(basename "$TS")"
  ffmpeg -hide_banner -loglevel warning -stats -y "${INPUT[@]}" -map 0:v -map '0:a?' -c copy \
    ${BSF[@]+"${BSF[@]}"} -bsf:a aac_adtstoasc \
    -movflags +faststart "$MP4.part.mp4" || die "remux failed: $(basename "$TS")"
  DT=$EXPECT
  DM=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$MP4.part.mp4")
  awk -v a="$DT" -v b="$DM" 'BEGIN{d=a-b; if (d<0) d=-d; exit !(b>0 && d<0.3)}' || die "remux duration $DM s differs from the .ts $DT s"
  TICK=$(ffmpeg -hide_banner -t 1 -i "$MP4.part.mp4" -map 0:v -c copy -bsf:v trace_headers -f null - 2>&1 | grep -m1 num_units_in_tick | awk '{print $NF}')
  [ -z "$RELABEL" ] || [ "$TICK" = "1001" ] || die "remux didn't relabel the frame rate (num_units_in_tick=$TICK)"
  ffmpeg -v error -sseof -30 -i "$MP4.part.mp4" -t 5 -f null - || die "remux tail doesn't decode"
  mv "$MP4.part.mp4" "$MP4"
  mkdir -p "$HOME/.Trash/ts-originals"; mv "$TS" "$HOME/.Trash/ts-originals/"
  echo "OK: $(basename "$MP4") ($DM s); the .ts is in the Trash (original stays on the NAS)"
done
ls -lh "$RAW"

step "4c Normalize"
# Normalize (normalize.py): converts or rewraps the file only if the cutting tools can't use it as it is. What it replaced goes to work/original/.
while IFS= read -r f; do "$ROOT/tools/normalize.py" "$f" </dev/null || die "normalize failed: $(basename "$f")"; done < <(find "$RAW" -maxdepth 1 -type f ! -name ".*" | sort)
[ -d "$STREAM/original" ] && { mkdir -p "$HOME/.Trash/pre-normalize"; mv "$STREAM/original/"* "$HOME/.Trash/pre-normalize/" && rmdir "$STREAM/original" && echo "The file from before normalizing is in the Trash (the backup has the recording)"; }

step "5/5 Transcribe"
AUDIO="$STREAM/audio.wav"
if [ ! -s "$AUDIO" ]; then
  # The recordings have small gaps in their audio (dropped packets). aresample=async=1 fills them
  # with silence so the transcript keeps the video's clock; without it timings drift 0.5-1.5 s late.
  VIDS=(); while IFS= read -r f; do VIDS+=("$f"); done < <(find "$RAW" -maxdepth 1 -type f ! -name ".*" | sort)
  if [ ${#VIDS[@]} -eq 1 ]; then IN=(-i "${VIDS[0]}")
  else
    LIST="$STREAM/.concat.txt"; : > "$LIST"
    for f in "${VIDS[@]}"; do printf "file '%s'\n" "$(echo "$f" | sed "s/'/'\\\\''/g")" >> "$LIST"; done
    IN=(-f concat -safe 0 -i "$LIST")
  fi
  ffmpeg -hide_banner -loglevel warning -stats "${IN[@]}" -vn -af "aresample=async=1:first_pts=0" -ac 1 -ar 16000 -c:a pcm_s16le "$AUDIO" || die "audio extract failed"
fi
JSONFLAG="-oj"; "$WHISPER" --help 2>&1 | grep -q -- "-ojf" && JSONFLAG="-ojf"
"$WHISPER" -m "$MODEL" -f "$AUDIO" -l en -t 8 -mc 0 -pp -osrt $JSONFLAG -of "$STREAM/transcript" || die "whisper failed"
cd "$STREAM" || die "no $STREAM"
awk 'BEGIN{RS="";FS="\n"}{split($2,a," --> "); t=substr(a[1],1,8); txt=""; for(i=3;i<=NF;i++) txt=txt $i; print t txt}' transcript.srt > transcript.txt
wc -l transcript.txt
# Sound scan (sounds.py, ~25 s): all 521 YAMNet sound types -> sounds.npz, then [laugh] lines in transcript.txt. Optional: skipped if the venv is missing.
[ -x "$ROOT/tools/.venv/bin/python" ] && { "$ROOT/tools/.venv/bin/python" "$ROOT/tools/sounds.py" scan "$DATE" 2>/dev/null && "$ROOT/tools/.venv/bin/python" "$ROOT/tools/sounds.py" mark "$DATE" 2>/dev/null || echo "WARNING: sound scan failed (sounds.py scan $DATE)"; }
# Picture scan (visual.py): scene labels, faces and people every ~2 s -> visual.tsv, for finding shots. Local, optional.
python3 "$ROOT/tools/visual.py" scan "$DATE" || echo "WARNING: picture scan failed (tools/visual.py scan $DATE)"
ls -lh "$STREAM"
echo; echo "STATUS: DONE"
read -p "Press Return to close"
