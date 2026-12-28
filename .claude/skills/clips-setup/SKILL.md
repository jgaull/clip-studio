---
name: clips-setup
description: "Set this clip studio up for a new creator, or add another brand to an existing setup. Installs the tools, interviews the creator, and fills in their brand folder (vision, caption style, folders, accounts). Use on a fresh copy of the repo, when tools/brand.py finds no brand, or when the user says they want to set up, add or finish a brand."
---

# Setup

Turns a fresh copy of this repo into one creator's clip studio, or adds a brand to one. Everything personal goes in `brands/`, which the
shared repo ignores. **Never write a creator's details into the shared files, and never copy one creator's brand folder as a starting point for another's.**

Find out where things stand first: `tools/setup.command --check`, `tools/brand.py list`, and `tools/brand.py check <brand>` for a half-finished one. Do only
what's missing. For a second brand, skip step 1 and the machine questions.

## 1. Tools

If `--check` reports anything missing, tell the user what will be installed and roughly how big it is (about 3.5 GB in all: ffmpeg, whisper and its
model, Python packages), and get a yes. Then run `tools/setup.command` in the Terminal panel. Homebrew needs their password, so they install that
themselves from brew.sh. It's Mac only.

## 2. Interview

Ask in small rounds, two to four questions at a time, in plain words. They may be dictating. Offer to read what already exists first (website, profiles, a few posts)
and draft answers for them to correct: that's quicker than a blank page. Skip anything they don't know yet.

1. **The brands.** Which one first? One folder per brand with its own audience, style or accounts. Two shows sharing all three are one brand.
2. **The footage.** What do they record with, how long, landscape or vertical, what resolution and frame rate? Get one real file and run
   `tools/normalize.py --check` on it. **Do this early.** It says whether the footage fits, will be converted, or can't be used, and the process suits
   long recordings of someone talking. If their footage is something else, say plainly what works today and what would have to be built (README, "Source format").
3. **Storage.** Where should projects live (a long recording can be 70 GB), where are recordings backed up, and where should finished projects be archived (`projects_backup_dir` in machine.json)? Use exact paths, and check each exists.
4. **Vision.** What it is, who it's for, what the clips should showcase, the goal, the tone, what to avoid, three short videos they love and why.
5. **How they like to work.** Phone or computer, how much detail, which checkpoints, who else approves.
6. **Captions.** A screenshot of captions they like, theirs or someone else's.
7. **Accounts.** Platforms and handles, how often to post, Metricool or by hand, examples of captions they've written.

## 3. Fill in the brand

1. `mkdir -p brands && cp -R templates/brand brands/<slug>` (lowercase, hyphens). On a first setup, also copy `templates/machine.md` and
   `templates/machine.json` into `brands/`. **Never overwrite an existing brand or machine file.**
2. Write their answers in, in their words. Replace each `[FILL IN: ...]` or, if it's unknown, with "Not decided yet". Don't invent a vision for them.
3. `config.json`: `projects_dir` (relative to the brand folder, or absolute), `recordings_dir` (the backup folder; empty means **no
   backups**, so make sure they know), `metricool`. With the Metricool connector, `getBrandSettings` lists their brands and ids: match
   by name and confirm it with them.
4. `machine.json`: `default_brand` only if one brand is used most; with several equal ones leave it empty, so tools ask instead of assuming.
   `sd_recording` and `relabel_ts_2997` only for a stream recorder that needs them (clips-media 2a, 2b).
5. **Captions:** render two or three candidates over a frame of their footage, next to their screenshot, and let them pick. Then set `captions`.
6. `mkdir` the projects folder, then `tools/brand.py check <slug>` until only things they've chosen to leave are listed.

## 4. Back it up

`brands/` isn't in the shared repo, so nothing backs it up yet. Offer to make it its own Git repo (`git -C brands init`, a first commit) and, only if they say
yes, a **private** GitHub repo for it. No footage goes in it: if `projects_dir` is inside `brands/`, add it to `brands/.gitignore` first.

## 5. First run

Suggest one real recording, start to finish, with `clips-executive-producer`. Say that the first batch is where the process learns their taste: every
note goes into `brands/<slug>/notes/`. Read them back a one-paragraph summary of the brand, and ask what's wrong with it.
