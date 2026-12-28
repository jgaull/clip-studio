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
- **Nose room:** leave space on the side the person faces or moves toward.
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

## Steps
1. For each segment, look at frames from its start, middle and end with a labelled x grid. For big camera drift, track the
   head every 0.75 s. Pick x0 and x1.
2. `tools/timeline.py crop <project>/work/<slug>/timeline.otio "<x0>x1;…>"` (one entry per V1 clip), then
   `tools/timeline.py render <…>/timeline.otio final --why "..."`. It writes `final.mp4` and `final.map.tsv`. Log both in edit.txt.
3. Contact sheet of the vertical with the thirds grid, several frames per shot
   (`tools/contact-sheet.sh final.mp4 out.jpg 8 null 162 288 <times…>`). Eyes near the top third, nose room, nothing important cut off, horizon. Re-render until right.
4. `tools/frame-check.py`, transcribe the words, and confirm the length matches the 16:9 render.
5. `tight-16x9.mp4` goes to the Trash only after previews are made.
