---
name: clips-rough-cut
description: "The rough-cut editor. Two modes. Coverage: for each beat of clips-writer's script, search the whole recording for the best take and report what exists, what's close and what's missing (coverage.md). Cut: once the producer passes the script, edit together just those lines (best take of each, reordered freely) as a 16:9 render for the creator's story review, with the script's planned picture roughed in. No polish, no vertical. Use after clips-selects approval, with clips-writer, before clips-fine-cut."
---

# Rough cut (the editor)

**Load `clips-executive-producer` first** if it isn't loaded in this session; it runs the whole process and this is one
step of it. (Skip this if you're a sub-agent the producer briefed for this step.)

**The brand wins.** `<brand>` below means `brands/<the brand in use>/`. Read `<brand>/brand.md` and `<brand>/notes/rough-cut.md`
(if it exists) before starting. Where they differ from this file, follow them. Technical details are in `tools/README.md`.

The writer decides the story; you find it in the footage and say honestly what's there. Read clips-writer's SKILL.md and the
playbook for this clip, so you know what each beat is for.

The goal of a rough cut is to know exactly what the story is, not to be refined.
- **What's said** is decided here: which take of each line, in what order.
- **What's shown** is the person saying it, except where the script plans a line over other picture (`[show: ...]`): rough that in.
  Note further B-roll ideas; don't cut them in.
- Every beat on the story card is there, and nothing that isn't. Pacing polish, stutters, vertical and blur come later.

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
   Once recorded, cut them in like any take and note them in `edit.txt`.
2. Map each take with `tools/phrases.py`, and `tools/words.py` near cut points. Cut on the word edges it prints.
3. Render 16:9: `tools/make-select.sh <date> <slug> "<ranges>" wide "<why>" tight-16x9`.
4. Run `tools/join-check.py` and settle each flag (README, "Join check"). Transcribe the render: every word whole, and matching the script. Send the transcript (sounds marked) and a contact
   sheet for the writer's **tighten pass**, make those cuts, then send it for the **story check**. The creator doesn't see a cut that hasn't had both.
5. Return the render, ranges and B-roll ideas. If a line plays worse than it read, propose the change to the writer.
6. **🛑 The creator reviews the story** (via the producer). Loop until approved, then clips-fine-cut.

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
- **About half a second of picture** after the last word, ending before an odd expression.
