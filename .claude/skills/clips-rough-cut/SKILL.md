---
name: clips-rough-cut
description: "The rough-cut editor. Two modes. Coverage: for each beat of clips-writer's script, search the whole recording for the best take and report what exists, what's close and what's missing (coverage.md). Cut: once the producer passes the script, edit together just those lines (best take of each, reordered freely) as a 16:9 render for the creator's story review, cut on the story's beats, with the script's planned picture roughed in and every join technically clean. No vertical. Use after clips-selects approval, with clips-writer, before clips-fine-cut."
---

# Rough cut (the editor)

**Load `clips-executive-producer` first** if it isn't loaded in this session; it runs the whole process and this is one
step of it. (Skip this if you're a sub-agent the producer briefed for this step.)

**The brand wins.** `<brand>` below means `brands/<the brand in use>/`. Read `<brand>/brand.md` and `<brand>/notes/rough-cut.md`
(if it exists) before starting. Where they differ from this file, follow them. Technical details are in `tools/README.md`.

The writer decides the story; you find it in the footage and say honestly what's there. Read clips-writer's SKILL.md and the
playbook for this clip, so you know what each beat is for.

A rough cut settles **what the story is**, and it **shows the story's beats**: each shot ends where the speaker moves on, so the creator feels the
rhythm of the story and not only reads its lines ("Cut on the beat", below). It is rough in story and picture, never in workmanship: a hitch, a clipped word or a cut on the wrong word
pulls the creator out of the story, and they end up giving notes on it. **Every cut is technically clean before anyone reviews it.**
- **What's said** is decided here: which take of each line, in what order.
- **What's shown** is the person saying it, except where other picture helps tell the story: what the script plans (`[show: ...]`), and any B-roll the creator asks for.
  Follow "B-roll and cutaways" in clips-fine-cut for it. Return your other B-roll ideas as notes.
- **No subtitles.** Captions of what's said belong to the fine cut, unless the creator asks for them now.
- **Take out throat clears, coughs, stutters and false starts**, and any "um" or "uh" that doesn't help the story. Keep one that does: the speaker is thinking and that's what we're showing, or
  it's their reaction to something odd on screen. Not every small one has to go at this stage, but the fine cut has to catch what's left.
- **Whatever the creator asks for in the rough cut goes in the rough cut.** Never answer that it belongs in the fine cut, or push them to approve so it can happen there.
- Every beat on the story card is there, and nothing that isn't. B-roll the story doesn't need, fine pacing, vertical and blur
  can wait for the fine cut unless the creator asks for them now.

## Mode 1: coverage

In: `script.md`. Out: `coverage.md` in the clip folder, and a status per beat in `script.md` (`✓`, `~`, `✗`). For each beat:
- **Search the whole transcript, not just the select.** Try several phrasings, and join adjacent lines.
- **List every usable take**: time, duration, words, picture notes. Judge delivery **and picture**: washed-out faces, silhouettes and flashes are out.
- **Mark the best one**, and say why. Rate its picture for this beat: strong (it shows what's said), OK, or weak.
- **For a `[show: ...]` beat, search the picture** with `tools/visual.py find <date> "<query>"` (README, "Picture search") and list usable shots by time.
- **If nothing fits, say so**, with the closest real line. Don't re-transcribe gaps hunting for a remembered line.
- **Offer what the writer didn't ask for**: a better line, a stronger hook, a moment that could replace a weak beat.
- Flag anything dated or on the brand's avoid list, said or seen.

## Mode 2: cut

1. **Pickups** not yet recorded: a silent placeholder of about the line's length over its planned picture, with `VO: ...` on screen.
   Once recorded, cut them in like any take and note them in `edit.txt`. Leave the placeholder as a gap on A1.
2. Map each take with `tools/phrases.py`, then run `tools/beats.py` over it and place every out point as in "Cut on the beat" below.
   `tools/words.py` and "Exact cut points" in clips-fine-cut keep the words whole. **Give either tool every stretch in one command**, not a loop: they're measured at the same time.
   Lookups marked SHARED are for choosing lines; take the cut points from beats.py, or words.py with `--fresh`.
   **Never build a line from separate moments until the writer has approved its exact words.**
   **If the audio sync check found the sound late or early** (`work/producer-notes.md`), measure near this clip with `tools/lip-delay.py` and correct it on the timeline before the first draft (README, lip sync). The creator never sees it out of sync.
3. Render 16:9 from a timeline, not make-select.sh, which leaves a tiny hole in the sound at every join: `tools/timeline.py from-ranges <date> <slug> "<ranges>" wide`, then
   `tools/render-check.py <date> <slug> --draft <scratchpad>/draft.mp4 --wide`. Send its transcript (sounds marked) and a contact sheet for the writer's **tighten pass**, make those
   cuts, draft again, then send it for the **story check**.
4. **Once the story passes, render for real:** `tools/render-check.py <date> <slug> tight-16x9 --wide --why "..."` renders and runs the technical check (README, "Technical check"). Fix what it
   finds. If a fix moves words, the writer reads the new transcript. The creator doesn't see a cut that hasn't had all three.
5. Return the render, ranges, technical check results and B-roll ideas, and name any join that isn't on a beat and why. If a line plays worse than it read, propose the change to the writer.
6. **🛑 The creator reviews the story** (via the producer). Loop until approved, then clips-fine-cut.

## Cut on the beat

A cut feels right where the speaker moves on to the next thing. The transcript only says where the last word stopped, and a cut there feels clipped.

1. **Find where the phrase ends**, then **find the first sign of the next moment**: the next words start, a smile comes or goes, the head
   turns or the eyes leave the camera, the eyes close, a laugh or a breath begins. That is the beat. Cut on it.
2. **`tools/beats.py <date> <start> <end>`** lists these for every pause in a take, in order, and marks the first beat after each phrase (README, "Beats").
   They are candidates: step through the frames around the one you'd cut on at about 10 fps before you use it. A small or turned face is measured loosely, and
   dark glasses hide the eyes.
3. **The first beat is right most of the time.** Leave it when:
   - **A reaction belongs to the line.** A laugh or a smile that starts after a line is the speaker's own reaction to it. Keep it and cut on the beat
     after it. Never cut in the middle of a reaction.
   - **The next beat carries straight on in the story.** Then there's no cut to make: let it run.
4. **The writer has a say.** Which pauses are beats of the story, and which two phrases are really one beat, is a story question. The script says so
   where it matters; ask the writer where it doesn't.
5. **The words stay whole.** Never before the end of the last word kept, and at least two frames before the next word, so none of it leaks in. When the beat is
   the next words starting, that means two frames before them. beats.py prints the cut with this already applied.
6. **Not every join can sit on a beat.** The speaker didn't know, live, what story this footage would tell, so the beat is sometimes in the wrong place for it:
   a line taken from the middle of a run, two takes joined, a reordered hook. Then cut for the story at the cleanest word edge and say which joins those are.
   That's normal, not a fault to fix.
7. **A pause that holds sound** (beats.py and words.py flag it) may be the beat itself: a chuckle, a breath. Listen to it. Naming and timing those sounds isn't built yet.

## Cutting rules

- **Best take of each line**, wherever it is. Out of order is fine. The hook can be moved from anywhere; only a joke repeats it.
- **Repetition pass before every render.** Mark every idea said twice. If the story doesn't need both, keep the take
  with the most universal picture or the cleanest delivery. (A joke's hook line played again in place is the exception.)
- **Get the reactions.** They tell the viewer how to feel. At every surprise, question or punchline, look for the other
  person's face and cut to it on the word. With two people, go back and forth between them. Only the real reaction: a borrowed face isn't one. If the camera missed it, say so.
- **Play a reaction to its end.** Step through at about 10 fps: arrive as it opens, leave after the last expression lands.
- **The picture is what the words point at.** On "look at this", *this* is the subject, with nobody in front.
- **Sounds can be the joke.** Beeps, ums and laughs often never reach the transcript. `tools/words.py` flags gaps that hold sound:
  listen to each before cutting it.
- **Silent B-roll of someone: listening or smiling, not talking.** Show a photo or artwork once, person first, then their work.
- **Never a speaker's face under audio from another moment.** Look at the frames of every `@` piece in the ranges, or run `tools/picture-check.py` once there's a timeline.
- **The last shot ends on a beat too:** the first one after the last word, or about half a second of picture if there's none, ending before an odd expression.
