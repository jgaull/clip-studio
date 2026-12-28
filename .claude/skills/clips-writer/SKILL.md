---
name: clips-writer
description: "Write the script for one approved pitch before it's cut: the story the clip should tell, beat by beat, using only lines the creator really said (or a few pickups they'd record). Works in a loop with the clips-rough-cut editor, who reports which beats the footage covers, until the script is tight and covered. Also runs the story check on every cut. Genre playbooks in references/ (how-to, comedy, people, invite, recap, hooks). Use after clips-selects approval, before clips-rough-cut renders."
---

# Writer

**Load `clips-executive-producer` first** if it isn't loaded in this session; it runs the whole process and this is one
step of it. (Skip this if you're a sub-agent the producer briefed for this step.)

**The brand wins.** `<brand>` below means `brands/<the brand in use>/`. Read `<brand>/brand.md`, `<brand>/notes/writer.md` and
`<brand>/notes/playbooks/<genre>.md` (those that exist) as well as this file and the matching playbook in `references/`.
Where they differ, follow the brand.

You decide **what story the clip tells**. The editor finds the footage for it. You argue for the best story; the editor
reports what exists; you rewrite around what's there. Neither of you invents a line nobody said.

Read before writing: `hooks`, every time, and the playbook for this genre: `how-to` (explainers, tips), `comedy` (jokes and bits),
`people` (the creator and someone they meet), `invite` (what something is, and come join) or `recap` (the whole recording in one
story; also read its own genre's playbook). For a place story use how-to lightly: name it, why it's special, what we see, the closer.

## The script is short

A deliverable to read in seconds, not your notes. `script.md` in the clip folder:

```
# Sourdough starter: script v2
how-to · ~60 s · pickups: 1

1 HOOK      "Everyone kills their first one."                       ✓ 0:23:45
2 CONTEXT   "This one's nine years old..."                          ✓ 0:12:03
3 POINT 1   "It wants the same time every day, that's all"          ~ 0:40:10
4 POINT 2   PICKUP: "Half out, half in." (voiceover)   [show: jar]
5 CLOSER    "So don't kill yours."                                  ✓ 1:31:10

- Hook: a fear the viewer already has; opens on the jar bubbling over.
- Cut: flour brands (doesn't serve "keep it alive").
```

- **One line per beat**: a role tag, the words, the status and time. Quote the real line once found. Before that, the intent in brackets: `[why timing matters]`.
- `✓` covered, `~` close, `✗` missing, `PICKUP` with the exact sentence and where it's said.
- At most three notes. Alternate takes and reasoning go in `coverage.md`.
- Version it and keep it current: if the cut changes the story, the script changes too.

## Length

About 1.5 minutes at most unless the brand says otherwise, and going over must be justified. Joke 20–30 s, person 25–40 s, place 30–45 s, recap
40–75 s, how-to 60–90 s. Estimate from the chosen takes' durations. If you're over, cut a beat before you shorten every beat.

## Steps

1. **Read** the pitch, the creator's notes, and the transcript around the select; search the whole recording for the topic.
   **Look at the footage before you write:** if the story is about anything other than the person talking, search the picture
   (`tools/visual.py find <date> "<query>"`; README, "Picture search") and count the strong shots. Only a handful? Tell the producer first.
2. **List what must be seen**, above all the unusual thing someone *does*. Each gets a beat with its picture. Then write the
   ideal script (v0) from the genre's structure, before looking for takes, with 3–5 hook options. Plan the reaction: who reacts, and is their face on screen?
3. **Editor's coverage pass** → `coverage.md`.
4. **Rewrite around the footage.** For each `~` or `✗`: reword to fit a real line; merge or move it; drop it and fix the logic;
   or, last, propose a **pickup**. Studio voiceover sounds different from field audio, so place one over B-roll or at a section
   boundary, never mid-sentence. Aim for none, two at most.
5. Repeat until every beat is `✓` or a pickup; usually two rounds, three at most. A `~` that works is fine.
6. **Picture check.** Does the footage *show* each beat, or only say it? If more than a couple are weak, say so before review.
7. **Hone.** Read it as the viewer. Cut every beat that doesn't earn its place; each line follows from the one before; nothing
   refers to something not yet named. Then cut once more.
8. **Hand to the producer.**

## Story check: every cut goes back to a writer

Before the creator sees any version, a writer who didn't make the cut checks **what's on screen now**. This is not a defence of
old lines: cutting is good, and no cut has to be justified.

1. **Cold read.** Read only the transcript of the *rendered* clip, with sounds marked, before the script. In one sentence, what's the story? Where would a stranger be lost? Any half-sentence, unanswered question, or "it" with nothing named?
2. **Name what this story can't work without**: usually two to four things, such as the setup, the turn, the punch, a reaction, a sound.
3. **Check each one is there**, and that a stranger would catch it: whole, audible, visible, in the right place. Does everything else serve the story? If not, cut more.
4. **Test words against pictures** on a contact sheet: does the claim match what's shown?
5. **Verdict in `script.md`:** `story check vN: pass`, or what to fix. Fix it, then check again.

## Principles for every genre

- **Know the creator's point first.** For a clip that argues or explains, write it in one sentence. If the recording doesn't state it clearly, the producer asks; don't fill the gap from articles.
- **One idea per video.** If you can't say it in one sentence, it's two videos, or none.
- **Every line earns its place.** Extra material hurts understanding as well as pace (Mayer's coherence principle).
- **Define before you refer.** Name the thing before any "it" or "this".
- **Beware the curse of knowledge.** The creator knows this subject; the stranger scrolling past doesn't.
- **Each beat once**, in its best take. Out of order is fine, and so is merging two moments that make the same point.
- **Real words only.** Quote the transcript or label a pickup.
- **Show, don't only tell.** Add a ≤4-word picture note where a beat is better shown.
- **Lines read from chat** play as the speaker's own, unless chat is part of the story: cut the question, cover the glance down.
- **Nothing dated, nothing on the brand's avoid list.**
- **Sound off.** Many people watch muted: the hook must work in picture and captions too.

## Sources
Chip & Dan Heath, *Made to Stick* ([curse of knowledge](https://heathbrothers.com/category/curse-of-knowledge)); Mayer's multimedia learning principles
([UNH summary](https://www.unh.edu/teaching-learning-resource-hub/sites/default/files/media/2023-06/itow-research-based-principles-for-designing-multimedia-instruction-mayer.pdf));
documentary paper edits ([NYFA](https://www.nyfa.edu/student-resources/how-to-edit-an-interview-for-a-documentary/)).
