---
name: clips-social
description: "Social media manager for finished clips. Schedule an approved clip to the brand's connected platforms (Instagram, TikTok, YouTube Shorts, Facebook, Threads) through Metricool, with the creator's caption and YouTube title, @mentions from the brand's handle book, and the video uploaded through a temporary Cloudflare tunnel. Also checks what has already been posted. Use after final approval, when the user says to post or schedule a clip, or asks what's been posted."
---

# Social

**Load `clips-executive-producer` first** if it isn't loaded in this session; it runs the whole process and this is one
step of it. (Skip this if you're a sub-agent the producer briefed for this step.)

**The brand wins.** `<brand>` below means `brands/<the brand in use>/`. Read `<brand>/brand.md`, `<brand>/social.md`
(accounts, schedule, how they write), `<brand>/handles.md` and `<brand>/posting-log.md` before starting. Where they differ
from this file, follow them. Technical details are in `tools/README.md`.

The last step of a clip. The creator approves a final, gives a caption and a YouTube title, and this skill schedules it. **They write the
words; never post anything they haven't said yes to.** Publishing is public and can't be taken back.

**Right brand, right account.** Before the first post of a session, call `getBrandSettings` and check that the brand it returns for
`metricool.blog_id` (in `<brand>/config.json`) is the one you mean, and that its connected networks match `social.md`. If the id is empty or doesn't
match, stop and ask. If the Metricool tools are missing, the connector needs connecting (claude.ai → Settings → Connectors) and a new session.
A brand that doesn't use Metricool: hand over the file, caption and title for posting by hand, and keep the log.

## What the creator gives you, per clip

1. **Which clip** and **which day** (default: the next free slot by the schedule in `social.md`, counted from the last row of the posting log).
2. **Caption**, the same on every platform unless it has @mentions. Keep their words. If dictated, clean up misheard words, grammar and
   repeats, and show every change before scheduling. Hashtags lowercase, no spaces.
3. **YouTube title** (YouTube only). Fix only misheard words and capitals.

They may fill these in on a batch's **finals page** (README, "Finals page"). If a word could be heard two ways, ask before posting: it may
be a deliberate joke. When anything is unclear, show the full post (date, time, platforms, caption, title) and ask once. When they've given
everything and said to schedule it, that's the yes.

## @mentions

- Write the draft with `[Name]` placeholders and look each up in `<brand>/handles.md`.
- Use a handle on a platform only if it's in the book for that platform. `none` or missing means the
  plain name there. To add someone, check their profile page on that platform yourself (built-in
  browser; name, bio, location and links must match) and record the handle with the date.
- The Metricool API takes **one `text` for all providers of a post.** If the captions differ by
  platform, create one scheduled post per platform, all at the same time. If they're all the same,
  one post with all the providers.

## Steps

1. **Check the clip is approved:** `<project>/NN-slug.mp4` exists (a video in the project folder
   = approved). Not in `work/`. Check it hasn't been posted already (posting log; see "What's been
   posted" below if in doubt).
2. **Serve it through a Cloudflare quick tunnel** (Metricool only takes a public URL, Google Drive or
   Dropbox; local files can't be uploaded):
   ```bash
   S=<scratchpad>/share && mkdir -p "$S" && cp "<project>/NN-slug.mp4" "$S/<slug>.mp4"
   cd "$S" && python3 -m http.server 8765 --bind 127.0.0.1          # background
   cloudflared tunnel --no-autoupdate --url http://127.0.0.1:8765 2>&1 | tee <scratchpad>/cloudflared.log   # background
   ```
   - The share folder holds **only that one file**: never serve the project.
   - Wait for `Registered tunnel connection` in the log, then take the `*.trycloudflare.com` host.
   - The address can take a minute to appear: wait until `dig +short @1.1.1.1 $H` answers before testing.
     For several approved clips in one go, the folder may hold just those files.
   - Test it through Cloudflare's DNS, not the Mac's (the Mac caches a failed lookup if you test too
     early, and then curl returns `000` for a minute or more):
     `IP=$(dig +short @1.1.1.1 $H | head -1); curl -sI --resolve $H:443:$IP https://$H/<slug>.mp4` → 200.
3. **Schedule** with `createScheduledPost` (`blogId` = `metricool.blog_id` in `<brand>/config.json`, `date` e.g. `2026-12-24T10:00:00-08:00`).
   The `info` JSON that works:
   ```json
   {"autoPublish": true, "draft": false, "descendants": [], "firstCommentText": "",
    "hasNotReadNotes": false, "shortener": false, "mediaAltText": [],
    "media": ["https://<host>.trycloudflare.com/<slug>.mp4"],
    "providers": [{"network":"instagram"},{"network":"tiktok"},{"network":"youtube"},
                  {"network":"facebook"},{"network":"threads"}],
    "publicationDate": {"dateTime": "2026-12-24T10:00:00", "timezone": "<metricool.timezone>"},
    "text": "<caption>\n\n#tag1 #tag2 #tag3",
    "instagramData": {"type": "REEL", "showReelOnFeed": true},
    "tiktokData": {"privacyOption": "PUBLIC_TO_EVERYONE", "title": "<same caption text>"},
    "youtubeData": {"title": "<their title>", "type": "short", "privacy": "public", "madeForKids": false},
    "facebookData": {"type": "REEL"},
    "threadsData": {}}
   ```
   - **TikTok requires `tiktokData.title`**: it is the TikTok caption, so it's the same caption text.
   - Leave the AI-content flags false, unless the clip uses a cloned voice or other generated
     audio or picture; then ask the creator about setting `isAiGenerated` / `isAiGeneratedContent` / `isAigc`.
   - Instagram collab posts (`instagramData.collaborators`) are possible: offer only when the creator @mentions
     someone the clip is about.
   - On an error, relay it and fix the field; never change the caption to make it fit.
4. **Check Metricool kept a copy.** The response's `media` should now be a
   `static.metricool.com/planner/...mp4` URL. `curl -sI` it: `content-length` must equal the final's
   size in bytes. (Metricool copies the file when the post is created, so the tunnel isn't needed later.)
   All providers should read `PENDING`.
5. **Shut down:** stop the tunnel and the server (by their task ids), delete the share folder.
6. **Record it:**
   - Add a row to `<brand>/posting-log.md` (date, clip, YouTube title, caption, Metricool post id).
   - Add to the clip's `work/NN-slug/edit.txt`:
     `[scheduled <today>] Metricool post <id>, <date and time> on <platforms>. Caption: … YouTube title: …`
7. **Tell the creator:** the date and time, platforms, caption and title as scheduled, the planner link from
   the response (`plannerUrl`), the schedule so far, and the next free slot.

## Changing or cancelling a scheduled post

- `getScheduledPosts` (the brand's id, a date range, timezone) lists what's waiting; `updateScheduledPost`
  changes one (send back the full post as returned, with your change). Only on the creator's word.
- An update gives the post a **new id** (the uuid stays); update the posting log.
- The connector has no delete. To cancel, the creator deletes it in Metricool (give them the planner link).

## What's been posted

- Check the profiles themselves (links in `social.md`), not just Metricool's analytics, which lag and miss some YouTube Shorts.
- **Match by title or content you've confirmed, never by guessing from a caption.**

## Things to know

- **Un-approving.** If the creator pulls an approved clip, move `NN-slug.mp4` back to `work/NN-slug/final.mp4`, add an `[un-approved <date>]` note to
  its `edit.txt`, and don't schedule it.
- `NN-slug.txt` caption files are a first draft and a record, not kept in sync with what was posted.
- Fact-check when asked, or when a clip states facts: search, cite sources, and say which claims check out.
