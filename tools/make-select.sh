#!/bin/bash
# Cut a 9:16 select or final from a stream recording.
# Usage: tools/make-select.sh <date> <NN-short-name> <ranges> <crop_x> "<why>" [select|final]
#   ranges: one or more comma-separated in-out pairs, joined in order with hard cuts, e.g.
#             00:46:06-00:46:57                       (one range)
#             1:27:53.4-1:28:33.8,1:28:38.6-1:29:14.5 (two ranges, dead air between them dropped)
#   crop_x: "wide" for a 16:9 edit with no crop; otherwise the left edge of the 608px-wide crop in the 1920x1080 frame (0 = far left, 656 = center, 1312 = far right).
#           Pick it from frames of the moment (where the person is and where the action is), not by default.
#           Per-shot keyframes: "x0>x1;x0>x1;..." one entry per range (the last entry repeats). x0 frames the
#           shot's first frame, x1 its last, with one constant-speed pan between (never change speed within a shot).
#           Pans move by fractions of a pixel every frame (perspective filter, cubic), not in whole-pixel steps,
#           so slow pans don't stutter.
#   Narration over continuous video: write a range as A-B@V to play the audio from A-B over video that starts
#   at V (same length). Give the first piece A-B@V and the rest A-B@+ ("continue the picture with the real
#   source frame after the last piece's last frame"), with crop keyframes on one line, and the picture plays
#   as one unbroken shot under the spliced voice. Don't type the follow-on V's by hand (V+D1, ...): the
#   source's frames are not on a 1/30 s grid, so hand-made V's repeat or skip frames.
set -euo pipefail
DATE="$1"; SLUG="$2"; RANGES="$3"; CROPX="$4"; WHY="$5"; KIND="${6:-select}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VARS="$("$ROOT/tools/brand.py" sh)" || exit 1; eval "$VARS"   # PROJECTS etc., from the current brand
# Project folders are "<date> <title>"; find by date prefix (a full folder name works too).
if [ -d "$PROJECTS/$DATE" ]; then STREAM="$PROJECTS/$DATE"; else
  M=( "$PROJECTS/$DATE "* ); [ ${#M[@]} -eq 1 ] && [ -d "${M[0]}" ] || { echo "No single project folder for $DATE in $PROJECTS"; exit 1; }
  STREAM="${M[0]}"; fi
WORK="$STREAM/work"   # the stream folder holds only approved finals; everything else is in work/
SRC=$(find "$WORK/raw" -maxdepth 1 -type f \( -iname "*.ts" -o -iname "*.mp4" -o -iname "*.mov" -o -iname "*.mkv" \) ! -name "._*" | sort | head -1)
[ -n "$SRC" ] || { echo "No recording in $WORK/raw"; exit 1; }
"$ROOT/tools/source-check.py" "$SRC" || exit 1
# Every clip's working folder is work/<slug>, approved or not (approved = <stream>/<slug>.mp4 exists).
OUT="$WORK/$SLUG"; mkdir -p "$OUT"
# Same names in every clip folder: select.mp4 (rough) and final.mp4 (the one to post)
FILE="$OUT/$KIND.mp4"
# bc drops the leading zero (".90"), which ffmpeg rejects; calc() prints 0.90
calc(){ echo "$1" | bc | sed -e 's/^\./0./' -e 's/^-\./-0./'; }
# printf %.6f, not print: awk's print keeps 6 significant digits, which cut 2:15:47.128 at 8147.13 and, past
# 2:46:40, rounded every time to 0.1 s (out points up to 50 ms early). Fixed 2026-12-16.
secs(){ echo "$1" | awk -F: '{ if (NF==3) v=$1*3600+$2*60+$3; else if (NF==2) v=$1*60+$2; else v=$1; printf "%.6f\n", v }'; }

# Every cut starts on a REAL source frame, read from the file's own frame timestamps (ffprobe), and the sound
# is cut at that frame's time too, so picture and sound start each segment on the same instant.
# (Never assume a 1/30 s grid: these recordings really run at ~29.97 with uneven steps (1000/1001/1002 per
# 30000) and dropped-frame gaps, whatever the header says. Snapping to a 1/30 grid started the sound up to a
# frame before the first picture frame (picture 0-35 ms early) and made @+ repeat a frame.)
FOFF=$(ffprobe -v error -show_entries format=start_time -of csv=p=0 "$SRC")
TBASE=$(ffprobe -v error -select_streams v:0 -show_entries stream=time_base -of csv=p=0 "$SRC" | head -1)
# vframes <t> <span>: the times (file-relative, like -ss) of the real video frames from the first one at or
# after t (1 ms tolerance), covering about <span> s. ffprobe reads only the packet index here: fast.
# The interval's end is absolute: ffprobe starts reading at the keyframe before t-2, and a relative "%+dur"
# counts from there, which fell up to 2 s short on a file with 2 s keyframes.
vframes(){ ffprobe -v error -select_streams v:0 -read_intervals "$(calc "if ($FOFF + $1 > 2) $FOFF + $1 - 2 else 0")%$(calc "$FOFF + $1 + $2 + 1")" \
  -show_entries packet=pts -of csv=p=0 "$SRC" | awk -F, '$1 ~ /^-?[0-9]+$/ {print $1}' | sort -n | uniq |
  awk -v tb="$TBASE" -v f="$FOFF" -v t="$1" 'BEGIN{split(tb,q,"/")} {x=$1*q[1]/q[2]-f; if (x>=t-0.001) printf "%.6f\n", x}'; }
EPS=0.0001   # trim this far before the frame's time, so rounding can never drop the frame itself
INPUTS=(); FILTER=""; CONCAT=""; N=0; K=0; TOTAL=0; FADE=0.003; VNEXT=""; GF=0
MAP="$OUT/$KIND.map.tsv"; printf "# frame\trender_t\tsegment\tsource_t (picture, stream time in s)\tcrop_x (-1 = wide)\n" > "$MAP.tmp"
IFS=',' read -ra PAIRS <<< "$RANGES"
IFS=';' read -ra FRAMES <<< "$CROPX"
for p in "${PAIRS[@]}"; do
  VSPEC=""; case "$p" in *@*) VSPEC="${p#*@}"; p="${p%@*}";; esac
  A=$(secs "${p%-*}"); E=$(secs "${p#*-}")
  FL=$(vframes "$A" "$(calc "$E - $A + 1")"); S=$(echo "$FL" | sed -n 1p)   # S = first real frame at or after A
  [ -n "$S" ] || { echo "no video frames at $A"; exit 1; }
  D=$(calc "scale=6; $E - $S")
  # Whole frames, rounded up (NF), so the picture never runs short of the sound and the concat doesn't
  # hold the last frame an extra beat at the cut. The sound is padded or trimmed to exactly NF/30 s.
  NF=$(awk -v d="$D" 'BEGIN{n=d*30; c=int(n); if (c<n-0.001) c++; print c}')
  # Seek PRE seconds early, then trim audio and video at the SAME timestamp.
  # (In these .ts recordings video only resumes at the next keyframe after a seek, ~0.1-0.8s after
  # the audio; resetting each stream's start separately shifted the picture ahead of the sound.)
  SX=$(calc "scale=6; $S - $EPS"); PRE=$(calc "if ($SX < 3) $SX else 3")
  INPUTS+=(-ss "$(calc "$SX - $PRE")" -t "$(calc "$D + $PRE + 2")" -i "$SRC"); IA=$K; IV=$K; VPRE=$PRE; K=$((K+1))
  PFL="$FL"
  if [ -n "$VSPEC" ]; then   # narration: picture from elsewhere, same length
    if [ "$VSPEC" = "+" ]; then VT="$VNEXT"; else VT=$(secs "$VSPEC"); fi
    [ -n "$VT" ] || { echo "@+ needs a piece before it"; exit 1; }
    PFL=$(vframes "$VT" "$(calc "$D + 1")"); VS=$(echo "$PFL" | sed -n 1p)
    VSX=$(calc "scale=6; $VS - $EPS"); VPRE=$(calc "if ($VSX < 3) $VSX else 3")
    INPUTS+=(-ss "$(calc "$VSX - $VPRE")" -t "$(calc "$D + $VPRE + 2")" -i "$SRC"); IV=$K; K=$((K+1))
  fi
  # Output frame slots: each real frame takes the next 1/30 s slot, except across a dropped-frame gap, where
  # the last frame before the gap holds for the missing slots (the source freezes there and its sound keeps
  # running, so closing the gap would put the picture ahead of the sound by the gap for the rest of the
  # segment). The segment's picture is the frames in slots 0..NF-1; the first frame after them is where @+
  # continues (frame-exact, no repeat). Notes report gaps, and how far the 1/30 retiming lets the picture
  # run ahead of the sound by the segment's end (~1 ms per s on a 29.97 source).
  VNEXT=$(echo "$PFL" | awk -v nf="$NF" 'NR>1{d=$1-p; k=int(d*30+0.5); slot+=(k>1?k:1)} slot>=nf{print; exit} {p=$1}')
  echo "$PFL" | awk -v n="$((N+1))" -v nf="$NF" '
    NR==1{s0=$1} NR>1{d=$1-p; k=int(d*30+0.5); if (k<1) k=1; if (slot+k>=nf) {done=1; exit}; slot+=k
      if (k>1) printf "  note: segment %d picture holds %d frames at %.3f over a dropped-frame gap in the source\n", n, k-1, p} {p=$1}
    END{if (!done) printf "  note: segment %d runs past the end of the video\n", n; lead=(p-s0)-slot/30
      if (lead>0.025) printf "  note: segment %d picture leads the sound by %.0f ms at its end (29.97 source retimed to 30); split long on-camera ranges\n", n, lead*1000}' >&2
  TE=$(calc "$PRE + $D"); VTE=$(calc "$VPRE + $D")
  # Joins don't pop: the sound starts at the first zero crossing after the segment's start and stops at the
  # last one before its end (each within 10 ms, found by zerocross.py on the same decode), so every join
  # goes from zero to zero. The samples outside are silenced, not cut, so picture and sound stay locked.
  # A 3 ms fade from/to each crossing is the backup for a steep slope there. (Was: 20 ms fades at the frame
  # edge, which softened word edges, e.g. the final "s" of "cents".)
  read -r ZI ZO < <("$ROOT/tools/zerocross.py" "$SRC" "$(calc "$SX - $PRE")" "$(calc "$D + $PRE + 2")" "$PRE" "$D")
  FO=$(calc "scale=6; $ZO - $FADE"); awk -v a="$FO" -v b="$ZI" 'BEGIN{exit !(a>b)}' || { ZI=0; FO=$(calc "scale=6; $D - $FADE"); }
  if [ "$CROPX" = "wide" ]; then VF="scale=1920:1080,setsar=1"   # 16:9 edit, frame to vertical later
  else
    FR="${FRAMES[$N]:-${FRAMES[${#FRAMES[@]}-1]}}"; X0="${FR%%>*}"; X1="${FR##*>}"
    for x in "$X0" "$X1"; do awk -v x="$x" 'BEGIN{exit !(x>=0 && x<=1312)}' || { echo "crop x $x out of range 0-1312"; exit 1; }; done
    if [ "$X0" = "$X1" ] && [ "${X0%.*}" = "$X0" ]; then
      VF="crop=608:1080:${X0}:0,scale=1080:1920:flags=lanczos,setsar=1"
    else
      # Crop a fixed window wide enough for the whole pan, slide the picture inside it by a fractional
      # offset each frame (frame n -> t = n/30), then take the 608px window from its left edge.
      # keyframes may be fractional, so a pan split across narration pieces stays one continuous move
      L=$(awk -v a="$X0" -v b="$X1" 'BEGIN{m=(a<b?a:b); print int(m)}')
      WW=$(awk -v a="$X0" -v b="$X1" -v l="$L" 'BEGIN{m=(a>b?a:b); c=int(m); if (c<m) c++; w=608+c-l+2; if (w%2) w++; print w}')
      [ $(( L + WW )) -le 1920 ] || L=$(( 1920 - WW ))
      DX="(${X0}-${L})+(${X1}-${X0})*in/30/${D}"
      VF="crop=${WW}:1080:${L}:0,format=yuv444p,perspective=x0='${DX}':y0=0:x1='${DX}+${WW}':y1=0:x2='${DX}':y2=H:x3='${DX}+${WW}':y3=H:interpolation=cubic:eval=frame,crop=608:1080:0:0,scale=1080:1920:flags=lanczos,format=yuv420p,setsar=1"
    fi
  fi
  # setpts: put every frame on an exact 1/30s grid, one slot per frame (the N/(30*TB) rule), plus the missing
  # slots across a dropped-frame gap (see above). The source's frame times sit a fraction of a frame off the
  # grid, and -r 30 on raw times repeats a frame now and then (a visible hitch in moving shots).
  FILTER+="[$IV:v]trim=start=$VPRE,setpts='if(eq(N,0),0,PREV_OUTPTS+max(1,round((PTS-PREV_INPTS)*TB*30))/(30*TB))',trim=end=$(calc "scale=6; ($NF - 0.5)/30"),$VF[v$N];"
  FILTER+="[$IA:a]atrim=start=$PRE:end=$TE,asetpts=PTS-STARTPTS,afade=t=in:st=$ZI:d=$FADE,afade=t=out:st=$FO:d=$FADE,apad=whole_dur=$(calc "scale=6; $NF/30"),atrim=end=$(calc "scale=6; $NF/30")[a$N];"
  # Frame map: which real source frame fills each output slot (the same slot rule as setpts above: a frame
  # holds across a dropped-frame gap) and where the crop's left edge is on it (perspective's "in" counts real
  # frames, so a held frame keeps its x). plateblur.py's src mode reads this to place blurs given in source
  # time, so nothing tied to the picture is keyed to a render's own timeline.
  if [ "$CROPX" = "wide" ]; then MX0=-1; MX1=-1; else MX0="$X0"; MX1="$X1"; fi
  echo "$PFL" | awk -v nf="$NF" -v g="$GF" -v seg="$((N+1))" -v x0="$MX0" -v x1="$MX1" -v d="$D" '
    { t[NR-1]=$1 } END { s=0; fi=0
      for (i=0; i<NR && s<nf; i++) {
        k = (i+1<NR) ? int((t[i+1]-t[i])*30+0.5) : 1; if (k<1) k=1
        x = (x0<0) ? -1 : x0+(x1-x0)*i/30/d
        for (j=0; j<k && s<nf; j++) { printf "%d\t%.6f\t%d\t%.6f\t%.3f\n", g+s, (g+s)/30, seg, t[i], x; s++ }
      } }' >> "$MAP.tmp"
  GF=$((GF+NF))
  CONCAT+="[v$N][a$N]"; N=$((N+1)); TOTAL=$(calc "$TOTAL + $D")
done
FILTER+="${CONCAT}concat=n=$N:v=1:a=1[v][a]"

ffmpeg -hide_banner -loglevel error -y "${INPUTS[@]}" -filter_complex "$FILTER" -map "[v]" -map "[a]" \
  -c:v libx264 -preset medium -crf 19 -pix_fmt yuv420p -profile:v high -r 30 \
  -c:a aac -b:a 192k -ar 48000 -movflags +faststart \
  "$FILE"
mv "$MAP.tmp" "$MAP"

{
  echo "[$KIND] $(basename "$FILE")  $(date '+%Y-%m-%d %H:%M')"
  echo "source: $(basename "$SRC")"
  echo "ranges: $RANGES   (${TOTAL}s total, $N segment(s))"
  echo "crop: 608x1080 at x=$CROPX -> 1080x1920"
  echo "why: $WHY"
  echo
} >> "$OUT/edit.txt"
echo "wrote $FILE (${TOTAL}s)"
