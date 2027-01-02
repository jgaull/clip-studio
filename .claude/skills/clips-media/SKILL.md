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
- A stream recorder's `.ts` has been checked for several encoder runs (2a) and remuxed to `.mp4` (2b).
- `audio.wav`, `transcript.srt`, `transcript.json` and `transcript.txt` exist, and the audio is on the video's clock.
- `visual.tsv` exists (the ingest scripts make it; otherwise `tools/visual.py scan <date>`), so later steps can search the picture.
- The recording has been normalized (2c) **before** `audio.wav` and the transcript were made, and `tools/source-check.py` passes. If it can't be (vertical, odd
  shape), say so now.

## Steps

**This is slow, so use the time:** once the copy is running, the producer asks the creator for goals and ideas (producer skill, step 1). Never hold the ingest for the answer.

### 1. Find the source and run its script

| Source | Command |
|---|---|
| A file on this computer (VOD download, camera, phone) | `tools/ingest-download.command <date> "<title>" <file>` (**moves** the file) |
| A Twitch or other platform VOD | download it first (below), then `ingest-download.command` |
| A stream recorder's SD card (`sd_recording` in `brands/machine.json`) | `tools/ingest-sd.command <date> "<title>" [runs]` |
| A `.ts` in the backup folder | `tools/ingest-nas.command <date> [runs]` (one read, needs one recording's disk space) |
| Anything in the backup folder, older way | `tools/process-stream.command <date> "<title>" [runs]` (a `.ts` needs twice the space) |

- **Network drives:** Claude's own Bash often can't read them on macOS ("Operation not permitted"). Run the command in the app's Terminal
  panel (`run_in_terminal`, then `read_terminal`). Don't ask for Full Disk Access.
- **Date and title:** confirm both; they name the folder. `mdls -name kMDItemWhereFroms FILE` shows where a download came from. Drop emoji.
- Several files for one session: `process-stream.command` handles a folder of them for the transcript, but the cutting tools use one
  recording per project. Join them first or make a project per file.
- A platform VOD is lower quality than the original recording, so check the backup folder for the original first. The vertical
  crop upscales a 608 px window: a low bitrate shows as softness, worst in motion. Chat isn't in the video.
- **Downloading a VOD:** ask the creator first and check free space (a 9-hour stream can be 20–30 GB). `yt-dlp -f best -o "<folder>/%(id)s.%(ext)s" <url>`.
  Fragmented files, odd clocks and 60 fps are all handled by step 2c.
- **Muted stretches:** platforms silence copyrighted music. `ingest-download` lists total silence in `work/muted.txt`: don't pitch from those times.
- Never delete or change anything on a card or the backup drive.

### 2. Copy and verify
- Check free disk space first, and say roughly how long the copy will take. Ethernet is several times faster than wifi.
- Trust only `raw/.copy-complete`: a dropped copy can leave a half-size file under its final name. If a copy fails, run the script again.
- One reader at a time on a memory card: two make both crawl.

### 2a. Encoder runs in one file
Some stream recorders append every encoder start to one file (GStreamer `filesink append=true`), and each run's clock starts over. So one `.ts` can hold
a crash and restart from a minute ago, or an event from last week. The three `.ts` scripts handle it with `tools/runs.py`:
- **One run:** carries on.
- **Several, from one recording:** joined automatically, but only when the file's created and modified times leave under 30 min unaccounted for (so usually
  only on the card itself: a copy loses the created time).
- **Unclear:** the script stops with `STATUS: CHOOSE RUNS` (exit 3) and makes `work/runs.jpg`, one row of pictures per run. Look at it, and compare lengths with the
  platform's VOD. If it's still not obvious, show the creator the sheet and ask. Then run the same command again with the runs as the last argument: `all`, `2`, `2-3` or `1,3`.
- Joining is lossless, and sound and picture keep their offset. The time the encoder was down isn't in the file, so the picture jumps at a join.
  `work/runs.txt` lists the joins: **don't cut a line across one**, and tell the creator where they are.
- The backup is always the whole file, other events included. Never delete the other runs.
- The quick scan used for network drives can miss a run under about a minute; the full read that follows catches it and stops. `runs.py scan --full` reads everything.
- Tested on files built from real footage, with crashes cut off mid-packet. On the first real one, check lip sync just after each join.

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

### 2c. Normalize
Every ingest script runs `tools/normalize.py` on the recording before anything is made from it. It measures the real frame times and does the least that works:
nothing (already fits), a lossless rewrap, or one high-quality conversion to 1920x1080 H.264 at 30 fps (README, "Source format"). A 60 fps
recording converts at about 12x speed, so roughly 45 min for 9 hours: tell the creator. **Never normalize a project that already has clips or a
transcript** without checking the clocks match.
All editing uses the converted copy. Once it passes its checks, the ingest script moves the original to the Trash: after the backup, or right away for a brand that keeps no recordings.

### 3. Analysis audio (critical)
Extract with `aresample=async=1:first_pts=0` (README, "Audio clock"). Recordings can have
dropouts; without the gap filling, a transcript has run up to 1.4 s ahead of the picture and every cut clipped words. For a new source, verify the clock at a few points across the stream.

**Audio sync check: is the sound late or early against the speaker's lips?** Check every new recording: a live stream can arrive out of sync either way, and every check that compares a clip with its recording will pass it.
Pick three or four stretches, spread over the recording, of about a minute with one person talking to the camera (`visual.tsv` lists faces), and run `tools/lip-delay.py` on them (README, "Checks every render gets", lip sync).
If it's off, write the numbers, late or early, and times in `work/producer-notes.md`, and say so in the report. The gap can change along the way, so the editor measures again near each clip. Nobody talks to the camera? Say it wasn't checked.

### 4. Transcribe
whisper large-v3-turbo; the commands are in the README. Make the compact `transcript.txt`.

### 5. Report
The file name, size, duration, format, whether the backup is in place, the transcript location, the audio sync check's result, and anything unusual (split files, a
different frame rate, audio gaps, joined runs and where the joins are). New facts about this creator's equipment go in `brands/machine.md`.
