# Tools and hard-won technical notes

Shared reference for the `clips-*` skills. Every skill points here for the technical details, so fix things here once. Shared by
every creator using this repo: no names, brands, accounts or private paths (those go in `brands/`).

## Layout

```
tools/, .claude/skills/, templates/     shared (in Git)
brands/                                 this creator's own; ignored here, its own private repo
  machine.md, machine.json              drives, cards, network, recording format; default brand
  <brand>/
    config.json                         what scripts read: folders, caption style (none = the default), Metricool id
    brand.md                            vision, audience, what to avoid, how the creator works
    notes/<stage>.md, notes/playbooks/  house rules; they win over the shared skill
    social.md, handles.md, posting-log.md
    finals-template.html                optional branded version of templates/finals-template.html
```

**Which brand:** `tools/brand.py` picks it: `CLIP_BRAND=<brand>` in front of a command, else `default_brand` in `machine.json`, else the only
one there is. `tools/brand.py list | show | check`.

**Projects** live in the brand's `projects_dir` (any disk; a relative path is relative to the brand's folder), one folder per recording:

```
<projects>/<YYYY-MM-DD> <title>/   tools take just the date and find the folder
    NN-slug.mp4                APPROVED finals only, and their captions: a video here = approved
    NN-slug.txt                the creator's caption, if there is one
    work/                      everything else
      raw/<recording>          the source; raw/.copy-complete marks a verified copy
      original/                the file from before normalize.py, only while it waits for its backup
      muted.txt                stretches of total silence (a platform muted them)
      audio.wav                16 kHz mono analysis audio, gap-filled (see "Audio clock")
      transcript.srt/.json/.txt  whole transcript; .txt is compact "HH:MM:SS text" lines
      sounds.npz, sounds.txt   sound detection (sounds.py)
      visual.tsv, visual/      picture scan and its search sheets (visual.py)
      runs.json/.jpg/.txt      encoder runs found in a .ts, their pictures, and where the joins are (runs.py)
      process.log
      pitches.md               the text pitches, with the creator's decisions
      time-rounds.json, time.json  the batch's rounds, and where its time went (time-report.py)
      NN-slug/                 one working folder per clip, approved or not: select.mp4, edit.txt, .map.tsv and
                               timeline.otio (the edit itself, the source of truth); while in progress also
                               final.mp4, script.md, coverage.md and intermediates.
                               At final approval final.mp4 moves up to ../../NN-slug.mp4.
```

- "Stream" and "stream time" below mean the recording and its own clock, whether or not it was a livestream.
- Intermediates and old versions go to `~/.Trash/` with a descriptive name. Never delete them outright.
- Previews and working files go in the session scratchpad, not the project.
- `edit.txt` gets one block per export (make-select.sh writes it) plus approval notes like
  `[done <date>] Approved. Final = <project>/NN-slug.mp4`.
- To re-edit an approved clip, render in `work/NN-slug/` as usual, and replace the approved file only when the creator
  approves the new version (the old one goes to the Trash).

## Source format

**The cutting tools need 1920x1080 landscape at about 30 fps** (29.97 and uneven steps are fine: they read the real frame times).
`tools/normalize.py <recording>` makes a file fit, and every ingest script runs it. It counts real frame times instead of trusting the header, then does
the least that works: **nothing** if the file fits (re-encoding only loses quality), a lossless **rewrap** (.ts, .mkv, .mov, fragmented downloads), or a **convert** (60 fps,
4K, 720p, HEVC, HDR, uneven frame timing, sparse keyframes) with the Mac's hardware encoder: H.264 at 30 fps, a keyframe every second, no B-frames, sound copied if it's AAC. The result is checked
(frame timing, length, picture against sound, tail decodes, and the picture at 24 moments against the original) before it replaces anything. The original waits in `work/original/`, and the ingest scripts move it to the Trash
once the recording is backed up, or straight after ingest for a brand with no `recordings_dir`: nothing is cut from it. The backup is always the original. `--check` only reports. 24, 25 and 50 fps sources come out with repeated or uneven frames: say so.
`tools/source-check.py <video>` is the gate: make-select.sh and timeline.py refuse a file that doesn't fit, because at 60 fps they'd play it at half speed.
Footage that's already vertical needs no clips-vertical crop, so it needs its own export path. That isn't built yet.

- **Never trust a header's frame rate.** A recording labelled 30 fps can really run at 29.97, so never convert a time to a frame
  with `t*30`: read the real frame timestamps (make-select.sh item 10).
- `-ss` straight to a time in a `.ts` doesn't land on that frame; remux to `.mp4` (clips-media 2b), or seek about 3 s early and `trim`.
- **Input `-ss` is relative to the file start**, even when the stream's clock starts at 3600 s. ffprobe `-read_intervals` takes absolute times: add the format start_time.
- Frame grabs with input `-ss` can land ~0.15 s off on a source with B-frames (most platform downloads): judge cut points on renders.
- All frame times of a file: `ffprobe -v error -select_streams v:0 -show_entries packet=pts -of csv=p=0 SRC`.
- Facts about this creator's own sources are in `brands/machine.md`.

## Tools

| Tool | What it does |
|---|---|
| `brand.py list/show/check` | Which brands exist, the settings in use, and what's missing from a brand's setup. |
| `setup.command [--check]` | Installs what the tools need (or just reports what's missing). |
| `source-check.py <video>` | Whether the cutting tools can use a recording. |
| `normalize.py <recording> [--check]` | Makes a recording fit the cutting tools, by the least change that works. Run by every ingest script. See "Source format". |
| `archive.py <date> [--dry-run]` | Copies a finished project to the backup drive, checks every file, and writes how to rebuild it. See "Archive". |
| `runs.py scan/sheet/pick/list` | Finds the separate encoder runs in a recorder's `.ts` and joins the ones that belong together, losslessly. Used by the `.ts` ingest scripts through `runs.sh`. See clips-media 2a. |
| `ingest-download.command <date> "<title>" <file>` | Ingests a file on this computer: moves it to `raw/`, backs it up, makes audio.wav and the transcript. |
| `ingest-sd.command <date> "<title>"` | Ingests a stream recorder's `.ts` from its SD card (`sd_recording` in machine.json): finds and joins encoder runs, remux from the card, backup, audio.wav, transcript. |
| `ingest-nas.command <date>` | Ingests a `.ts` from the backup folder in one read: encoder runs and remux straight to `raw/*.mp4`, so it needs only one recording's space. Don't change networks during it. |
| `process-stream.command <date>` | Older route from the backup folder: copies the file here first, then remuxes and transcribes. |
| `beats.py <date> <start> <end> [--all]` | The beats in a stretch: where each phrase ends and what happens next (next words, smile, head turn, eyes, a look away), with the first beat after each phrase as the place to cut. See "Beats". |
| `timeline.py from-ranges/crop/swap/render/show` | The clip's edit as an OpenTimelineIO timeline (`work/NN-slug/timeline.otio`), with real tracks: V1 picture, A1 dialogue, A2+ patches and room tone. Converts a make-select.sh ranges string, sets crop pans, swaps a word on A1, renders `<kind>.mp4` + map as make-select.sh does, with the joins' sound filled. Use it for every cut that has a join. See "Timelines (.otio)". |
| `make-select.sh <date> <NN-slug> <ranges> <crop> "<why>" [kind]` | The export engine. Writes `work/NN-slug/<kind>.mp4` (`select`, `final`, or an intermediate like `tight-16x9`) and appends to `edit.txt`. |
| `phrases.py <date> <start> <dur> [min_gap]` | Phrase map: each phrase transcribed from its own audio, with the gaps between them. Use it to plan the cut. |
| `words.py prepare <date> <start>-<end> [...]` | Times whole moments once, right after the pitches, so every later lookup in them is instant. See "Word timing". |
| `words.py <date> <start> <end> [<start> <end> ...] [--fresh]` | Each word's real start and end (forced alignment + loudness), and the gaps between. Cut on these. Flags gaps that hold sound (beeps, ums, laughs) and prints the whole-stream transcript lines for the window. See "Word timing". |
| `split-crop.py <timeline.otio> <recording> '<json>'` | Several crop moves inside one shot, e.g. panning between two people. JSON: `{"seg":[[t_end or null,x0,x1],...]}`, seg from 1, t_end in stream seconds. Run with `tools/.venv-align/bin/python`, then `timeline.py render`. |
| `render-check.py <date> <slug> --finish`, `<kind> [--wide]`, `--file <video>` or `--draft <video>` | **Use this for every render.** Renders and runs the whole technical check, overlapping everything that can. See "Technical check". |
| `screen-text.py <date> "<ranges>" [--area x,y,w,h]` | Reads what's written on the screen (chat, typed replies, pop-ups) around moments you're using. Never the whole recording. Local. |
| `hitch-check.py <date> <slug> [render]` | Finds audio hitches in a render: holes in the sound, and joins where the background jumps. Run with `tools/.venv-align/bin/python`. See "Hitch check". |
| `join-check.py <date> <slug or "ranges"> [--pics <dir>]` | Finds audio cuts that land inside a sound: clipped words and leftover scraps. Run with `tools/.venv-align/bin/python`. See "Join check". |
| `picture-check.py <date> <slug> [--sheet <file.png>]` | Lists every shot whose picture and sound come from different moments, with frames to look at. Run with `tools/.venv-align/bin/python`. See "Picture check". |
| `sync-check.py <clip> <source> <src_start> <crop_x> [t]` | Lip-sync of one point: which source frame and which source audio a clip moment came from. |
| `lip-delay.py <video> <start>-<end> [...]` | Audio sync check: is the sound late or early against the speaker's mouth, in the recording itself? The only sync check that catches a recording that was already out of sync. Run with `tools/.venv-align/bin/python`. |
| `sync-segments.py <date> <wide.mp4> "<ranges>"` | Runs sync-check on every on-camera segment of a 16:9 render. |
| `frame-check.py <clip.mp4>` | Lists repeated (frozen) frames. A finished cut should list none. |
| `motion-scan.py <date> <start> <dur> <w:h:x:y>` | Finds moments when something moves through one part of the frame (B-roll hunting). |
| `normalize-audio.py <clip.mp4> [target_db] [--dry-run]` | Peak-normalizes to 0 dB like Premiere, reports where the peak is, encodes the audio once, copies the video. See clips-audio. |
| `isolate-voice.py measure/make <clip>` | How far a voice stands above the background, and the fix when it's under 10 dB: macOS voice isolation, with the original kept quietly underneath. Local. Run with `tools/.venv-align/bin/python`. See clips-audio. |
| `mumble.py <date or file> <start> <end> [--names "..."]` | One unclear moment, transcribed six ways, then it stops: what most tries agree on, both readings if they split, or UNCLEAR, plus a sound file to listen to. For names, handles and on-screen lines only. Run with `tools/.venv-align/bin/python`. |
| `subtitles.py draft/burn` | Drafts captions from a clip's audio, then burns them in the brand's style, optionally a few words at a time with a box on the word being spoken or that word in a colour (`words_per_caption`, `highlight`, `highlight_text`), or all in capitals (`uppercase`) (uses fonts in `brands/<brand>/fonts/`, stops if the font is missing; needs libass, which the default ffmpeg has). See clips-subtitles. |
| `review-page.py <out_dir> ...` | Builds the review page: web copies of the videos, the page, and the line spoken at every moment, so each note names its line. |
| `time-report.py draft/build <date>` | A page of charts showing where the time went on a batch: who was waited on, commands or thinking, each round, redone work. See "Time report". |
| `contact-sheet.sh <video> <out.jpg> <cols> <vf> <w> <h> <t...>` | Tiles frames with a red thirds grid. For framing checks, B-roll hunting and picture quality. |
| `plateblur.py <in> <out> "<track>" "<boxes>" src <map.tsv>` | For children's faces, and anything the creator specifically asks to blur; never licence plates or adults by default. Blurs with a hand-tracked box blur. Track and boxes are in **source (stream) time** and 16:9 source pixels; the render's `<kind>.map.tsv` (written by make-select.sh) places them on whatever frames show that picture, through the crop. A separate pass after make-select.sh: video re-encoded once, audio copied. Record the exact command in edit.txt; after a re-cut, re-run it unchanged with the new render's map. (Legacy `wide`/`vert` modes take render time: only for commands logged before 2026-12-16.) |
| `sounds.py scan/top/at/find/mark <date> ...` | Non-speech sound detection (YAMNet, 521 AudioSet types) over audio.wav. Run with `tools/.venv/bin/python`. See "Sound detection". |
| `visual.py scan/labels/find/at <date> ...` | Search the recording by what's in the picture: scene labels, faces, people. Local, no AI tokens. See "Picture search". |

### make-select.sh: ranges and crop syntax

- **Ranges:** `A-B,A-B,...` in stream time (`h:mm:ss.xx` or seconds), joined in order with hard cuts.
  Order is free, so lines can be reordered and a hook can repeat.
- **Narration over other picture:** `A-B@V` plays audio A-B over video starting at V, for the same length.
  `A-B@+` continues the picture frame-exactly from the real source frame after the previous piece's last
  frame. Write the first piece with `@V` and the rest with `@+`, and the voice edits play over one unbroken
  shot. Don't type follow-on V values by hand (e.g. `@1701.3316`): use `@+`.
  The same syntax makes cutaways: one piece `A-B@V` with V somewhere else.
- **Crop:**
  - `wide` gives a 16:9 render with no crop. Use it for editing and for sync checks.
  - Otherwise give `"x0>x1;x0>x1;..."`, one entry per range (the last entry repeats). x is the left edge
    of a 608x1080 crop (0 = far left, 656 = centre, 1312 = far right), scaled to 1080x1920.
  - x0 frames the segment's first frame and x1 its last, with one constant-speed pan between.
    Decimals are allowed, so a pan split across narration pieces stays one continuous move.
- A single integer x (`396>396`) is a plain static crop.

- **Times are exact to the microsecond** (fixed 2026-12-16). Until then `secs()` printed with awk's default
  `%.6g`, keeping 6 significant digits: past 1000 s only 2 decimals (`2:15:47.128` cut at 8147.13), past
  10000 s (2:46:40) only 1, so a late out point could land up to 50 ms off (`2:50:02.777` ended at 2:50:02.8).
  In points were mostly unaffected (each moves to the next real frame anyway). To rebuild a clip rendered
  before the fix exactly as it was: `timeline.py from-ranges --legacy-rounding`, and diff the frame maps.
  (Clip 08 converts the same either way.)

### What make-select.sh does, and why (do not undo these)

1. **Seek early, trim together.** After an input `-ss`, a .ts's video only resumes at the next keyframe,
   0.1–0.8 s after the audio. The script seeks 3 s early and trims picture and sound at the same
   timestamp. (Resetting each stream's start separately once put the picture 233–612 ms ahead of the sound.)
2. **Cut points start on a source frame.** A cut that falls between frames started the picture up to a
   frame before the sound; one shot measured 67–73 ms out. Every S and V moves forward to the first real
   frame at or after it (item 10; this was a 1/30-grid `snap()` until 2026-12-13).
3. **Exact frame timing.** The setpts expression puts every frame on an exact 1/30 s grid, one slot per
   frame (`N/(30*TB)`), plus the missing slots over a dropped-frame gap (item 10). Without it a frame
   repeated mid-shot now and then, a visible hitch.
4. **Whole-frame segments.** Each segment gets `NF=ceil(D*30)` frame slots (`trim=end=(NF-0.5)/30` after
   setpts), and its sound is padded or trimmed to exactly NF/30 s (`apad=whole_dur`). Otherwise the concat
   held a frame at every cut.
5. **`@+` chaining** continues narration picture from the real source frame after the last one used.
   Typing the V values by hand overlapped and repeated frames.
6. **Sub-pixel pans.** A plain moving crop moves in whole pixels, and in 2-px steps for yuv420. A slow pan
   then jumped about 3.5 px every 2–3 frames, which looks like a low frame rate. Now: crop a fixed
   window wide enough for the whole pan, then
   `format=yuv444p,perspective=...:interpolation=cubic:eval=frame` slides the picture by a fractional
   offset `DX=(X0-L)+(X1-X0)*in/30/D` every frame, then crop 608 and scale. Result: 1.4 px every frame.
7. **Zero-crossing cuts** (2026-12-16): each piece's sound starts at the first zero crossing after its start and
   stops at the last one before its end (`zerocross.py`, within 10 ms), with a 3 ms backup fade; the samples
   outside are silenced, not cut, so sync and length don't change. Was 20 ms fades at the frame edge, which
   softened word edges: the final "s" of "cents" kept 28–67% more of its sound with zero crossings.
8. **`calc()`** fixes bc dropping the leading zero (".90"), which ffmpeg rejects.
9. **No blurs.** A blur (children's faces only, unless the creator asks) is a separate pass (`plateblur.py`) on the finished render. Any re-render
   with make-select.sh drops it: re-run the blur command from edit.txt on the new render and re-check it. Blur is a polish step, done on the vertical final straight after the fine cut (the creator approves the finished video).
   Blur commands are in **source time**: anything tied to the picture is,
   so a re-cut needs no new numbers: the new render's map moves them. Render-time tracks went stale at every re-cut, one frame at a time.
11. **Frame map** (2026-12-16). Every render also writes `<kind>.map.tsv`: for each output frame, its render time, segment,
   the source frame it shows (the picture's stream time, so `@V` narration pieces map to V, not to the audio) and the crop's left
   edge on it (-1 for wide). It uses the same slot rule as the setpts above (a frame holds across a dropped-frame gap). plateblur.py's
   src mode reads it. To find where a source moment is in a render, or what a render frame shows, read the map, don't recompute it.
10. **Real frame timestamps, not a 1/30 grid** (fixed 2026-12-13). The recordings run at ~29.97 with uneven
   steps and dropped-frame gaps (see "Source facts"), so the old `snap()` onto a 1/30 grid started the sound
   at a grid point while the first picture frame was the next real frame, up to 33 ms later in the source:
   the picture led the sound by 0–35 ms (clip 02 v6: 1–34 ms, varying per cut). And `@+` computed the next
   V as `V+NF/30`, which falls behind the real frames by 0.033 ms a frame, so a start late in a frame
   interval repeated a frame. Now `vframes()` reads the frame timestamps near each cut with
   `ffprobe -read_intervals` (index only, instant): S is the first real frame at or after A (1 ms
   tolerance), picture and sound are both trimmed at S−0.1 ms, and `@+` takes the frame after the last
   one the piece used. A dropped-frame gap inside a segment holds the last frame for the missing slots
   (closing it put the picture ahead by the gap, e.g. 67 ms after a 2-frame gap, since the sound keeps the
   gap). The script prints a note for each gap it holds, and when the 1/30 retiming (picture gains
   ~1 ms per second on 29.97) leaves the picture more than 25 ms ahead at a segment's end (segments over
   ~25 s): split such on-camera ranges. Measured after the fix: 0.1 ms at each cut, 2–7 ms at the end of
   2–7 s segments, at 0:27, 1:05, 2:02 and 3:13 alike.

## Timelines (.otio)

Since 2026-12-16 a clip's edit is an OpenTimelineIO timeline, `work/NN-slug/timeline.otio`, and the ranges
string is only a way to write one. Re-rendering from the timeline brings back everything in the edit,
including word swaps (clip 08's car→bike splice used to be surgery on the rendered audio). Our own
renderer (`tools/timeline.py render`) draws it with make-select.sh's code paths: same frames, same sound except at the joins (below).
Python: `tools/.venv-align` has `opentimelineio`; timeline.py switches to that venv itself.
There is no Premiere export: OTIO is just our own working format.

**Change a cut on the timeline; never rebuild it** (2026-12-31, `layers.py`). Everything in the clip goes on the timeline: added sounds and voices (A2+), added pictures (V2+), captions, and the
blurs it needs. Each is attached to a shot, captions to their words, so changing one shot moves everything after it.
```
tools/timeline.py trim <timeline.otio> 4 --in 1:22:56.4 [--out T]        # also: insert, remove, move, sound (run timeline.py alone for all of them)
tools/timeline.py add-sound <timeline.otio> --name "computer voice" --on 7 --for 3.28 --file voice/line-1.wav --db 2
tools/timeline.py add-picture <timeline.otio> --name "game below" --on 1 --until 2 --from 1:16:39.84 --show 606,212,675,600 --put 0,960,1080,960
tools/timeline.py captions <timeline.otio> captions.txt                 # attaches them; without a file, prints them as they are now
```
- **No script with times typed into it, and no picture or sound added to a rendered file.** Those have to be redone by hand at every change. If the timeline can't do something, add it to the tool.
- `from-ranges` is for the first cut only. It refuses to overwrite a timeline that has things attached.
- **Settle every `LOOK` line an edit prints**: a voice that now runs over the next shot, a caption that lost some of its words, something removed with its shot.
- `--on <shot> --at -0.3` starts something 0.3 s before its shot, for sound leading into a join. `--until <shot>` stretches with the cut; `--for` keeps its length, which a spoken line needs.
- Older timelines get attachments at their first edit, by the join each sound covers or leads into. Check with `show`; fix one with `attach`. Each edit keeps the version before it as `timeline.prev.otio`.
- A shot that's hazier or darker than its neighbours: `timeline.py grade <timeline.otio> <shot> "<ffmpeg filters>"`. It changes that shot only, before captions.
- Added pictures show in the vertical only, unless `--put-wide x,y,w,h` gives them a place in the 1920x1080 picture too (a title in a rough cut: a transparent .png with `--file`). Blurs don't reach inside them: plateblur.py names any it skipped, so look there yourself.

**Format** (readable JSON; `tools/timeline.py show` prints it one line per item):
- One media reference: the stream recording, as a URL relative to the .otio (`../raw/<recording>.mp4`).
  Every `source_range` is **stream time** at rate 30 (value = seconds × 30, fractional where needed:
  stream time is not on a 1/30 grid, so `8211.225 s` is `246336.75`).
- **V1** picture. Each clip starts on a real source frame and lasts whole frames (the record timeline is
  on an exact 1/30 grid, as make-select.sh renders it). A gap renders black.
- **A1** dialogue. Narration (`A-B@V`) is just an A1 clip and a V1 clip with different source
  ranges. A clip that ends short of its picture clip is followed by a gap (make-select.sh pads every
  segment's sound to whole frames: those gaps are that padding).
- **Joins on A1 are filled** (2026-12-30). The padding and the zero-crossing trims left 5-80 ms of dead silence at nearly every join, heard as a hitch over
  street noise. `render` fills it with the recording's own room tone from within 1 s of each side, and where only the picture was cut it keeps the real sound. A gap over 80 ms
  is taken as meant and stays silent.
- **A2 and up:** patches, room tone, later music and sound effects. Gaps and overlaps are fine; all
  audio tracks are summed.
- **Transitions** on an audio track are centred crossfades (S-curve, sin²/cos², gains sum to 1):
  `in_offset` before the cut, `out_offset` after.
- Our data lives in `metadata["bike_curious"]` (a historic name every saved timeline uses; keep it):
  - timeline: `stream` (date), `from_ranges` / `from_crop` when converted.
  - V1 clip `crop`: `{"x": [[0, x0], [t1, x1]]}`, the 608-px window's left edge, a linear pan **relative to
    the clip** (keyframes on the clip, as in an editor: a trim changes the pan's speed; a shot split across
    clips is split by hand). `pan_span`: when make-select.sh's pan reaches x1 (the sound's length, a
    little under the clip's whole frames); `crop` uses it. Never stream-time keyframes.
  - audio clip `gain` (linear, default 1), `fade_in` / `fade_out` (s, S-curve), `zero_cross` (default
    true: the clip's free edges start and stop at zero crossings with the 3 ms fade, make-select.sh item 7;
    edges with a transition are crossfaded instead).
- Blurs (`timeline.py blur`) and captions are on the timeline and applied by `render-check.py --finish`, which also sets the loudness. A `swap` comes after its shot is trimmed.

**Commands:**
```
tools/timeline.py from-ranges <date> <NN-slug> "<ranges>" "<crop or wide>"     # -> work/NN-slug/timeline.otio
tools/timeline.py crop <timeline.otio> "x0>x1;x0>x1;..."                         # one per V1 clip, last repeats
tools/timeline.py swap <timeline.otio> <cut_in> <cut_out> <with_in> <with_out> [--xfade 0.004] [--gain 1] [--roomtone <t>]
tools/timeline.py render <timeline.otio> <kind> [--wide] [--draft] [--why "..."]          # work/NN-slug/<kind>.mp4 + .map.tsv, logged in edit.txt
```
- Edit with the commands above. They log themselves in edit.txt; log any other command there yourself.
- **Zoomed shots** (2026-12-31): a `crop` entry `zoom x,y,width` blows one part of the picture up to fill the video, e.g. `"zoom 1520,578,282"` for a face in a camera box. Its height is
  width x 16/9, so nothing is stretched, and it has to fit in the 1920x1080 frame. `x` can pan. Stored and mapped as a stack with one pane, so blurs follow it.
- **Stacked shots** (2026-12-31), for a game or a screen with a camera box. In `crop`, any entry can be `stack <pane>|<pane>|...`, top to bottom, each `height:x,y,width`:
  `"stack 960:1405,592,515|460,0,940;656"` stacks shot 1 and crops shot 2 as usual. `height` is in the 1080x1920 video, must be even, and can be left out of the last pane, which takes the rest.
  `x,y,width` is the source rectangle's corner and width; its height is worked out, so nothing is stretched. `x` can pan (`300>420`), smoothly, like a plain crop. Wrong sizes stop with a message.
  Stored as `crop: {"stack": [{h, x, y, w, sh}]}`. In the map those shots have crop_x -2 and a `# stack` line with the panes; plateblur.py reads it and blurs in every pane that shows the
  spot. `--wide` ignores stacks. `make-select.sh` can't draw them. picture-check.py shows a stacked shot in 16:9.
- `render` writes `<kind>.map.tsv` exactly as make-select.sh does, so `plateblur.py … src <kind>.map.tsv`
  works unchanged. `--out <file>` renders elsewhere (the scratchpad) without logging.
- `swap` (word swap inside running speech): cut points from a 2 ms level profile, not words.py (see "Word
  swaps inside running speech"). The line gets shorter or longer by the difference; the picture doesn't
  move. If shorter, `--roomtone <t>` fills the end of that picture clip on A2 with the recording's own room
  tone from stream time t (a quiet stretch next to the line), faded in over the crossfade length.

## Audio clock (critical)

The recordings have small audio dropouts, about 3.6 s in total over 3 h. A plain audio extract closes the
gaps, so the analysis audio runs **ahead** of the video by 0.5 s early in the stream, rising to 1.4 s later.
Every cut placed from it lands early and clips words: "register" was clipped this way, and the blame
first went to whisper by mistake. Always extract with:

```
ffmpeg -i SRC -vn -af "aresample=async=1:first_pts=0" -ac 1 -ar 16000 -c:a pcm_s16le audio.wav
```

Verify it for a new source by cross-correlating against the recording at a few points (sync-check.py's
audio method). The offset should be within about 10 ms everywhere.

## Whisper

- Whole stream: `whisper-cli -m tools/models/ggml-large-v3-turbo.bin -f audio.wav -l en -t 8 -mc 0 -pp -osrt -ojf -of transcript`
  takes about 6.5 min on the Mac's GPU. Make the compact .txt with
  `awk 'BEGIN{RS="";FS="\n"}{split($2,a," --> "); t=substr(a[1],1,8); txt=""; for(i=3;i<=NF;i++) txt=txt $i; print t txt}' transcript.srt > transcript.txt`.
- The whole-stream JSON has **no usable word timing**, and SRT line starts can sit a few seconds before the words.
- **audio.wav can be locally off the recording.** In one recording it ran 85 ms ahead of the
  recording's own audio from about 7361 s to 7399 s (0 ms elsewhere, checked at 20 points). Out points
  measured there on audio.wav or with words.py clipped word endings ("went for it", "pressure to").
  For final out points, measure the dB profile on the recording's own audio, not on audio.wav.
- Whisper's word timestamps smear by 0.1–0.3 s (70–340 ms off on 7 tested joins). Never cut at a whisper word
  timestamp: use words.py, which measures the real edges ("Word timing").
- `-ot`/`-d` did not limit the window. Always extract a chunk to its own wav first (phrases.py and words.py do).
- "Thank you." / "you" on silent chunks are hallucinations; ignore them.
- On a whole edited clip, whisper often **doubles a phrase** ("It's a social ride. It's a social ride.")
  at a join, and the doubles move between runs. That's whisper, not the audio. To tell, transcribe a
  padded 2–5 s slice of just that join: a real double shows up there too. 
- Start-of-word test: extract from the candidate cut with `-af adelay=500,apad=pad_dur=0.5` and check that
  whisper still hears the first word.

## Archive (archive.py)

- Goes to `<projects_backup_dir>/<brand>/<date> <title>/`: finals, captions, every clip's `timeline.otio` and `edit.txt`, transcripts, pitches, and the brand's folder in `_brand/`.
- **The recording:** left out when the brand's `recordings_dir` has a file with that date (`REBUILD.txt` names it), copied too when it doesn't. A brand with no
  `recordings_dir` doesn't keep recordings, so it's never copied. Search sheets (`work/visual/`) are left out.
- Each file is read back from the drive and compared. Nothing there is ever deleted; a changed file's old version moves to `_replaced/<time>/`.
- To work on it again, follow `REBUILD.txt` in the archived folder. The recording has to be brought in the same way (same encoder runs, normalized again if it was), or times won't match.

## Picture search (visual.py)

- `scan` looks at a keyframe about every 2 s with macOS's built-in Vision (visual-scan.swift, compiled on first use into `tools/.build/`; needs
  Apple's command line tools) and writes `visual.tsv`. The ingest scripts run it last. Times are the recording's own.
- `tools/visual.py find <date> "transit -closeup"` counts the matching moments and tiles the best 12 into **one sheet**: look at that instead of
  sampling frames by eye. `-closeup` drops the speaker on a selfie camera; `-person` leaves only places. `child` flags children for the blur check, but misses some.
- The labels are a fixed list (`labels <date>` shows the ones present). It can't recognise a particular person, an expression or a named landmark.
- Hits are candidates. Labels can be wrong (tracks count as transit), and faces in profile or bent down get missed. A shot shorter than 2 s can fall between frames.

## Sound detection (sounds.py)

- **Setup:** `tools/.venv` (Python 3.14, numpy, ai-edge-litert) and `tools/models/yamnet.tflite` +
  `yamnet_class_map.csv` (Google's YAMNet, 4 MB). `tools/setup.command` builds the venv;
  the model is in the repo (Apache-2.0).
- **scan** scores every 0.48 s (0.975 s windows) of audio.wav for all 521 sound types into the stream's
  `sounds.npz` (float16, ~25 s for 3 h). The ingest scripts run it after whisper. Times are +-0.5 s.
- **top / at / find** query the saved scores, no rerun: `top <date> laugh 20` lists the strongest hits to
  check by ear, `at <date> 1:51:15 3` says what a sound is, `find <date> Cough 0.4` lists events.
- **Only types in `TUNED` (in sounds.py) go into transcripts** (`mark` adds `HH:MM:SS [laugh]` lines to
  transcript.txt and writes sounds.txt). A type is added only after its top hits were checked by ear on
  our footage. Everything else stays in sounds.npz until a clip needs it.
- **Laughter (tuned 2026-12-16, cutoff 0.10):** YAMNet scores our laughs low (0.11-0.20; it calls laughs
  mixed into talking "Speech", and wind masks quiet chuckles). Of the 12 strongest hits on a
  3 h test stream, checked by ear, all but one were real. So a `[laugh]` mark is ~90% right, but **many laughs are unmarked**,
  especially laughing while talking: no mark doesn't mean no laugh.

## Word timing (words.py, align.py)

Rough cut from the transcript, precise cut from the waveform, as a human editor does:
1. whisper.cpp gives the words of the stretch (not their times).
2. `align.py` (WhisperX's wav2vec2 forced aligner, in `tools/.venv-align`) places those known words. Numbers
   are spelled out first ("$7.20" → "seven dollars and twenty cents"): left as digits, WhisperX misplaced a
   whole line by 2 s. Starts land within ~10 ms; ends come 40–90 ms early (it drops quiet tails like a final "s").
3. Each end is walked forward, and each start back, until voice (100–1000 Hz) and hiss (3 kHz+) reach the
   noise floor for 30 ms, never into the neighbouring word.
Tested 2026-12-16 on 7 known-bad joins against hand-measured edges: ends within ±20 ms where words run
together (whisper.cpp 70–340 ms, stable-ts 70–280 ms, raw WhisperX 40–95 ms). In a pause an end can land up
to ~0.1 s late (harmless). A start after a soft consonant can land late ("for" was 0.09 s late once), so listen to in points that start on "f", "s", "th" or "h".

**Shared timings.** `words.py prepare` splits each moment at its quietest points into pieces of about 25 s, times them four at a time, and keeps them. Lookups of 8 s or more inside them are then instant and say SHARED.
- **For finding and choosing lines, not for cut points.** Tested 2027-01-01 around 23 real cuts: 76% of edges within 20 ms of a fresh measurement, against 84% for two fresh ones of slightly different stretches.
  For a cut use `--fresh` or a stretch under 8 s. beats.py, join-check.py and the short stretches are always fresh.
- **Ask for everything in one command** (`words.py` and `beats.py` take several stretches): three run at once. Four 20 s stretches took 26 s in a loop and 10 s together.

- **Setup:** `tools/setup.command` builds `tools/.venv-align` with Python 3.12 (torch had no wheels for 3.14). The first run downloads the aligner model (~360 MB) to ~/.cache; words.py
  points `SSL_CERT_FILE` at certifi's bundle, since the system Python's certificates failed the download.
- **Word swaps inside running speech** (2026-12-16, clip 08 "car"->"bike"): words.py's edges were not good enough here.
  "car" really ended 90 ms before its edge (it ran into "not"), and the start of "bike" fell after its "b" release. Place
  such cuts from a 2 ms level profile instead: go in during a stop's closure silence (the gap before b/k/p/t/d/g) and
  come out at the next word's onset (the dip at the start of an n). Check by transcribing a 0.6 s slice of the join.
- Don't name a script in tools/ `profile.py`: it shadows Python's own module and breaks transformers' import.
- If someone said a number differently from how it's spelled ("seven twenty"), those words align loosely and may
  print `?`; the words around them are still right.

## Beats (beats.py, face-scan.swift)

**Cut where the speaker moves on, not where the transcript says the last word stopped.** A phrase ends; then something starts: the next
words, a smile coming or going, the head turning, the eyes leaving the camera, a laugh. That first sign of the next moment is the beat, and it's where a cut feels right
(clips-rough-cut, "Cut on the beat").

`tools/beats.py <date> <start> <end>` lists, for every pause of 0.2 s or more between words, what happens in order, how long after the last word, and which is the
**first beat**, with the cut point (two frames before the next words, one before an opening mouth, never before the end of the last word). `--all` adds everything the
picture does while words are being said.

- **Words** come from words.py (`measure()`), so the same limits apply: a minute at most, and whisper leaves out fillers ("you know", "like"), which then
  can't show as the next words. The pause is flagged as holding sound instead.
- **Picture** is the biggest face in every frame, 30 times a second, from macOS's built-in Vision (face-scan.swift, compiled on first use into `tools/.build/`): the
  gap between the lips, the mouth's width, the head's angles and where the face sits, the eyes' height, and how dark the eye area is against the cheeks.
- **Mouth and smile changes in the first 0.15 s after a word are ignored** as the word itself: the lips are still moving. A head turn or a look away that starts
  during the last word counts, and the cut goes at the word's end.
- **Eyes** are listed only where they show: an eye area darker than 0.62 of the cheeks is read as dark glasses (0.45 and 0.55 on two pairs, 0.71 on bare eyes).
  Looked at by eye, the "eyes close or drop" lines were a squint in a laugh and two looks down, not blinks: a quick blink is 3 frames or fewer on a small face.
- **Sounds in a pause are flagged, not named.** A chuckle or a breath can be the beat. Telling them apart and timing them isn't built (sounds.py scores 0.48 s steps, too coarse).
- **It's a list of candidates.** A talking mouth changes shape all the time, so smile lines during speech are loose. Look at the frames around the beat you'd cut on.

Tested 2026-12-30 against a creator's own marks: 27 key presses over two passes on a 58 s talking stretch, hitting a key wherever a cut felt right. They marked the
same 12 pauses both times, a median of 6 frames apart. The tool's cut was within 0.2 s of 13 of the 27 marks, and one of its listed beats was within 0.2 s of 17. The misses:
- **A reaction that belongs to the line** (2 marks): a smile started 0.4 s after the line, and the creator cut where it ended, 1.6 s after. The first beat was the wrong one; the second was right.
- **A held look with nothing changing** (4 marks): they cut 0.4–1.6 s into a long pause on rhythm alone, and nothing in the picture or sound moved there. The tool can only offer the next words.
- **The camera wasn't on the speaker** (2 marks): there's no face to measure, so it's words only.
The first beat is the place to cut most of the time, not every time, and not every join can sit on one.

## Don't overload the computer

- **Transcribe with `tools/whisper-limited.py`**, never `whisper-cli` directly. Same arguments; 4 run at once on the whole computer, up to 15 more wait, and anything past that is refused. The tools already use it.
- **Never name a shell function after a command it uses.** `tr(){ whisper-cli ... | tr '\n' ' '; }` calls itself forever: on 2026-12-30 that started 68 transcriptions in a few minutes and
  froze the computer. Prefix helper names (`my_tr`).
- Before starting a batch: `pgrep -l "whisper|ffmpeg"` should print next to nothing, and the `uptime` load should be under the number of cores.

## Technical check

Run on **every render anyone will review**, rough cuts included, and again after every change. Nothing goes out with an unsettled flag.

**`tools/render-check.py` does the render and all of it in one command.** Don't run the pieces one after another, or wait on them in sleep loops.

| When | Command |
|---|---|
| Judging the story on a version only we will see | `render-check.py <date> <slug> --draft <scratchpad>/draft.mp4 --wide` |
| A rough cut (16:9) | `render-check.py <date> <slug> tight-16x9 --wide --why "..." --pics <scratchpad>/joins` |
| **The fine cut**, and again after every change to it | `render-check.py <date> <slug> --finish --why "..." --pics <scratchpad>/joins` |
| A video finished some other way | `render-check.py <date> <slug> --file <video.mp4>` |

It exits 0 with nothing flagged, 1 with flags to look at, and 2 when something couldn't run, which means the clip is **not** checked. A draft is never shown to the creator and never
counts as checked. `--finish` makes the vertical straight from the timeline: picture and layers, blurs, captions, loudness, checks. **A fine cut needs no 16:9 render.**
Timed 2026-12-31 on a 32 s clip with 15 shots: 20 s from trimming a shot to the finished, checked file.

**One full render.** Aim for one `--finish` per clip per round. In one batch, 4 clips took 18 in a round, mostly to try one fix at a time. Before it:
- **Sync:** run `lip-delay.py` on a `--draft --wide`; it reads a draft as well as a full render. Correct it there.
- **Cuts and framing:** on drafts. `join-check.py <date> <slug>` reads the timeline, so it needs no render at all.
- **Captions:** proofread the text and its times on the timeline (`timeline.py captions`).
- Then `--finish`. If it raises flags, fix **all** of them before running it again. The last version still gets the whole check, every time.

What it runs, and what you still do yourself:

1. `join-check.py`: no clipped words or scraps ("Join check").
2. `hitch-check.py`: no holes or jumps in the background ("Hitch check").
3. Transcribe the render and compare it with the script, word for word. This finds a wrong or missing word, or one kept twice. It can't clear a clipped
   one: whisper hears it as whole.
4. `picture-check.py`: nobody's lips move to words they aren't saying. `frame-check.py`: no repeated frames.

Fix a flag, or explain it in `edit.txt`. "It's only the rough cut" is not an explanation. Sub-agents can't listen, so an explanation has to rest on what the picture or
the numbers show. If they don't settle it, treat it as real.

## Saved results

The tools keep finished work in `~/Library/Caches/clip-studio/` and reuse it when nothing that went into it changed: transcriptions (`whisper-limited.py`), word edges (`words.py`), caption word times (`subtitles.py`),
screen text, and each finished shot (`timeline.py render`, newest 8 GB). Results are filed by the sound or file, the settings and the tool, so a changed clip never gets an old answer.
- **So redo only what changed.** One trimmed shot: run `render-check.py` again, and only that shot is drawn. A sound change draws nothing. A caption fix: change the caption on the timeline and run `--finish`.
- `CLIP_NO_CACHE=1` in front of a command does everything from scratch. Deleting the folder is safe.
- `render` draws each shot separately and joins them without re-encoding. Tested 2026-12-31 against the old way: same frames, same sound, same picture quality.

## Hitch check (hitch-check.py)

`tools/.venv-align/bin/python tools/hitch-check.py <date> <slug> [render.mp4]` listens to the finished render, where join-check.py looks at the recording.

- **HOLE:** the sound drops out for 5-150 ms. `timeline.py render` fills these at joins, so one means a render from make-select.sh (redo it from the timeline), a
  deliberate fade, or a dropout in the recording (use another take).
- **JUMP:** the background changes by 12 dB or more at a join, often wind or traffic starting at once. Move the cut to a calmer moment, use another take, or let the louder
  side's background fade over 0.2-0.3 s (a quiet stretch of it on A2 with `fade_in` / `fade_out`). A real change of place can stay.
- **DROP:** the background falls 12 dB or more for at least 50 ms at a join: fill it with room tone on A2. **DULL:** the same, only above 1 kHz. The fill is just hum, so the gap is still heard:
  use room tone with its high part. Tested 2026-12-31: caught a failure of each kind, and among 16 finished clips flagged one, an older render with real dead air at a join.
- Tested 2026-12-30 on 7 edits: the old renders had 41 holes at 51 joins, the new ones 1 (a deliberate fade). 3 joins jumped. Quieter jumps than 12 dB, and the voice changing pitch, get past it.

## Join check (join-check.py)

`tools/.venv-align/bin/python tools/join-check.py <date> <slug> --pics <scratchpad>/joins` reads the dialogue track of `timeline.otio`; a cut with no
timeline yet takes its ranges string instead. It measures the recording on both sides of each cut, because the render can't show what was thrown away.

- **Look at the picture of every `INSIDE` and `TIGHT`**, then do one of these, and run it again:
  - **A clipped word:** move the cut to the quiet spot that keeps the whole word, or to the word's edge it prints if there's none.
  - **A scrap of a word we didn't want:** move the cut the other way, so all of it goes.
  - **Two words run together, no quiet spot:** keep both words, use another take, or cut in the closure before a b, d, g, k, p or t ("Word timing").
  - **Fine as it is** (a breath, wind, a beep, the last fade of an "s"): leave it, and say why in `edit.txt`.
- Tested 2026-12-30: it flagged all 5 known misses it was given, including a leftover the whole-clip transcript had passed. On 6 approved
  clips it flagged 26 of 100 cuts: some real, some harmless. So a flag means look, not move.
- It can't judge rhythm, or whether the voice jumps in pitch across a join. If the recording isn't in `raw/` it reads audio.wav, which can sit up to 0.1 s off.

## Picture check (picture-check.py)

`tools/.venv-align/bin/python tools/picture-check.py <date> <slug> --sheet <scratchpad>/picture.png` compares the picture and dialogue tracks of
`timeline.otio` and lists the shots where they come from different moments. A listed shot is only a problem if someone in it seems to be talking, so
look at the sheet: scenery, a wave or someone listening is fine. Pictures laid over the render later (photos, artwork) aren't in the timeline.

## Checks every render gets

1. **Words:** run the technical check first (above). To transcribe: `ffmpeg -i out.mp4 -ac 1 -ar 16000 x.wav; whisper-cli -m MODEL -f x.wav -l en -nt -np`.
   Every word must be whole. A clipped word is the first thing a creator notices.
   **Also read the whole-clip transcript in context**, not only padded slices of each join: on 08 the
   "heavier"→"so" join (with "okay?" cut) passed as a slice but the whole clip heard "way heavy". A word
   that runs into the next with no silence usually can't be trimmed there; keep the words together.
2. **Repeated frames:** `frame-check.py` should report none, except the holds make-select.sh notes over a
   dropped-frame gap in the source (the source freezes there too). To check a *source* stretch, the scan needs
   `-fps_mode passthrough`, or it gives false zeros.
3. **Lip sync, the recording:** the checks below compare a render with its recording, so they pass when the recording itself is out of sync. Run `lip-delay.py` on a talking-to-camera stretch near each clip
   (a live stream's delay can change along the way), and again on the render. Over about 60 ms: in the timeline, show each of those shots' picture from that much earlier than its sound (later, if the sound is early).
   `picture-check.py` and `render-check.py` then list the shots as being from another moment; settled when the gap is the correction.
   Then prove the fix on the render: step through 3 or 4 clear P/B sounds. The lips should leave closed 0–60 ms before the burst, never after it.
   **Lip sync, the render:** `picture-check.py` first, for shots that were never in sync. `render-check.py` compares every frame's time with its sound's. To measure a file itself, `sync-segments.py` on a 16:9 render. Expect 0–10 ms (picture slightly ahead, growing
   ~1 ms per second through a segment); over 20 ms means something is wrong. sync-check.py places source
   frames by their real timestamps since 2026-12-13; before that it counted k/30 from the seek point and read
   up to a frame high, which is where the "steady +33 ms" readings on clips 01 and 02 came from.
   Readings with audio match under about 0.6 are untrustworthy (wind, or a window running past a short
   segment's end, e.g. a ±800 ms reading on a 1.8 s segment); re-measure where the window fits. Narration and
   cutaway pieces are intentionally not lip-synced.
4. **Framing:** a contact sheet of the vertical render with the thirds grid, several frames per shot.
   To plan crops, draw a labelled x grid on the 16:9 frames (drawbox lines every 200 px with drawtext
   labels) and read positions off the labels, not by scaling pixels from a tiled sheet: the 01 gas
   vertical was first rendered with every crop ~300 px off from a wrong scale factor.
5. **Picture quality:** look for sun-washed faces (low sun), silhouettes (backlit), and white flashes
   at shot starts.

## Finals page (approved clips)

When a batch's clips are all approved, make one **finals page** where the creator writes titles and descriptions and marks clips ready to
post. Use `<brand>/finals-template.html` if there is one (their colours and fonts), else `templates/finals-template.html`.
Review pages stay plain, so they look like drafts.

- Copy the template to the scratchpad as `index.html`; edit only the `<title>` and the `cfg` block. Clips go in
  posting order. Beside it put `<id>.mp4` (720x1280 copies) and `<id>.jpg` (poster) for each clip.
- One new artifact per batch: `publish_files`, then `declare_capabilities`
  `{"db":{"rules":[{"path":"","read":"view","write":"owner"}]}}`. Record its slug in the project's `pitches.md`.
- They type each title and description there (they autosave) and press **Ready to post**. When they say so in
  chat, `db_list` collection `clips`: schedule only `status: "final"` (clips-social).
- After scheduling, `db_write` `merge` that doc (with `ifVersion`) to `status: "scheduled"`; it turns read-only.
  `day` and `note` can be changed the same way. No republish needed.
- If the words were dictated, fix wrong words, grammar, repeats and stray instructions, swap names for handles, then give them a
  **read-only proof page** (a separate artifact, same template with `"proof":true`) with the exact text per platform. Schedule after they've proofread it.

## Previews (artifact pages)

**Every review page is a review player.** One command builds it, first version and every later one:

```bash
tools/review-page.py <scratchpad>/review --clip <date>/<NN-slug> --title "..." --version "fine cut v2" \
  --video <NN-slug>=<clip>/final.mp4 --label <NN-slug>="09 · Title" --captions <NN-slug>=<clip>/edit.txt
```

`--captions` reads them from the timeline beside that edit.txt, which is what gets burned in. Repeat `--video`, `--label` and `--captions` for each clip in a batch. Leave out `--captions` for a cut without subtitles: it's transcribed.
**The version sets the stage the page shows**, so it must start with `rough cut` or `fine cut`. Clips at different stages: add `--version <NN-slug>="rough cut v3"`
for each one that differs from the main `--version`.
The creator plays the video, pauses where they have a thought, and types or dictates a note; it's saved with the
timestamp to the page's database, which Claude reads. This replaces quoting the transcript in chat.
Each clip shows its stage, the question for this round, and three answers: approve, needs changes, or drop, with what each one leads to.

- **Several clips ready together go on one page**, one video per clip with its slug as the video id.
- **One artifact for a clip's whole life** (rough cut → fine cut → final). Republish the same slug for
  each version so the notes stay together. Record the slug in `edit.txt`, e.g.
  `[review page] cfc5fabb-… https://claude.ai/artifact/…`.
- The script writes the `cfg` JSON block at the top (edit by hand only if you must): `clip` (`<date>/<NN-slug>`), `title`, `version` (e.g.
  `rough cut v2`, `fine cut v1`), and `videos` (`id`, `file`, `label`, `version`, `stage`, `aspect` `16/9` or `9/16`;
  vertical first once there is one). Keep the `id`s (`wide`, `vertical`) the same across versions.
- Publish with `publish_files` (index.html + the mp4s). On a **new** artifact, then call
  `declare_capabilities` with `{"db":{"rules":[{"path":"","read":"view","write":"owner"}]},"dictation":{}}`
  (it carries over to later republishes).
- **Reading notes:** when they say the notes are in, `db_list` collection `notes` on the slug. Each note:
  `video`, `t` (seconds in that render), `line` (the line it's about: the page's guess unless the creator tapped another; can be empty), `version`, `text`, `status`, `reply`. Map `t` to stream time
  through that render's ranges in `edit.txt`. Look at the frame at `t` before acting on a visual note.
- **Reading answers:** `db_list` collection `decisions`, one per clip: `video`, `version`, `stage` (`rough` or `fine`), `decision` (`approve`, `changes`, `drop`), `at`.
  **Check `version` is the one now on the page**; an older one doesn't count. No answer, with notes, means changes. No answer and no notes: ask. `reviews/latest` holds
  `{done:true, versions}` when they pressed "I'm done".
- **Answering notes:** after the next render, `db_write` `merge` each note with `status: "done"` and a
  one-line `reply` ("Cut the um, 0:07"), so it shows struck through with your answer under it. Notes on
  older versions fold into "notes on earlier versions".
- Dictation shows a mic in the desktop app and Chrome; on a phone, use the keyboard's mic. Hitting
  play saves an open note; pausing opens a new one at that time.

- Test a changed template with `python3 -m http.server`: `file://` can't load the videos.
- **Videos load through fetch → Blob URL**, which the template does. A plain `<video src>` showed nothing in the app's viewer, and base64 was too large.

## Time report (time-report.py)

Shows what makes a batch slow, as a page the creator can read. **Only when the creator asks for it.** Run it in the producer's own session:

```bash
tools/time-report.py draft <date>                       # -> work/time-rounds.json: read it, correct it
tools/time-report.py build <date> <scratchpad>/time     # -> index.html, and work/time.json
```

- **Correct the draft before building.** It finds each round (the creator's message to the last page update that answers it) and each sub-agent's role by itself, but
  can't know what you called a round. Name them as the creator knows them, delete the finals page and anything else that wasn't a round, and fill in any missing role.
- A batch made in several sessions: `draft <date> --session <id> --session <id>`.
- Publish `index.html` as a new artifact called "Clip editing time, <batch>". Each batch keeps its own page.
- It compares with every batch, of any brand on this computer, that has a `work/time.json`. Rounds differ in size, so don't read much into small gaps.
- It reads Claude Code's session records, which get deleted after a while: an old batch may not be possible.
- "Waiting for a background job" is mostly renders started in the background. To say which, look at the commands.
- For a question it doesn't answer, such as which clip was slowest, import its `Session` class rather than reading the records from scratch.

## Environment gotchas

- **Network drives:** Claude's own Bash can get "Operation not permitted" on network volumes, and macOS offers no toggle for it. Run those
  commands with the Terminal panel tool (`run_in_terminal`) and read the output with `read_terminal`.
- **Copies:** a dropped copy can leave a half-size file under its final name, so trust only `raw/.copy-complete`, written after a size
  match. Check the tail decodes: `ffmpeg -v error -sseof -30 -i FILE -t 5 -f null -`.
- **Shell:** Claude's Bash is zsh. Unmatched globs error ("no matches found"), so use `find`. `set -- $r`
  doesn't split; use `${=r}`. Scripts are bash 3.2 (macOS).
- **awk:** `exp` is reserved; don't use it as a variable name.
- **ffmpeg:** one build, Homebrew's `ffmpeg-full` (9.x), force-linked as `/opt/homebrew/bin/ffmpeg`. It has
  libass, `drawtext`, `v360` (360 video), vidstab, rubberband, vmaf and zimg, and every tool uses it. It's
  keg-only, so after `brew upgrade` check `ffmpeg -version`; if it says 8.x, run
  `brew unlink ffmpeg && brew link --force ffmpeg-full`. The plain `ffmpeg` formula stays installed only
  because gstreamer needs it. Contact sheets have no labels yet; keep the time list. JPEG tiling needs `format=yuvj420p`.
- **Python:** no numpy or cv2. All analysis is pure Python over `rawvideo` and `s16le` pipes; keep
  thumbnails tiny (e.g. 54x96).
