---
name: clips-audio
description: "Audio pass for a finished clip. Peak-normalize to 0 dB (like Premiere Pro's \"Normalize Max Peak to 0 dB\"), after checking the voice is clear of the background (isolating it if not) and the peak is the speaker's voice and not wind or a bump. Use on final.mp4 after clips-vertical, before or after clips-subtitles."
---

# Audio

**Load `clips-executive-producer` first** if it isn't loaded in this session; it runs the whole process and this is one
step of it. (Skip this if you're a sub-agent the producer briefed for this step.)

**The brand wins.** `<brand>` below means `brands/<the brand in use>/`. Read `<brand>/brand.md` and `<brand>/notes/audio.md` (if it exists) before starting. Where they differ
from this file, follow them. Technical details are in `tools/README.md`.

The single loudest sample in the clip is raised (or lowered) to 0 dBFS, and the whole track moves by that same gain. This is not
loudness normalization (LUFS) and not compression.

## First: is the voice clear?

On every fine cut, before normalizing: `tools/.venv-align/bin/python tools/isolate-voice.py measure <clip>`.
- **10 dB or more over the background:** fine.
- **Under 10:** the viewer has to work to hear it. Isolate the voice from the clean render: `isolate-voice.py make <in> <out>`. It keeps the original sound 11 dB under the voice, because a voice with nothing
  behind it sounds fake. Measure again, and tell the creator in one line, so they listen for a processed voice.
- **Music or noise that is the point of the clip** (someone singing, a joke about the noise) can stay loud. Check the lines around it: `measure <clip> <start> <end>`.
- Where nobody talks and the place matters, bring the original back up a few dB.

(Measured 2026-12-31 on 24 approved clips: 20 were at +11 to +28; the other four were at +1.7 to +7.9. A clip the creator called hard to hear was at +4.5, and +16.7 once fixed.)

## Steps

1. **Measure:** `tools/normalize-audio.py <clip>/clean.mp4 --dry-run`. It prints the peak level and
   *where* the peak is.
2. **Check the peak is the speaker's voice.** On a bike, the loudest moment can be a wind gust, a bump, a
   handlebar knock or a passing truck. Normalizing to that leaves the voice too quiet.
   - Compare the peak window with and without filters, e.g.
     `ffmpeg -ss <t-0.25> -t 0.5 -i final.mp4 -af "lowpass=f=150,astats=measure_perchannel=none:measure_overall=Peak_level" -f null -`
   - If the low band (<150 Hz) is close to the full peak, it's wind or rumble. If it's 10+ dB lower,
     it's voice.
   - Listen to or transcribe the spot when unsure.
   - If the peak is noise, fix that first (trim or move the cut, or duck that moment) and tell the creator. Don't just normalize.
   - If the peak is a sound the clip wants, keep it, and report the voice's own peak too (measured outside that moment).
3. **Normalize:** `render-check.py --finish` does it, last, every time it makes `final.mp4`. Only a file made some other way needs `tools/normalize-audio.py <file>`.
   **Any other sound fix goes on the timeline** (`timeline.py sound` / `add-sound`; an isolated voice as a `--file` on the recording's own clock). A fix made to a rendered file is lost at the next `--finish`.
4. **Check:**
   - The reported "after" peak should be just under 0 dB, never over.
   - `tools/frame-check.py` should report no repeated frames.
   - The video and audio durations should be unchanged.
5. **Log it:** add an `[audio]` block to `edit.txt` with the before and after readout.

## Things to know
- **AAC moves peaks.** The tool encodes from the original, measures the decoded result, and corrects
  the gain, keeping the best result that isn't over 0 dB. The result lands within about 0.3 dB under
  0. That's inaudible, and it matches what a Premiere export does.
- **Never run it twice on the same file.** Each run re-encodes the audio. To redo it, start from the
  pre-normalized file (re-export the clean render and re-burn subtitles), not from an already
  normalized one.
- Order doesn't matter relative to subtitles, because burning subtitles copies the audio unchanged.
  Normalize after the last change to the edit.
- If the creator wants loudness targets for a platform (e.g. −14 LUFS), that's a different process
  (`loudnorm`). Ask; don't swap it in.

## Quiet words from a guest

Peak-normalizing doesn't help a guest who is off-mic. Compare the level of every guest word with the main speaker's lines: a
transcript can pass a word nobody can hear. Split the A1 clip in the
gaps around the faint words and set `gain` on that piece in `timeline.otio` (3.5 = +11 dB), then re-render.
