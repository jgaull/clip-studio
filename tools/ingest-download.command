#!/bin/bash
# Ingest a single video file already on this Mac: a VOD download, a camera or phone file.
# Usage (in the app's Terminal panel, if the backup folder is on a network drive):
#   tools/ingest-download.command 2026-10-18 "Title of the video" ~/Downloads/file.mp4
# The file is MOVED (instant on the same disk) to raw/"<date> <title>.<ext>" and backed up to the brand's
# recordings_dir under the same name. If the cutting tools can't use it as it is (60 fps, 4K, HEVC, fragmented...),
# normalize.py makes a .mp4 that fits; the backup is always the original. A stream recorder's .ts: ingest-sd or ingest-nas.
set -uo pipefail
DATE="${1:?date YYYY-MM-DD}"; TITLE="${2:?stream title, emoji dropped}"; SRC="${3:?downloaded .mp4}"
NAME="$DATE $TITLE"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VARS="$("$ROOT/tools/brand.py" sh)" || { echo "STATUS: FAILED"; exit 1; }; eval "$VARS"   # PROJECTS, RECORDINGS (backup folder), SD_RECORDING, RELABEL
NASDIR="$RECORDINGS"; EXT="$(echo "${SRC##*.}" | tr A-Z a-z)"
STREAM="$PROJECTS/$NAME/work"; RAW="$STREAM/raw"; IN="$RAW/$NAME.$EXT"; MP4="$RAW/$NAME.mp4"; ORIG="$STREAM/original/$NAME.$EXT"   # working files live in work/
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
  if [ ! -f "$SRC" ] && { [ -f "$IN" ] || [ -f "$ORIG" ]; }; then echo "Already moved here by an earlier run"
  else
  [ -f "$SRC" ] || die "no $SRC"
  mdls -name kMDItemWhereFroms "$SRC" | tr -d '\n '; echo
  ffprobe -v error -show_entries format=duration,size:stream=codec_name,width,height,r_frame_rate,sample_rate -of compact=p=0 "$SRC"
  ffprobe -v error -show_entries format=duration -of csv=p=0 "$SRC" > "$RAW/.src-duration"
  [ ! -e "$IN" ] || die "$IN already exists"
  mv -n "$SRC" "$IN" || die "move failed"
  fi
  [ ! -f "$IN" ] || ffmpeg -v error -sseof -30 -i "$IN" -t 5 -f null - || die "tail doesn't decode (incomplete download?)"
  # Normalize (normalize.py): converts or rewraps the file only if the cutting tools can't use it as it is. What it replaced goes to work/original/.
  [ -f "$IN" ] && { "$ROOT/tools/normalize.py" "$IN" || die "normalize failed"; }
  [ -f "$MP4" ] || die "no $MP4 after normalizing"
  touch "$RAW/.copy-complete"; ls -l "$RAW"
fi

step "2/4 Backup in the background"
BAK="$MP4"; [ -f "$ORIG" ] && BAK="$ORIG"   # always back up the original
NAS="$NASDIR/$NAME.$EXT"
if [ -n "$NASDIR" ] && [ -d "$NASDIR" ]; then
  ( rsync -t --partial "$BAK" "$NAS" && [ "$(stat -f%z "$BAK")" = "$(stat -f%z "$NAS")" ] \
      && echo "NAS backup OK: $NAS" || { echo "!!! NAS backup FAILED: rerun this script to retry"; exit 1; } ) &
  RSYNC=$!
else
  echo "!!! NO BACKUP MADE: backup folder not set or not mounted (${NASDIR:-recordings_dir is empty}). Fix it and rerun."; RSYNC=""
fi

step "3/4 Gap-filled audio.wav"
cd "$STREAM"
[ -s audio.wav ] || ffmpeg -hide_banner -loglevel warning -nostats -y -i "$MP4" -vn -af "aresample=async=1:first_pts=0" \
  -ac 1 -ar 16000 -c:a pcm_s16le audio.wav || die "audio extract failed"
echo "audio $(ffprobe -v error -show_entries format=duration -of csv=p=0 audio.wav) s, video $(ffprobe -v error -show_entries format=duration -of csv=p=0 "$MP4") s"

# Platforms mute copyrighted music: total silence for 3 s or more -> muted.txt. Don't pitch from those stretches.
ffmpeg -hide_banner -nostats -i audio.wav -af silencedetect=n=-80dB:d=3 -f null - 2>&1 | awk 'function h(t){return sprintf("%d:%02d:%02d",t/3600,(t%3600)/60,t%60)}
  /silence_start/{s=$NF} /silence_end/{for(i=1;i<=NF;i++) if($i=="silence_end:") e=$(i+1); printf "%s-%s (%ds)\n",h(s),h(e),e-s}' > muted.txt
[ -s muted.txt ] && { echo "Muted or silent stretches:"; head -20 muted.txt; } || rm -f muted.txt

step "4/4 Whisper (~6 min for 3 h)"
[ -s transcript.srt ] || whisper-cli -m "$MODEL" -f audio.wav -l en -t 8 -mc 0 -pp -osrt -ojf -of transcript > /dev/null 2>&1 || die "whisper failed"
awk 'BEGIN{RS="";FS="\n"}{split($2,a," --> "); t=substr(a[1],1,8); txt=""; for(i=3;i<=NF;i++) txt=txt $i; print t txt}' transcript.srt > transcript.txt
wc -l transcript.txt
# Sound scan (sounds.py, ~25 s): all 521 YAMNet sound types -> sounds.npz, then [laugh] lines in transcript.txt. Optional: skipped if the venv is missing.
[ -x "$ROOT/tools/.venv/bin/python" ] && { "$ROOT/tools/.venv/bin/python" "$ROOT/tools/sounds.py" scan "$DATE" 2>/dev/null && "$ROOT/tools/.venv/bin/python" "$ROOT/tools/sounds.py" mark "$DATE" 2>/dev/null || echo "WARNING: sound scan failed (sounds.py scan $DATE)"; }
# Picture scan (visual.py): scene labels, faces and people every ~2 s -> visual.tsv, for finding shots. Local, optional.
python3 "$ROOT/tools/visual.py" scan "$DATE" || echo "WARNING: picture scan failed (tools/visual.py scan $DATE)"

[ -n "$RSYNC" ] && { step "Waiting for the backup"; wait $RSYNC && BACKED=1; }
# Nothing is cut from the original, and normalize.py has checked the copy against it. It only waits when a backup is expected and hasn't happened.
WHY="the backup has the recording"; [ -z "$NASDIR" ] && WHY="the converted copy passed its checks, and this brand keeps no recordings"
{ [ -n "${BACKED:-}" ] || [ -z "$NASDIR" ]; } && [ -d "$STREAM/original" ] && { mkdir -p "$HOME/.Trash/pre-normalize"; mv "$STREAM/original/"* "$HOME/.Trash/pre-normalize/" && rmdir "$STREAM/original" && echo "The file from before normalizing is in the Trash ($WHY)"; }
[ -d "$STREAM/original" ] && echo "!!! The original is only in $STREAM/original: the backup didn't happen. Rerun this script when the drive is there, and it moves to the Trash"
ls -lh "$STREAM"
echo "STATUS: DONE (check the audio clock: clips-media step 3)"
