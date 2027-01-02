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

**The first video: look for their own style first.** No `captions` in `config.json` means this brand hasn't chosen one. During the rough cut, the producer looks at clips the creator has already posted:
- **Their captions have a look of their own:** render two or three candidates over a frame of this batch and offer them with the rough cuts, in the same message as everything else you need. Save the pick as
  `captions` in `config.json` before the first fine cut.
- **No posted clips, no clear style, or no answer:** use the default and don't hold the cut up. A sub-agent reports "default caption style used", so the producer can make the offer below.
- **With the first fine cut in the default style**, say something like: "The captions are in our default style. If you'd like your own, I can help you set one up, or we can keep these."
- **They want their own** (or leave notes on how the captions look): ask for a screenshot of captions they like, theirs or someone else's, and check `notes/subtitles.md` for
  anything they said during setup. Render two or three candidates over a frame of their clip, side by side with the screenshot, measuring pixels rather than guessing.
  They pick; save it as `captions` in `config.json`, then burn this batch again from the clean renders ("Redoing a subtitled clip").
- **They're happy with the default:** save it as `captions` too (copy the block from `tools/brand.py show`), so nobody asks again.
- **No answer:** carry on with the default. Mention it once more when they approve the final, then leave it until they bring it up.

- **Text:** sentence case with punctuation, 2–3 lines, 4 sometimes. Prefer a longer caption over one that flashes by in a second.
- **Placement:** centred at about 65% down (y=1250) stays clear of Instagram's caption area and buttons. The platforms' safe area decides where
  captions go. Don't zoom or reframe a shot to move a face out from under one.
- **Words in the picture that the story needs** (a sign, a poster) must stay readable: move just those captions with `{\pos(540,<y>)}` at the start of their text, between about y=270 and y=1370.

## Steps
1. **Draft:** `tools/subtitles.py draft <clip>/final.mp4 <scratch>/caps.txt`. One caption per line as `start end text`.
2. **Proofread every caption against the audio.** Whisper gets names, places, slang and coined words wrong. **Give the creator a short list of doubtful words with their
   times**; once they've heard a word, their ear wins. Write a guest's name the way they write it on their own page. Keep "wanna"/"gonna" as said. Re-break
   captions that split mid-phrase (word times: transcribe that stretch with `-ml 1 -sow -oj`). Nothing on screen during laughs or silences.
3. **Put them on the timeline:** `tools/timeline.py captions <timeline.otio> <caps.txt>`, then `tools/render-check.py <date> <slug> --finish` burns them onto the clean render. Each
   caption is attached to its words, so a later cut moves it. Settle any it says lost words.
4. **Check:** frames of the longest captions (line count, margins, inside the safe area), and the flags `--finish` raised. The first
   time with a font, check it's really that font: a missing one is silently replaced.
5. **Install:** the clean render, blur included, stays as `clean.mp4` until the clip is approved, then goes to the Trash. The subtitled file takes its place, and `edit.txt` gets a
   `[subtitles]` block listing every caption with its times.
6. **Preview** by republishing the review page with this clip's version as `fine cut vN` (README, "Previews"), each video under 32 MB.

## Redoing a subtitled clip
Change the cut or the caption on the timeline and run `tools/render-check.py <date> <slug> --finish`. It starts from the timeline every time: picture, blurs, captions, loudness, checks.
A clip finished before 2026-12-31 has its captions in `edit.txt`'s `[subtitles]` block: put them on the timeline first.
