# Clip studio

Turns long recordings into finished vertical shorts, with Claude Code as the production team: it pitches moments, writes and cuts the story, frames it for
vertical, captions it and schedules it.

## How a batch goes

1. **Ideas.** Give Claude a recording. While it's being copied and transcribed, Claude asks if you have goals or ideas; it's fine if you don't. You get 5 to 10 ideas.
2. **Rough cut.** Every idea is cut, just to tell the story. You approve each one, ask for changes, or drop it.
3. **Fine cut.** Each one you approve goes straight here: vertical crop, captions, sound, and all the detail. You approve the finished video.
4. **Post.** You write the title and description, and Claude schedules it.

Every message and review page says where you are, what Claude needs from you, and what happens next.

## Start

1. Clone this repo on a Mac and open the folder in Claude Code.
2. Say **"set up my clip studio"**. Claude starts installing the tools (about 3.5 GB), and asks about your brand while they download. This is one-time setup; no video gets made yet.
3. When Claude says setup is complete, start a **new session** in the same folder (worktree off) and say **"make clips from this video"**.

## What's shared and what's yours

| Shared, in this repo | Yours, in `brands/` (ignored here) |
|---|---|
| `.claude/skills/clips-*`: the process | `brands/<brand>/`: vision, house rules, caption style, accounts, posting log |
| `tools/`: cutting, captions, blur, audio | `brands/machine.*`: your drives, cards and recording format |
| `templates/`: blank brand, review pages | footage: wherever you say |

- **Several brands:** one folder each. Say which one you're working on. To add one, say "add a brand".
- **Back up `brands/`** as its own private repo; this one ignores it.
- **Get improvements** with `git pull`. Your brand files aren't touched.

## Limits today

- Mac only.
- Recordings need to be 1920x1080 landscape at about 30 fps. The process is built around long recordings of someone talking.
- Scheduling posts goes through [Metricool](https://metricool.com); otherwise post by hand.

`tools/models/yamnet.*` is Google's YAMNet (Apache License 2.0).
