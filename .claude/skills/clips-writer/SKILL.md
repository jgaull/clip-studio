---
name: clips-writer
description: "Write the script for one pitch before it's cut: the story the clip should tell, beat by beat, using only lines the creator really said (or a few pickups they'd record). Works in a loop with the clips-rough-cut editor, who reports which beats the footage covers, until the script is tight and covered. Also runs the tighten pass and the story check on every cut. Genre playbooks in references/ (how-to, comedy, people, invite, recap, hooks). Use after clips-selects approval, before clips-rough-cut renders."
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

## Start with the story card

Settle whose story it is and what it's about before writing a beat. It goes at the top of `script.md`, one line each:

```
MAIN CHARACTER  the person whose problem this is, not always the one with the camera
WANTS           what they're after
IN THE WAY      what stops them
TURN            what changes, and the moment it happens (small is fine: someone gets encouraged)
ENDING          how it's settled, and the last thing we see or hear ("How does it end?", below)
VIEWER NEEDS    what must they already know for the turn and the ending to make sense? Who, what they do or made, how they know each other, where we are, what happened before
NOT ABOUT       good material that belongs to another story
```

- **Fill it from the footage.** If TURN or ENDING is empty, there's no clip yet: tell the producer now, not after a cut.
- **VIEWER NEEDS: work backwards from each key line.** Ask "what does the viewer need to know to understand this?", then ask it again of the answer. "We lost twice" needs two games,
  so we see both start. Each item gets a line, a picture or a sound in the first script; an on-screen title only as a last resort (clips-fine-cut, "B-roll and cutaways"). Find out names, handles and how
  they met now. Missing introductions are the most common reason a cut comes back.
- **Jokes** use SETUP, THE ASSUMPTION, THE PUNCH, ENDING and VIEWER NEEDS. **How-tos** use QUESTION, ANSWER, WHY BELIEVE IT, ENDING and VIEWER NEEDS.
- **Every beat serves the card.** A beautiful line that serves NOT ABOUT stays out.
- If a note changes any line of the card, rewrite the card first, then the whole script. Don't patch the old one.

## How does it end?

Answer this for every clip before you write the beats. The hook opens a question; the ending settles it, and then the clip stops.

- **A joke** ends on the punchline, or on the reaction that tops it.
- **A story** ends when the conflict is settled: they get it, they don't, or something changes. In a short that can be the climax itself, if it answers the question. If it doesn't, add
  one line or look that shows how things turned out (the denouement), no more.
- **A how-to, a place or an invite** ends on the answer or the closer: what the viewer now knows or can go and do.

Then choose the last thing we see and hear. It can be a line, a face, a sound, a card or a hard cut, whatever lands it hardest. Offer the producer a stronger one if the footage supports it.
- **It isn't an ending** if the talking just stops, the subject changes, or the best moment came earlier and we're still going.
- **Nothing after it explains it.**
- **No ending in the footage?** Search the rest of the recording, then consider a pickup. Still none: tell the producer there's no clip yet.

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
- **A line is a beat.** The editor ends each shot where the speaker moves on (clips-rough-cut, "Cut on the beat"), and you decide what counts as one beat:
  two phrases that are one thought go on one line, so nobody cuts between them. Where a laugh, a look or a pause belongs to the line, say so
  (`[keep the laugh]`), and it stays.
- Version it and keep it current: if the cut changes the story, the script changes too.

## Length

About 1.5 minutes at most unless the brand says otherwise, and going over must be justified. Shorter is always fine. Joke 20–30 s, person 25–40 s, place 30–45 s, recap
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
7. **Tighten the script** (the pass below, on paper). Each line follows from the one before; nothing refers to something not yet named.
8. **Hand to the producer.**

## Tighten pass: on every cut, before the story check

Do it on the rendered cut, not only on paper: lines that read well turn out to be spare once you watch them. It runs on the rough cut
before the creator first sees it, and again on the fine cut. A writer who didn't make the cut does it, looking for **what can go**.

1. **Check the cut against the story card.** Is anything a stranger needs missing? Add it first, as briefly as you can. Then start removing.
   Trimming is where context gets lost: a VIEWER NEEDS item can be shortened, never dropped.
2. **List every shot** with one phrase: what does the viewer learn or feel here that they didn't a moment ago? No phrase, no shot.
   **Watch where each shot ends.** It should end as the speaker moves on, not as the last word stops. Name any shot that feels clipped or held too long, any
   cut that splits one beat in two, and any reaction that was cut off. Some joins can't sit on a beat, because the story needed a line the speaker ran straight through; the editor lists those.
3. **Find the doubles:** a line said twice, a point made in two ways, two shots doing the same job (three reactions in a row), a caption repeating
   another caption, a "yeah" that only agrees.
4. **Find the detours:** true and interesting, but not on the card. Reasons, side plans and second examples usually go.
5. **Test each remaining shot by removing it.** If the story still makes sense and still lands, leave it out.
6. **Protect what the story can't work without:** the setup, the turn, the payoff, a real reaction, and a breath before the big line. Tight isn't rushed.
   Also protect **the line only this person would say**, an odd image or a joke in their own words: it's often what people remember. And anything the creator
   praised or asked to have polished. If you'd still cut one of those, propose it; don't just do it.
7. **Return the shorter version** as a beat list with source times, the length before and after, and what went and why. "Nothing to cut" is allowed only with the
   phrase for every shot. The editor makes the cut; then the story check runs on the result.

## Story check: every cut goes back to a writer

Before the creator sees any version, a writer who didn't make the cut checks **what's on screen now**. This is not a defence of
old lines: cutting is good, and no cut has to be justified.

1. **Cold read.** Read only the transcript of the *rendered* clip, with sounds marked, before the script. In one sentence, what's the story? Where would a stranger be lost? Any half-sentence or unanswered question? For every "she", "they", "it", "that" and "you", say who or what it is, from the clip alone. Do we know who each person is before we're asked to care?
2. **Name what this story can't work without**: usually two to four things, such as the setup, the turn, the punch, a reaction, a sound.
3. **Check each one is there**, and that a stranger would catch it: whole, audible, visible, in the right place. Does everything else serve the story? If not, cut more.
4. **Test words against pictures** on a contact sheet: does the claim match what's shown?
5. **Check it against the story card:** is the main character's want clear early, is every VIEWER NEEDS item there before it matters, does the turn show?
   **Does it end?** Say in one phrase what the last few seconds settle. If you can't, or the clip runs on past it, it isn't a pass.
   A clip can make sense and still have spare shots. If you see any, it isn't a pass: send it back through the tighten pass.
6. **Verdict in `script.md`:** `story check vN: pass`, or what to fix. Fix it, then check again. **A doubt is not a pass.** "The hook is only moderate" or "this isn't clear at once" goes
   under what to fix, with the change you'd make. The creator usually has the same doubt.

## Principles for every genre

- **Know the creator's point first.** For a clip that argues or explains, write it in one sentence. If the recording doesn't state it clearly, the producer asks; don't fill the gap from articles.
- **One idea per video.** If you can't say it in one sentence, it's two videos, or none.
- **Every line earns its place.** Extra material hurts understanding as well as pace (Mayer's coherence principle).
- **Define before you refer.** Say or show who or what it is before any "she", "they", "you", "it" or "that".
- **Set up the character before their story.** Who is this, what do they do, and what does it look or sound like? A stranger must know that before a struggle, an opinion or a payoff. Only the hook may come first, and then the introduction follows it at once.
- **Beware the curse of knowledge.** The creator knows this subject; the stranger scrolling past doesn't.
- **Approve the exact words of any line put together from separate moments**, a hook above all, before the editor builds it. Write it out as it will be heard and read it cold: is it good
  English, does it say what you mean, and did they mean it too? The producer doesn't make one up in a brief.
- **Each beat once, each line once**, in its best take. The one exception is a joke's hook line (`hooks`). Out of order is fine, and so is merging two moments that make the same point.
  **Reordering mustn't change what someone meant.** If a line will now answer something it didn't answer live, it must still be fair to them; tell the producer, who tells the creator.
- **Real words only.** Quote the transcript or label a pickup. To check exact words, give `tools/words.py` every stretch in one command.
- **Real audio over another shot** is fine when the speaker's mouth isn't visible and the picture is from the same scene. Say so to the producer.
- **Show, don't only tell.** Add a ≤4-word picture note where a beat is better shown.
- **Lines read from chat** play as the speaker's own, unless chat is part of the story: cut the question, cover the glance down.
- **Nothing dated, nothing on the brand's avoid list.**
- **Sound off.** Many people watch muted: the hook must work in picture and captions too.

## Sources
Chip & Dan Heath, *Made to Stick* ([curse of knowledge](https://heathbrothers.com/category/curse-of-knowledge)); Mayer's multimedia learning principles
([UNH summary](https://www.unh.edu/teaching-learning-resource-hub/sites/default/files/media/2023-06/itow-research-based-principles-for-designing-multimedia-instruction-mayer.pdf));
climax, resolution and denouement ([Reedsy](https://blog.reedsy.com/guide/plot/structure), [StudioBinder](https://www.studiobinder.com/blog/what-is-denouement-definition/));
documentary paper edits ([NYFA](https://www.nyfa.edu/student-resources/how-to-edit-an-interview-for-a-documentary/)).
