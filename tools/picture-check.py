"""List every shot whose picture and sound come from different moments, so nobody's lips move to words they aren't saying.

Run with tools/.venv-align/bin/python (opentimelineio).
Usage: tools/.venv-align/bin/python tools/picture-check.py <date> <NN-slug> [--sheet <file.png>]
  Compares V1 (picture) with A1 (dialogue) in work/<slug>/timeline.otio. Over 0.1 s apart counts as different.
  --sheet draws five frames across each shot listed, cropped as in the vertical if the crop is set.

It can't tell a face from scenery: look at the sheet. A listed shot is fine if nobody in it seems to be talking.
Pictures laid over the render later (photos, artwork) aren't in the timeline, so it doesn't see them.
"""
import sys, os, subprocess, tempfile
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from _common import *

APART, SHORTEST = 0.1, 0.1               # seconds: how far apart counts, and the least overlap worth listing

def pieces(track):
    """(start in the clip, end, start in the recording, crop keys) for each clip on a track"""
    import opentimelineio as otio
    out, at = [], 0.0
    for c in track:
        if isinstance(c, otio.schema.Transition): continue
        d = c.source_range.duration.to_seconds()
        if isinstance(c, otio.schema.Clip):
            crop = next((m["crop"] for m in [c.metadata, *c.metadata.values()] if hasattr(m, "get") and m.get("crop")), None)
            out.append((at, at + d, c.source_range.start_time.to_seconds(), crop["x"] if crop and "x" in crop else None))      # a stacked shot is drawn wide
        at += d
    return out

def apart(V, A):
    out = []
    for k, (a, b, s, crop) in enumerate(V):
        for a2, b2, s2, _ in A:
            lo, hi = max(a, a2), min(b, b2); off = (s - a) - (s2 - a2)
            if hi - lo < SHORTEST or abs(off) <= APART: continue
            if out and out[-1]["shot"] == k + 1: out[-1]["end"] = hi; continue      # same shot, next piece of speech
            out.append(dict(shot=k + 1, start=lo, end=hi, pic=s + lo - a, snd=s2 + lo - a2, rel=lo - a, crop=crop))
    return out

def sheet(src, rows, path):
    def x_at(keys, t):
        for (t0, x0), (t1, x1) in zip(keys, keys[1:]):
            if t <= t1: return x0 + (x1 - x0) * max(0, t - t0) / max(t1 - t0, 1e-6)
        return keys[-1][1]
    with tempfile.TemporaryDirectory() as d:
        def frame(job):
            i, r, t = job
            vf = f"crop=608:1080:{x_at(r['crop'], r['rel'] + t):.0f}:0,scale=270:480" if r["crop"] else "scale=480:270"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{r['pic'] + t:.3f}", "-i", src, "-frames:v", "1", "-vf",
                            f"{vf},drawtext=fontfile=/System/Library/Fonts/Menlo.ttc:text='shot {r['shot']}  {r['start'] + t:.2f}s':fontsize=20:fontcolor=white:box=1:boxcolor=black",
                            os.path.join(d, f"{i:03d}.png")], check=True)
        jobs = [(i * 5 + j, r, (r["end"] - r["start"]) * (j + .5) / 5) for i, r in enumerate(rows) for j in range(5)]
        with ThreadPoolExecutor(4) as pool: list(pool.map(frame, jobs))
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", os.path.join(d, "%03d.png"), "-vf", f"tile=5x{len(rows)}", "-frames:v", "1", path], check=True)

if __name__ == "__main__":
    a = sys.argv[1:]; out = None
    if "--sheet" in a: i = a.index("--sheet"); out = a[i + 1]; del a[i:i + 2]
    if len(a) != 2: sys.exit(__doc__)
    import opentimelineio as otio
    path = os.path.join(clip_dir(*a), "timeline.otio")
    if not os.path.exists(path): sys.exit(f"no {path}")
    tl = otio.adapters.read_from_file(path)          # keep it: the tracks go empty once the timeline is let go
    T = {t.name: pieces(t) for t in tl.tracks}
    rows = apart(T["V1"], T["A1"])
    for r in rows:
        print(f"shot {r['shot']:<2} {r['start']:6.2f}-{r['end']:.2f} s  picture {hms(r['pic'])}  sound {hms(r['snd'])}")
    print(f"{len(T['V1'])} shots, {len(rows)} to look at" + (": does anyone in them seem to be talking?" if rows else ""))
    if rows and out: sheet(source(a[0]), rows, out); print(out)
    sys.exit(1 if rows else 0)
