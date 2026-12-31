---
name: clips-vertical
description: "Crop a finished 16:9 cut to 9:16 (headroom, nose room, horizon, subject on centre or thirds, one smooth start-to-end pan per shot) and render final.mp4. Use after clips-fine-cut."
---

# Vertical framing

**Load `clips-executive-producer` first** if it isn't loaded in this session; it runs the whole process and this is one
step of it. (Skip this if you're a sub-agent the producer briefed for this step.)

**The brand wins.** `<brand>` below means `brands/<the brand in use>/`. Read `<brand>/brand.md` and `<brand>/notes/vertical.md`
(if it exists) before starting. Where they differ from this file, follow them. Technical details are in `tools/README.md`.

Turn the fine cut's ranges into `final.mp4` (1080x1920) by choosing a start and end crop keyframe for every segment. The crop is a 608x1080
window (x = left edge, 0–1312, 656 = centre), always full height. See the README's crop syntax.

## Rules
- **Headroom:** use the full 1080 height. Cropping in is a digital zoom: only if framing is truly off. If the footage has no headroom, a crop can't add it: say so.
- **A stream's own chat ticker, logo or overlay stays in.** Don't zoom or crop to lose it. Read what the ticker says during the clip, and tell the producer about anything awkward.
- **Nose room** (also lead room, looking space): the person goes on the side they're facing *away* from, with open space in front of the face. Facing
  right, they sit left of centre; facing left, right of centre. The same goes for the direction someone or something moves.
  - **Test:** draw a vertical line at the tip of the nose. There must be more frame in front of that line than behind it. A nose on the centre line fails.
  - **Where:** a third of the way across is the classic spot. In a tight 9:16 close-up, about 40-45% from the side behind them often fits the face better.
  - A big head won't fit with its nose room: cut off the back of the head or the helmet, never the space in front. Keep the eyes, nose, mouth and cheek whole.
  - Measure at the start, middle and end of the shot, because heads turn and lean. Someone who turns from the camera to the side partway needs a pan or a crop that passes for both.
  - Keep a sliver of another person's face out of that space: show them properly or not at all.
  - Putting them close to the edge they face ("short-siding") makes them look trapped or uneasy. Only on purpose, for that feeling.
  - Examples from films, frame by frame: https://neiloseman.com/lead-room-nose-room-or-looking-space/
- **Facing the camera means centred**, even with something interesting on one side.
- **No person in shot:** there's still a subject. Centre it or put it on a third line, with the horizon near the vertical middle. Follow a passing car or bike.
- **Scenic pans are balanced around the centre**: about a third to two thirds across (x ≈ 437 → 875), or hold at 656. Don't start at the far edge and stop at the centre. On any shot
  with strong perspective, keep the **vanishing point** in the crop's middle third throughout; measure it on frames.
- **Person plus background:** if both don't fit, pan between them.
- **Two people talking: show both.** Hold them in one shot when they fit. Otherwise move with the conversation (`tools/split-crop.py`) and be on
  whoever is reacting, not only whoever is talking.
- **One continuous movement per shot, never a change of speed partway.** One keyframe at the start, one at the end, linear between.
  If one constant pan can't follow it, split the shot at a natural pause.
- **Static subject, static crop.** A pan must follow real movement.
- **Smooth pans:** the tools slide a fraction of a pixel every frame. Never replace that with a moving integer `crop`: it stutters.
- **Narration pieces chained with `@+`** are one shot: give their keyframes as one continuous line, fractions allowed.
- **No speaker's face in B-roll under their narration.** If no crop can leave them out, send the shot back to the fine cut.

## Screen recordings with a camera box (games, tutorials): stack them
One 9:16 crop loses either the person or the screen. Give that shot a **stack** instead: parts of the picture one above the other, in the same `crop` command.
`"stack 960:1405,592,515|460,0,940"` is the camera on top, 960 px tall, and the game under it. Each pane is `height:x,y,width` (README, "Stacked shots").
- **Measure the boxes on this recording's own frames.** Streamers move their camera box between streams, and a sliver of game or desk along a pane's edge looks like a mistake.
- **Person on top, screen below**, about half each. Give the screen more when the joke is on it, the person more when it's their reaction.
- **Keep the pane on the part of the screen the words are about.** Leave out the chat, the keyboard camera and menus, or show them whole: never half a line of text.
- **Text on the screen that matters must be readable** on a phone: check it on a full-size frame. If it isn't, make the pane narrower (more zoom) or give the text a pane of its own.
- **Mix freely:** when the camera fills the screen, or only the face matters, that shot takes a plain crop. Change at a cut, not in the middle of a sentence.
- Panning a pane follows the same rules as any pan. Nose room and headroom apply inside the person's pane.
- **Captions** usually sit in the lower pane: make sure they don't cover the text or the action. Move them for that clip if they do.
- `frame-check.py` can list repeated frames when the game is paused or still. Check the map: no source time listed twice means it's the footage.

## Steps
1. For each segment, look at frames from its start, middle and end with a labelled x grid. For big camera drift, track the
   head every 0.75 s. Pick x0 and x1.
2. `tools/timeline.py crop <project>/work/<slug>/timeline.otio "<x0>x1;…>"` (one entry per V1 clip), then
   `tools/timeline.py render <…>/timeline.otio final --why "..."`. It writes `final.mp4` and `final.map.tsv`. Log both in edit.txt.
3. Contact sheet of the vertical with the thirds grid, several frames per shot
   (`tools/contact-sheet.sh final.mp4 out.jpg 8 null 162 288 <times…>`). Eyes near the top third, nothing important cut off, horizon. Then go shot by shot for nose room alone: draw a line down the centre of the frame (`drawbox`), and check the nose is on the correct side of it. Re-render until right.
4. `tools/frame-check.py`, transcribe the words, and confirm the length matches the 16:9 render.
5. `tight-16x9.mp4` goes to the Trash only after previews are made.
