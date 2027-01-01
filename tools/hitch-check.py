"""Find audio hitches in a render: tiny holes in the sound, and joins where the background jumps.

Run with tools/.venv-align/bin/python (numpy, opentimelineio).
Usage: tools/.venv-align/bin/python tools/hitch-check.py <date> <NN-slug> [render.mp4]
  Reads work/<slug>/timeline.otio for the joins and the render (tight-16x9.mp4 unless named) for the sound.
    HOLE   5-150 ms where the sound drops far below the background around it, anywhere but the clip's last frames
    JUMP   the background is 12 dB or more louder on one side of a join (wind, traffic, a different place)
    DROP   the background falls 12 dB or more for 50 ms or longer right at a join (too long or too shallow for a HOLE)
    DULL   the same, but only above 1 kHz: what fills the join is just hum, so it still sounds like a gap
  Exits 1 if any needs a look. It can't hear a change of voice or pitch across a join.
"""
import sys, os, subprocess
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from _common import *
import numpy as np
SR, HOP = 16000, 40                       # 2.5 ms steps, 5 ms windows
HOLE, JUMP = 18, 12                       # dB

def level(x, win=80):
    if len(x) < win: return np.full(1, -120.0)
    p = np.concatenate([[0], np.cumsum(x.astype(np.float64) ** 2)])
    return 10 * np.log10((p[win:] - p[:-win])[::HOP] / win + 1e-12)

def holes(lv):
    """[(start s, length s)]: runs far below the quiet level of the half second on each side"""
    n = len(lv); low = np.zeros(n, bool); R = int(.5 * SR / HOP)
    for i in range(n):
        low[i] = lv[i] < np.percentile(lv[max(0, i - R):i + R:4], 15) - HOLE
    out, i = [], 0
    while i < n:
        j = i
        while j < n and low[j]: j += 1
        if j > i:
            d = (j - i) * HOP / SR
            if .005 <= d <= .15: out.append((i * HOP / SR, d))
        i = max(j, i + 1)
    return out

DROP, DROP_S = 12, .05                    # dB below the quieter side's background, and for how long
def drops(x, high, J):
    """[(time, text)]: joins where the background falls away, in the whole sound or only its high part"""
    out, win = [], 480                    # 30 ms windows, as for JUMP
    for what, y in (("DROP", x), ("DULL", high)):
        lv = level(y, win); t = (np.arange(len(lv)) * HOP + win / 2) / SR
        for j, la, lb in J:
            a, b = lv[(t > j - min(la, 1.2)) & (t < j - .12)], lv[(t > j + .12) & (t < j + min(lb, 1.2))]
            if min(len(a), len(b)) < 40 or any(abs(j - o[0]) < .01 for o in out): continue
            ref, n, most = min(np.percentile(a, 10), np.percentile(b, 10)), 0, 0
            for v in lv[(t > j - .3) & (t < j + .3)] < ref - DROP: n = n + 1 if v else 0; most = max(most, n)
            if most * HOP / SR >= DROP_S: out.append((j, f"{what}  background missing{' above 1 kHz' if what == 'DULL' else ''} for {most * HOP * 1000 // SR} ms at a join"))
    return out

def joins(path):
    """record time of each A1 join, and how much sound its shorter side has"""
    import opentimelineio as otio
    tl = otio.adapters.read_from_file(path); A = next(t for t in tl.tracks if t.name == "A1")
    pos, segs = 0.0, []
    for c in A:
        if isinstance(c, otio.schema.Transition): continue
        d = c.source_range.duration.to_seconds()
        if isinstance(c, otio.schema.Clip): segs.append((pos, pos + d))
        pos += d
    return [(b[0], a[1] - a[0], b[1] - b[0]) for a, b in zip(segs, segs[1:]) if b[0] - a[1] < .08]

if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) not in (2, 3): sys.exit(__doc__)
    folder = clip_dir(a[0], a[1]); f = a[2] if len(a) == 3 else os.path.join(folder, "tight-16x9.mp4")
    tl = os.path.join(folder, "timeline.otio")
    for p in (f, tl):
        if not os.path.exists(p): sys.exit(f"no {p}")
    read = lambda *af: np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", f, "-vn", *af, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                                                    capture_output=True, check=True).stdout, np.float32)
    x = read(); J = joins(tl); found = drops(x, read("-af", "highpass=f=1000,highpass=f=1000"), J)
    for t, d in holes(level(x)):
        if t + d > len(x) / SR - .06: continue             # the last frame's padding
        near = min((abs(t + d / 2 - j[0]) for j in J), default=9)
        found.append((t, f"HOLE  {d * 1000:.0f} ms" + (" at a join" if near < .06 else " not at a join")))
    for t, la, lb in J:
        i = int(t * SR); side = lambda y: np.percentile(level(y, 480), 10)      # 30 ms windows: the gaps between words
        if min(la, lb) < .4: continue             # too short to tell its background from its words
        p, q = side(x[int((t - min(la, 1.2)) * SR):i - 480]), side(x[i + 480:int((t + min(lb, 1.2)) * SR)])
        if abs(q - p) >= JUMP: found.append((t, f"JUMP  background {q - p:+.0f} dB"))
    for t, s in sorted(found): print(f"{int(t // 60)}:{t % 60:05.2f}  {s}")
    print(f"{len(J)} joins, {len(found)} to look at"); sys.exit(1 if found else 0)
