# Clip studio

Turns long recordings into finished vertical shorts. The process (`.claude/skills/clips-*`, `tools/`, `templates/`) is shared by several creators. Everything
about one creator is in `brands/`, which this repo ignores.

**Any time the user asks to make clips from a video, load the `clips-executive-producer` skill first, before any other tool or skill.** Any video counts:
their own recordings, a friend's stream, a VOD, a phone video. So does any part of the job:
- downloading or looking at footage that clips might come from
- pitching, cutting, fixing, captioning or reviewing clips
- picking up clips that are already in progress, including after the conversation has been summarized

Then open with one line, "Running this as executive producer for <brand>", and put the tighten pass, the story check (step 3c) and the retrospective (step 9) on the task list
as their own steps. The first two run before the creator sees a cut, and so does the technical check: no hitches, clipped words or misplaced cuts, in a rough cut too. If a step gets skipped, say which and why.

The other `clips-*` skills are single steps inside that process; don't run them from here without the producer. Exceptions: `clips-setup`, and a
sub-agent the producer briefed for one step.

**No brand yet** (`tools/brand.py list` prints nothing): load `clips-setup` instead of the producer, even if they asked for clips. Setup is its own session: finish it, then the first video
starts in a new one.

**Keep shared and personal apart.** Taste, names, accounts, private paths and lessons about one creator go in `brands/`. Bug fixes and craft rules that help
anyone go in the shared files, which must never name a creator, brand, account or specific clip. When unsure, use `brands/`.
The producer skill has the full table.
