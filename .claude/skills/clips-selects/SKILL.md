---
name: clips-selects
description: "Read a recording's transcript and pitch 5–10 moments (counting any the creator suggested) worth making shorts from, as a text list with times and a description of each. Then set up a clip folder and raw select.mp4 for every one, because each becomes a rough cut unless the creator drops it. Use after clips-media and before clips-rough-cut."
---

# Selects

**Load `clips-executive-producer` first** if it isn't loaded in this session; it runs the whole process and this is one
step of it. (Skip this if you're a sub-agent the producer briefed for this step.)

**The brand wins.** `<brand>` below means `brands/<the brand in use>/`. Read `<brand>/brand.md` and `<brand>/notes/selects.md`
(if it exists) before starting. Where they differ from this file, follow them. Technical details are in `tools/README.md`.

**The deliverable is text:** a description of each candidate clip. **Every pitch becomes a rough cut**, so only pitch what's worth cutting.

Done means: `<project>/work/pitches.md` with 5–10 pitches, a short version for the producer to send, and
`<project>/work/NN-slug/` with `select.mp4` and `edit.txt` for each pitch the producer passed. (`<project>` is the
`<date> <title>` folder in the brand's projects folder; `tools/brand.py show` prints where.)

**Think like the writer.** Read clips-writer's `SKILL.md` and its playbooks first. For each pitch name the genre, the turn or story
spine in one line, and the likely hook line. A moment with no turn you can name isn't a short yet.
For each one, answer three questions: **whose story is it, what do they want or expect, and how does it end?** A funny setup that never pays off, a nice
place with nothing happening, or a good minute with too little in it isn't a pitch: put it in the runners-up.

## What to look for
- Whatever `brand.md` says this creator's clips should showcase.
- Jokes and bits, including several live versions of one punchline.
- Explainers: one idea, clearly put.
- Moments with other people; surprises; places and pictures worth stopping for.
- Clusters of `[laugh]` lines. Many laughs go unmarked, so no mark proves nothing.

Avoid: the brand's "avoid" list; anything dated by the time it posts; moments that only make sense with context the
viewer won't have (chat, an earlier joke); clips *about* identifiable strangers who didn't agree to be filmed;
moments that only work by giving away where someone on the stream lives or how to find them (never dox anyone).

## Steps

1. **Read the whole `transcript.txt`.** Don't re-transcribe the gaps hunting for lines.
2. **Read the creator's goals and ideas** (`work/producer-notes.md`) and find their suggestions first, then fill the list to **5–10 in total**, plus a few runners-up. Pitch the full
   number even when they name the story they want.
3. **For each pitch, note:**
   - Title and slug (`02-short-name`), numbered in source order. The main range with a few seconds of handle, and its length.
   - **What the clip is:** two or three sentences, with its best quote. Genre, main character, turn or spine, hook line, and the line or face it ends on.
   - Other takes of the same lines, and possible B-roll times.
   - Concerns: stale content, needs context, picture quality (look at a frame or two: too dark, washed out, soft, or a face filter over the speaker), anything on the avoid list.
   - **Can the footage show it?** If the story is about something other than the person talking (a group, a place, an
     event), search for it now: `tools/visual.py find <date> "<query>"` (README, "Picture search"), then look at the sheet. List the
     shots by time for each key beat. **If a key beat has no usable shot, don't pitch the clip**, or pitch it as needing footage and say what's missing.
   - **Who will it attract?** Safe, edgy or risky. A clip that invites a pile-on often never gets posted, so risky ones go in the
     runners-up with the reason, not in the list, unless the creator asked for it.
   - **What will a stranger ask?** Who is this, what's this place called, how did they meet? Find the answer in the recording, or ask with the pitch. If the clip
     is useless without it (a place nobody names), don't pitch it.
   - **Is it private?** For a recent death or other private family news, mark it **ask first**: nothing is cut until the creator says yes, however tender the moment is.
   - **Does the creator need to weigh in first?** For an explainer, write their point in one sentence and mark it **ask first**.
4. **Write `work/pitches.md`**, and a short numbered list for the creator: title, time, length, and one line on whose story it is and how it ends.
5. **The producer reviews the list and sends it.** Don't wait for the creator, except on **ask first** pitches. One they drop is dropped at any point, without pushback.
6. **Set up each clip:**
   - A contact sheet of 4+ frames across the range (`tools/contact-sheet.sh`). Pick crop_x from where the person and the
     action are, never a default centre.
   - `tools/make-select.sh <date> NN-slug "<in>-<out>" <crop_x> "<why: the pitch in one line, with the best quote>"`.
     One continuous range with handles; nothing is cut yet.
   - Add to `edit.txt`: the pitch text and `[rough cut started <date>]`.
   - Mark any the creator drops as `[dropped <date>]` in `pitches.md`.
