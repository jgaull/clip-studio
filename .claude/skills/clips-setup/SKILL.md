---
name: clips-setup
description: "Set this clip studio up for a new creator, or add another brand to an existing setup. Installs the tools, interviews the creator, and fills in their brand folder (vision, folders, accounts). Use on a fresh copy of the repo, when tools/brand.py finds no brand, or when the user says they want to set up, add or finish a brand."
---

# Setup

Turns a fresh copy of this repo into one creator's clip studio, or adds a brand to one. Everything personal goes in `brands/`, which the
shared repo ignores. **Never write a creator's details into the shared files, and never copy one creator's brand folder as a starting point for another's.**

Find out where things stand first: `tools/setup.command --check`, `tools/brand.py list`, and `tools/brand.py check <brand>` for a half-finished one. Do only
what's missing. For a second brand, skip step 1 and the machine questions.

## This is setup, not a video

Someone new can't tell setup from making a video unless you say so. **No clip work happens in this session**: no ingesting, transcribing, pitching or cutting,
and don't suggest starting until step 5.

- **Open by saying so**, in your own words: "This is the one-time setup. We'll install the tools, then I'll ask about your brand and save your answers. We're not
  making a video yet: once setup is done, you'll start your first one in a new session."
- **Say where they are** at the start of each interview round ("Setup, 3 of 6: storage"), and put the setup steps, ending with "Setup complete", on the task list.
- **When you ask for a file, say what it's for.** The sample recording only checks the format.
- **If they bring up a video or a clip idea**, or arrived by asking for clips, say you'll get to it right after setup, note it for the starter message in step 5, and go on with
  the next setup question. If they insist on starting now, tell them what's still missing and let them decide.

## 1. Start the installs first

The downloads take a while and the interview doesn't need them, so **get the installs running before asking anything about the brand, then interview while
they run.** Don't mix brand questions into this step: the only things to settle here are the yes and, if needed, Homebrew.

1. If `--check` reports anything missing, say what will be installed and roughly how big it is (about 3.5 GB in all: ffmpeg, whisper and its model, Python
   packages), and get one yes for all of it. It's Mac only.
2. Start it:
   - **Homebrew is there:** run `tools/setup.command` yourself with the Bash tool's `run_in_background`. It asks nothing, and you're told when it ends.
     Don't run it in the foreground: that blocks the chat, and the user can't answer you.
   - **Homebrew is missing:** it needs their password, so they run it themselves in the Terminal panel. Give them this one line, which goes straight on to
     the rest, so they aren't needed again:

     ```bash
     /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)" && tools/setup.command
     ```

     They press Return and type their password when it asks (nothing shows as they type). Wait only until they say that's done and it's running, not until
     it finishes. If a "Command Line Tools" window opens, they click Install.
3. Say "That's installing in the background. Meanwhile, tell me about your brand," and ask the first round of step 2 in the same message.

While it runs, don't sleep, poll in a loop or make them wait. In the Terminal panel nothing tells you when it ends, so look between interview rounds
(`read_terminal`, or `tools/setup.command --check`). When it ends with `STATUS: DONE`, mention it in a line and carry on. If it says `STATUS: FAILED`, fix
it and run it again (it only adds what's missing), without dropping the interview. Bring the user in only for something they alone can do.

## 2. Interview, while that installs

**Only one thing here needs the installs:** `tools/normalize.py --check` (question 2, needs ffmpeg). If ffmpeg isn't in yet, take the file now, go on to the next
question, and run it when it's ready. Ask in plain chat messages, so they can answer at length.

Ask in small rounds, two to four questions at a time, in plain words. They may be dictating. Offer to read what already exists first (website, profiles, a few posts)
and draft answers for them to correct: that's quicker than a blank page. Skip anything they don't know yet.

1. **The brands.** Which one first? One folder per brand with its own audience, style or accounts. Two shows sharing all three are one brand.
2. **The footage.** What do they record with, how long, landscape or vertical, what resolution and frame rate? Get one real file, only as a sample, and run
   `tools/normalize.py --check` on it. **Do this as soon as ffmpeg is in** (it's the first thing installed). It says whether the footage fits, will be converted, or can't be used, and the process suits
   long recordings of someone talking. If their footage is something else, say plainly what works today and what would have to be built (README, "Source format").
3. **Storage.** Where should projects live (a long recording can be 70 GB), where are recordings backed up, and where should finished projects be archived (`projects_backup_dir` in machine.json)? Use exact paths, and check each exists.
4. **Vision.** What it is, who it's for, what the clips should showcase, the goal, the tone, what to avoid, three short videos they love and why.
5. **How they like to work.** Phone or computer, how much detail, which checkpoints, who else approves.
6. **Accounts.** Platforms and handles, how often to post, Metricool or by hand, examples of post captions they've written.

**Don't ask about the style of the on-screen captions.** The first video uses the studio's default, and they're offered their own style once they've seen it on a real clip
(clips-subtitles, "The first video"). If they bring it up, say that, and save what they said or sent in `brands/<slug>/notes/subtitles.md`.

## 3. Fill in the brand

1. `mkdir -p brands && cp -R templates/brand brands/<slug>` (lowercase, hyphens). On a first setup, also copy `templates/machine.md` and
   `templates/machine.json` into `brands/`. **Never overwrite an existing brand or machine file.**
2. Write their answers in, in their words. Replace each `[FILL IN: ...]` or, if it's unknown, with "Not decided yet". Don't invent a vision for them.
3. `config.json`: `projects_dir` (relative to the brand folder, or absolute), `recordings_dir` (the backup folder; empty means **no
   backups**, so make sure they know), `metricool`. With the Metricool connector, `getBrandSettings` lists their brands and ids: match
   by name and confirm it with them.
4. `machine.json`: `default_brand` only if one brand is used most; with several equal ones leave it empty, so tools ask instead of assuming.
   `sd_recording` and `relabel_ts_2997` only for a stream recorder that needs them (clips-media 2a, 2b).
5. Leave `captions` out of `config.json`: without it the tools use the default style, and that's how later sessions know no style has been chosen yet.
6. `mkdir` the projects folder, then `tools/brand.py check <slug>` until only things they've chosen to leave are listed.
7. Before going on, `tools/setup.command --check` must say `0 missing`.

## 4. Back it up

`brands/` isn't in the shared repo, so nothing backs it up yet. Offer to make it its own Git repo (`git -C brands init`, a first commit) and, only if they say
yes, a **private** GitHub repo for it. No footage goes in it: if `projects_dir` is inside `brands/`, add it to `brands/.gitignore` first.

## 5. Finish setup, then hand off to a new session

Setup is complete when all of these are true. Until then, keep going, and don't mention starting a video:
- `tools/setup.command --check` says `0 missing`.
- `tools/brand.py check <slug>` lists only things they've chosen to leave, and no `[FILL IN]` blanks.
- You've read them back a one-paragraph summary of the brand, asked what's wrong with it, and saved the corrections.
- Everything useful they said is in `brands/`. The next session sees only the files, not this conversation.

Then say plainly: **"Setup is complete. You're ready to make your first video."** Ask them to start it in a **new session**, and say why: this one is full of setup
talk, and a fresh one gives the video Claude's full attention. Their brand is saved, so they won't have to repeat anything. Give them:

1. **How:** start a new session in this same folder, with the worktree option off. (`brands/` isn't in Git, so a worktree wouldn't have their brand.)
2. **What to paste:** a starter message in a code block, filled in: "Make clips from <path to the recording>", with the brand's name if there are several, plus any clip
   ideas they mentioned. No recording yet: tell them to say "make clips from this video" when they have one.
3. **What to expect:** the first batch is where the process learns their taste, so more notes than usual is normal. Each one is saved for next time.

End there. If they ask for clips in this session anyway, recommend the new one once more, then do as they choose.
