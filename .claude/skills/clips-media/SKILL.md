---
name: clips-media
description: "Bring one recording in for clips. Ingest it (a file on this computer such as a VOD download or camera file, a stream recorder's SD card, or a backup drive), back it up, set up the project folder, extract gap-filled analysis audio and transcribe it with whisper. Use at the start of each batch of clips, before clips-selects."
---

# Media

**Load `clips-executive-producer` first** if it isn't loaded in this session; it runs the whole process and this is one
step of it. (Skip this if you're a sub-agent the producer briefed for this step.)

**The brand wins.** `<brand>` below means `brands/<the brand in use>/`. Read `<brand>/brand.md`, and `brands/machine.md` (this creator's
drives, cards, network and recording format) before starting. Where they differ
from this file, follow them. Technical details are in `tools/README.md`.

Gets one recording into `<projects>/<YYYY-MM-DD> <title>/` with a verified copy, a backup, a gap-filled `audio.wav` and a whole
transcript. `tools/brand.py show` prints the brand's `projects_dir` and backup folder (`recordings_dir`).

Done means (all inside the project's `work/` folder; the project folder itself holds only approved clips):
- `raw/<recording>` is copied and verified, and `raw/.copy-complete` exists.
- The recording is backed up. **If no backup folder is set or reachable, tell the creator plainly that no backup was made.**
- A stream recorder's `.ts` has been checked for restart seams (2a) and remuxed to `.mp4` (2b).
- `audio.wav`, `transcript.srt`, `transcript.json` and `transcript.txt` exist, and the audio is on the video's clock.
- `tools/source-check.py` passes. If it doesn't (not 1920x1080 landscape at about 30 fps), the cutting tools will refuse the file: see the README, "Source format", and say so now.

## Steps

### 1. Find the source and run its script

| Source | Command |
|---|---|
| A file on this computer (VOD download, camera, phone) | `tools/ingest-download.command <date> "<title>" <file>` (**moves** the file) |
| A stream recorder's SD card (`sd_recording` in `brands/machine.json`) | `tools/ingest-sd.command <date> "<title>"` |
| A `.ts` in the backup folder | `tools/ingest-nas.command <date>` (one read, needs one recording's disk space) |
| Anything in the backup folder, older way | `tools/process-stream.command <date> "<title>"` (a `.ts` needs twice the space) |

- **Network drives:** Claude's own Bash often can't read them on macOS ("Operation not permitted"). Run the command in the app's Terminal
  panel (`run_in_terminal`, then `read_terminal`). Don't ask for Full Disk Access.
- **Date and title:** confirm both; they name the folder. `mdls -name kMDItemWhereFroms FILE` shows where a download came from. Drop emoji.
- Several files for one session: `process-stream.command` handles a folder of them for the transcript, but the cutting tools use one
  recording per project. Join them first or make a project per file.
- A platform VOD is lower quality than the original recording, so check the backup folder for the original first. The vertical
  crop upscales a 608 px window: a low bitrate shows as softness, worst in motion. Chat isn't in the video.
- Never delete or change anything on a card or the backup drive.

### 2. Copy and verify
- Check free disk space first, and say roughly how long the copy will take. Ethernet is several times faster than wifi.
- Trust only `raw/.copy-complete`: a dropped copy can leave a half-size file under its final name. If a copy fails, run the script again.
- One reader at a time on a memory card: two make both crawl.

### 2a. Check for restart seams (before the remux)
Some stream recorders append every run to one file (GStreamer `filesink append=true`), and each run's clock
restarts from the same value. So a crash, auto-restart, reboot or manual stop/start mid-stream leaves a
**seam**: the timestamps jump backwards and several points in the file share the same time. If nobody
clears the file on the recorder between events, a single file can also hold two events. Check every
new `.ts` before the remux:

```bash
ffprobe -v error -select_streams v:0 -show_entries packet=dts_time,pos -of csv=p=0 rec.ts \
  | awk -F, 'NR>1 && $1<p-1 {print "seam at byte", $2, ":", p, "->", $1} {p=$1}'
```

- No output means no seams. Use `dts_time`, and allow 1 s of slack: the first second of a recording has a few
  frames with duplicate timestamps, and those aren't seams.
- Forward jumps of about 0.5 s are not seams. They're the dropped packets that the audio gap-filling in step 3
  handles.
- **If you find seams, stop and tell the creator.** We have no real example yet, so no fix has been tested. Don't let
  the remux, audio extract or transcript run on a seamed file. The remux's duration check would mislead you,
  ffmpeg only auto-corrects backward jumps over 10 s (short crash-loop runs come out as bunched frames and A/V
  drift), and `aresample=async=1` would drop audio at each seam. Copy the seamed file as an example and work
  out a fix with them on it.
- Leads for that fix (untested): split at each seam's **byte position**, not by time, because times repeat.
  Splitting before the first audio or video packet of the new run, whichever comes first, should work. Then
  rejoin the pieces with the concat demuxer, which re-times each piece to follow the one before. ffmpeg's
  `subfile` protocol can read byte ranges without writing temporary pieces. Fold the 29.97 relabel (step 2b)
  into the same pass. Stream copy drops any frames before a run's first keyframe. Report where each seam lands
  in the new timeline, because the outage itself isn't in the file. Re-encoding alone doesn't fix seams.
- A fake seamed file made by joining byte ranges of a real recording (each starting at byte 0) reproduces the
  problem: `ffprobe` reported 29.5 s for 63 s of footage, and the check above found both seams.

### 2b. Remux the .ts to .mp4 (the frame-rate fix)
Only for a recorder that needs it (`"relabel_ts_2997": true` in `brands/machine.json`; without it the scripts still
remux to `.mp4` but leave the label alone). Such an encoder labels its H.264 30 fps (`num_units_in_tick=1000`, `time_scale=60000`), but the frames
are really timestamped at 29.97 (they step 0.0334 s). The `.ts` also can't seek to an exact frame (`-ss`
lands on the next keyframe). `process-stream.command` step 4b fixes both with a lossless remux:

```bash
ffmpeg -i rec.ts -map 0:v -map '0:a?' -c copy -bsf:v h264_metadata=tick_rate=60000/1001 -bsf:a aac_adtstoasc -video_track_timescale 30000 -movflags +faststart rec.mp4
```

- Quote `'0:a?'`: unquoted, zsh treats it as a filename pattern and the command fails.
- It copies the frames and their timestamps unchanged; only the rate label and the container change.
  The audio/video offset (video 0.348 s after audio) survives, so transcript times are the same as from the `.ts`.
- Expect five "Non-monotonic DTS" warnings: the recording's first second has five frames with duplicate
  timestamps, and ffmpeg moves each by one tick.
- The script checks that the duration matches the `.ts`, that `num_units_in_tick` is now 1001, and that the
  tail decodes, before it moves the `.ts` to `~/.Trash/ts-originals/`. It needs about 70 GB free while
  both copies exist.
- An SD-card camera's files may already be a correctly labelled `.mp4`/`.mov`; probe before remuxing.
- **Expected ffprobe output on a good remux**: `r_frame_rate=30/1`, `avg_frame_rate` about 29.96,
  `time_base=1/30000`. That's correct; don't "fix" it. The authoritative check is the SPS: `num_units_in_tick=1001`,
  `time_scale=60000`. `avg_frame_rate` can sit a little under
  29.97 because of dropped-frame gaps.

### 3. Analysis audio (critical)
Extract with `aresample=async=1:first_pts=0` (README, "Audio clock"). Recordings can have
dropouts; without the gap filling, a transcript has run up to 1.4 s ahead of the picture and every cut clipped words. For a new source, verify the clock at a few points across the stream.

### 4. Transcribe
whisper large-v3-turbo; the commands are in the README. Make the compact `transcript.txt`.

### 5. Report
The file name, size, duration, format, whether the backup is in place, the transcript location, and anything unusual (split files, a
different frame rate, audio gaps, restart seams). New facts about this creator's equipment go in `brands/machine.md`.
