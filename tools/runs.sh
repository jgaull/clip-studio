# Sourced by the ingest scripts for a stream recorder's .ts. Needs ROOT, STREAM and die().
# choose_runs <rec.ts> <choice or ""> [--full]: finds the encoder runs in the file and sets INPUT, the ffmpeg input arguments for the chosen ones
# (the file itself when it holds one run), and EXPECT, their length in seconds. Stops with a picture sheet if someone has to choose.
choose_runs(){
  local J="$STREAM/runs.json" PICK N LIST="$STREAM/.runs.ffconcat"
  "$ROOT/tools/runs.py" scan "$1" ${3:-} --out "$J" || die "couldn't list the encoder runs in $1"
  N=$(python3 -c 'import json,sys; print(len(json.load(open(sys.argv[1]))["runs"]))' "$J")
  if ! PICK=$("$ROOT/tools/runs.py" pick "$J" "$2"); then
    [ -z "$2" ] || die "bad choice of runs: $2"
    "$ROOT/tools/runs.py" sheet "$J" "$STREAM/runs.jpg"
    echo "STATUS: CHOOSE RUNS. The file holds $N encoder runs. Look at $STREAM/runs.jpg (one row per run), then run this again with the runs for this recording as the last argument: all, 2, 2-3 or 1,3"
    exit 3
  fi
  if [ "$N" -eq 1 ]; then INPUT=(-i "$1"); EXPECT=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$1")
  else
    echo "Using run(s) $PICK of $N"
    "$ROOT/tools/runs.py" list "$J" "$PICK" "$LIST" | tee "$STREAM/runs.txt" || die "couldn't list the runs"
    INPUT=(-f concat -safe 0 -protocol_whitelist file,subfile -i "$LIST"); EXPECT=$(awk '/^total/{print $2}' "$STREAM/runs.txt")
  fi
}
