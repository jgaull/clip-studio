---
name: clips-subtitles
description: "Burn captions into a finished vertical clip in the brand's style, placed clear of the social-media overlays and proofread word by word. Use on final.mp4 after clips-vertical (and clips-audio), before final approval."
---

# Subtitles

**Load `clips-executive-producer` first** if it isn't loaded in this session; it runs the whole process and this is one
step of it. (Skip this if you're a sub-agent the producer briefed for this step.)

**The brand wins.** `<brand>` below means `brands/<the brand in use>/`. Read `<brand>/brand.md` and `<brand>/notes/subtitles.md`
(if it exists) before starting. Where they differ from this file, follow them. Technical details are in `tools/README.md`.

Every posted clip gets burned-in captions. **The style is `captions` in `<brand>/config.json`** (font, size, colours, shadow, outline,
position, margins; pixels on a 1080x1920 frame). Once the creator has approved a style, don't change it without asking.
For a new brand, match a screenshot of captions they already like: render candidates side by side with it, and measure pixels rather than guessing.

- **Text:** sentence case with punctuation, 2–3 lines, 4 sometimes. Prefer a longer caption over one that flashes by in a second.
- **Placement:** centred at about 65% down (y=1250) stays clear of Instagram's caption area and buttons. The platforms' safe area decides where
  captions go. Don't zoom or reframe a shot to move a face out from under one.

## Steps
1. **Draft:** `tools/subtitles.py draft <clip>/final.mp4 <scratch>/caps.txt`. One caption per line as `start end text`.
2. **Proofread every caption against the audio.** Whisper gets names, places, slang and coined words wrong. **Give the creator a short list of doubtful words with their
   times**; once they've heard a word, their ear wins. Write a guest's name the way they write it on their own page. Keep "wanna"/"gonna" as said. Re-break
   captions that split mid-phrase (word times: transcribe that stretch with `-ml 1 -sow -oj`). Nothing on screen during laughs or silences.
3. **Burn:** `tools/subtitles.py burn <clean.mp4> <caps.txt> <out.mp4>`. Always onto the **clean** render, never an already-subtitled one.
4. **Check:** frames of the longest captions (line count, margins, inside the safe area), then `tools/frame-check.py`. The first
   time with a font, check it's really that font: a missing one is silently replaced.
5. **Install:** the clean `final.mp4` goes to the Trash (it can be re-rendered), the subtitled file takes its place, and `edit.txt` gets a
   `[subtitles]` block listing every caption with its times.
6. **Preview** by republishing the review page as version `final` (README, "Previews"), each video under 32 MB.

## Redoing a subtitled clip
Re-render the clean version from `timeline.otio`, redo any blur, burn again from the `[subtitles]` block, and run clips-audio on the
new file. Don't run clips-audio twice on one file.
