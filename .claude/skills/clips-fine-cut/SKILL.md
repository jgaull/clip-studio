---
name: clips-fine-cut
description: "Take a story-approved 16:9 rough cut to a finished edit: hone the story so nothing is extraneous, add B-roll and narration over other footage, time the right picture to the words, clean up stutters and ums, cut pauses, make every join clean with whole words, then hand to clips-vertical for the 9:16 crop and on to polish. Use after the creator approves the rough cut's story."
---

# Fine cut

**Load `clips-executive-producer` first** if it isn't loaded in this session; it runs the whole process and this is one
step of it. (Skip this if you're a sub-agent the producer briefed for this step.)

**The brand wins.** `<brand>` below means `brands/<the brand in use>/`. Read `<brand>/brand.md` and `<brand>/notes/fine-cut.md`
(if it exists) before starting. Where they differ from this file, follow them. Technical details are in `tools/README.md`.

Output: a verified `timeline.otio` with everything in the clip on it, ready for clips-vertical. Read the README's "Audio clock" and "Checks every render gets".
The numbers here are starting points. A brand's notes hold the ones its creator has approved.

## Hone the story
- Start from the approved rough cut, keeping anything the creator asked for in it, and do the notes they approved it with. Don't add beats that weren't approved; do cut anything extraneous.
- **The finished cut gets clips-writer's tighten pass** before the creator sees it, on every clip. Finish the picture first, then cut what the writer returns.
- **Find every throat clear, cough, stutter, false start, doubled word, "um" and "uh" the rough cut left**, and remove it unless it helps the story (someone visibly thinking, or reacting to
  something odd). **The transcript won't show them all:** whisper tidies up speech, most of all in a long piece. Run `tools/words.py` on each shot, look into every gap it marks as SOUND, and transcribe
  the first 3 seconds alone. Split at measured silences. If removing one leaves an audible or
  visible jump, try a neighbouring silence, cover it with B-roll, or leave it and say so.
- Trim a stumbled sentence to its clean start joined to its clean end.

## Pacing
- **Cut thinking pauses, keep comedic beats.** Cut pauses that drag, about 0.5 s or more. On moving footage every cut is a visible jump, so natural 0.4–0.5 s beats stay.
- **The rough cut put each join on its beat** (clips-rough-cut, "Cut on the beat"). Keep those, and place any join you add or move the same way, with `tools/beats.py`.
- **Where there's no beat to cut on**, use the numbers: joins of about 0.3–0.36 s, matched to the speaker's natural pauses, with 0.15–0.2 s or more after a phrase's last word.
- Name the beats and time each join to its beat. A punchline shouldn't wait; a deadpan button can have about 0.6 s.
- No held pause after the hook: go straight on. Explainer beats get about 0.45–0.6 s between them.
- Keep the speaker's laugh after a punchline (`[laugh]` lines, or `tools/.venv/bin/python tools/sounds.py find <date> laugh`).

## Exact cut points
- `tools/words.py --fresh` around every join, all the joins in one command. The out point is on the beat: never before the end of the last word kept, and at least two frames before the next word.
  With no beat to cut on, it's the end of the last word kept plus the air in "Pacing". The in point is the start of the first word kept.
- **Then run `tools/join-check.py`** on every cut, and settle each flag before anyone sees the render (README, "Join check"). Trimmed ums, stutters and
  cuts inside a sentence are where it finds the most.
- Listen to in points that start on "f", "s", "th" or "h": they can be placed up to 0.1 s late.
- Check every out point with a 10–20 ms dB profile, not just whisper: a transcript can read whole with the tail gone. Check in points for the
  tail of the word before: whisper won't hear 0.1 s of it, viewers do. Start on the next word's own onset (the hiss of an "s" shows in a 4 kHz high-pass profile).
- **Whole phrases, not just whole words.** Cutting where the speaker runs straight on leaves the voice mid-rise. Cut where a
  thought finishes, or keep the whole line.
- Before cutting a gap or an "um", check it isn't the joke (words.py flags gaps that hold sound).
- A shot must not open on a flash or a washed-out face.

## B-roll and cutaways
- **Never show a speaker's face under narration from another moment.** `tools/picture-check.py <date> <slug> --sheet <file>` lists every shot to look at
  (README, "Picture check"). If someone in it seems to be talking, replace the shot. Nothing better in the footage? Tell the producer.
- **Narration over continuous video.** Off camera, splice the voice but lay it over one unbroken shot: first piece `A-B@V`, the rest
  `A-B@+`. Pick a stretch the vertical crop can follow with one pan.
- **Show it at the exact moment they say it.** When the speaker isn't on screen (B-roll, a J-cut, narration over other footage), the picture changes on the key word: a line
  about dancing shows the dancing on "dance", not a beat before or after. Find the word with `tools/words.py`, then check the frame on it. If the thing makes a sound that matters
  (the music they're dancing to), we hear it, in time with the picture. Best with something happening in the shot. The action completes
  inside the cutaway: if it's cut off, start the footage a few tenths later. Don't leave a good shot early. On a parked shot, the empty side of the frame is ready-made B-roll (`tools/motion-scan.py` finds events).
- **Find shots with `tools/visual.py find <date> "<query>"`** (README, "Picture search") before sampling frames by eye. Add `-closeup` to keep the
  speaker out, but still check every frame of the shot for them: the scan misses some faces. Look at the sheet, then check real frames of the ones you'd use: does it show the key word, can the vertical crop hold it, is
  the light good? Prefer different places over several shots of one. If nothing fits, say so.
- **About 2 s per shot**, rarely over 2.5 s. That suits fast talk: a clip about being somewhere can hold its shots longer.
- **Ground on camera first**: open a section on the person talking, cut away, come back. A closer can start and end on them with one shot in between.
- **Don't let B-roll imply something about real people.** Over a sensitive line, stay on the speaker.
- **J-cuts** (the next sound starts under the old picture) **and L-cuts** (the old sound runs over the new picture) smooth joins, especially coming back from B-roll.
- Check B-roll frames for stray hands or bodies at the edge.
- **On-screen titles are a last resort:** only for something the story can't work without that no line, shot or sound in the recording can give. Captions of what's said don't count.

## Layout, when the recording is a screen with a camera box (games, tutorials)
**You choose the shot, cut by cut: whatever best tells the story at that moment.** There's no standard layout, position or split. What you have to work with:
- any part of the frame blown up to fill the video: the person's face for a reaction, one corner of the game, a message on the screen (`zoom`). Going in close and back out works well when it follows the story
- the usual full-height crop
- two or more parts, one above the other, in any order and share (`stack`)
These are options, not a checklist. If the story wants a shot the tools can't make, tell the producer instead of settling for the nearest one.
Change layout at a cut, when it helps the story, not for variety. Look at the shot's own frames to decide; don't carry numbers over from another cut or stream without checking them.
Pass each shot's choice to clips-vertical: what's in the frame, how it's arranged, and why.

## Verify, then hand off
1. `tools/timeline.py from-ranges <date> <slug> "<ranges>" wide`, then
   `tools/render-check.py <date> <slug> --draft <scratchpad>/draft.mp4 --wide` for the tighten pass and story check. When those pass,
   go on to clips-vertical; the fine cut has no 16:9 render of its own. The timeline is
   the edit from here on: word swaps, room tone and extra audio layers go into it, never onto a rendered file. Log every command in edit.txt.
2. **Settle everything you can before the full render** (README, "One full render"): sync, cuts, framing and the captions' wording, on drafts.
   **Then settle the technical check** (`render-check.py --finish` runs it), all of it, even though the rough cut passed: every new join is a new chance to clip a word.
3. Lip sync: `--finish` checks every frame. If it flags a shot, or a viewer says it looks off, measure it with `tools/sync-segments.py` on a 16:9 render.
4. A contact sheet across each cutaway.
5. Hand to clips-vertical with the ranges and a note per segment of who or what is in frame and where it moves, and
   for a screen recording, the layout you chose for each shot. Then straight on to polish: the creator sees the finished vertical.
