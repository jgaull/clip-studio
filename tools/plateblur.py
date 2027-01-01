#!/usr/bin/env python3
"""Blur a licence plate (or a face, a sign) in a finished render: a tracked box blur, as a separate pass.

Usage (the normal way: everything in SOURCE time, i.e. stream time, as in make-select.sh ranges):
  tools/plateblur.py <in.mp4> <out.mp4> "<track>" "<boxes>" src <map.tsv>

  track: "t,x,y;t,x,y;..."  the plate's centre in 16:9 source coordinates (1920x1080) at stream times t
         (h:mm:ss.ss or seconds), hand-placed from zoomed frames of the source (every 0.2-0.4 s works).
         Linear between keyframes, held before the first and after the last.
  boxes: "t0,t1,w,h,r;..."  from stream time t0 to t1 a w x h blur box (16:9 pixels), blur radius r.
         Plates grow as the camera nears, so step the size up over a few windows; leave 20-40 px of
         margin, since hand tracking is off by 10-20 px.
  map:   the <kind>.map.tsv that make-select.sh wrote next to the render this file came from (the blur
         passes chain b1 -> b2 -> ..., so name the original render's map). It says which source frame
         and crop sits on every output frame, so the blur lands wherever that picture is in the cut:
         a re-edit that moves, shortens or reuses a shot needs no new numbers (a shot used twice is
         blurred both times; a shot cut out is simply not blurred), and the crop pan comes from the map.
         On a stacked shot (timeline.py crop) it blurs in every pane that shows the spot, and never spills into the next pane.

Why source time: times on a render's own timeline go stale at the first re-cut, one frame at a time.

Legacy modes (render time; only for re-running commands logged before 2026-12-16):
  tools/plateblur.py <in.mp4> <out.mp4> "<track>" "<boxes>" wide
  tools/plateblur.py <in.mp4> <out.mp4> "<track>" "<boxes>" vert <t0> <t1> <x0> <x1>
  (track and box times in seconds of the render; vert maps through one shot's linear pan x0@t0 -> x1@t1.)

Re-encodes the video once (x264 crf 17) and copies the audio. Any re-render drops the blur: run the logged
command again on the new render with its new map. Check the result frame by frame around the plate (a
5-8 fps sheet) before use.
"""
import sys, os, json, subprocess
sys.path.insert(0, os.path.dirname(__file__)); from _common import secs

def parse(s, n, timecols):
    out = []
    for p in s.split(";"):
        if not p.strip(): continue
        v = p.split(",")
        if len(v) != n: sys.exit(f"expected {n} values per entry in: {s}")
        out.append(tuple(secs(x) if i in timecols else float(x) for i, x in enumerate(v)))
    return out

def pw(K, i, tv="t"):
    """piecewise-linear ffmpeg expression in tv for column i of keyframes K = [(t, a, b), ...]"""
    if len(K) == 1: return f"({K[0][i]})"
    # Half-open segments [a,b): with between() a frame exactly on a keyframe matched two segments,
    # doubling the box position and flashing the plate for one frame (found on 02, 2026-12-13).
    last = len(K) - 2
    terms = [f"gte({tv},{a[0]:.6f})*{'lte' if j == last else 'lt'}({tv},{b[0]:.6f})*({a[i]}+({b[i]-a[i]})*({tv}-{a[0]:.6f})/({b[0]-a[0]:.6f}))"
             for j, (a, b) in enumerate(zip(K, K[1:]))]
    return "(" + "+".join(terms) + f"+gt({tv},{K[-1][0]:.6f})*{K[-1][i]}+lt({tv},{K[0][0]:.6f})*{K[0][i]})"

def interp(K, t, i):
    if t <= K[0][0]: return K[0][i]
    if t >= K[-1][0]: return K[-1][i]
    for a, b in zip(K, K[1:]):
        if a[0] <= t <= b[0]: return a[i] + (b[i] - a[i]) * (t - a[0]) / (b[0] - a[0])

def blur_graph(placements, W, H):
    """placements: (enable_from, enable_to, w, h, r, cx_expr, cy_expr[, top, bottom]) in output pixels / render time.
    top/bottom: the pane the box must stay inside."""
    f = ["[0:v]split=" + str(len(placements) + 1) + "[base]" + "".join(f"[c{j}]" for j in range(len(placements))) + ";"]
    prev = "base"
    for j, (a, b, bw, bh, rr, CX, CY, *pane) in enumerate(placements):
        top, bot = pane or (0, H)
        xc = f"max(0,min({W-bw},({CX}-{bw/2})))"; yc = f"max({top},min({bot-bh},({CY}-{bh/2})))"
        rr = min(max(2, rr), bw // 2 - 1, bh // 2 - 1)
        f.append(f"[c{j}]crop={bw}:{bh}:'{xc}':'{yc}',boxblur=lr={rr}:lp=3:cr={max(1,rr//2)}:cp=3[b{j}];")
        f.append(f"[{prev}][b{j}]overlay=x='{xc}':y='{yc}':enable='between(t,{a:.6f},{b:.6f})'[o{j}];")
        prev = f"o{j}"
    return "".join(f).rstrip(";"), prev

def legacy(K, B, mode, args):
    if mode == "wide":
        s, L, W, H = 1.0, "0", 1920, 1080
    else:
        t0, t1, x0, x1 = map(float, args); s = 1080/608
        L = f"({x0}+({x1-x0})*(t-{t0})/({t1-t0}))"; W, H = 1080, 1920
    CX, CY = pw(K, 1), pw(K, 2)
    return [(a, b, int(w*s)//2*2, int(h*s)//2*2, int(r*s), f"(({CX}-{L})*{s})", f"({CY}*{s})")
            for a, b, w, h, r in B], W, H

def from_source(K, B, mapfile):
    rows, stacks = [], {}
    for line in open(mapfile):
        if line.startswith("# layer\t"): print("NOTE: not blurred inside the added picture", line.rstrip().split("\t", 1)[1], file=sys.stderr); continue
        if line.startswith("# stack\t"): _, seg, js = line.split("\t", 2); stacks[int(seg)] = json.loads(js); continue
        if line.startswith("#") or not line.strip(): continue
        fr, rt, seg, st, cx = line.split("\t")
        rows.append((int(fr), float(rt), int(seg), float(st), float(cx)))
    wide = rows[0][4] == -1
    first = {}
    for rw in rows: first.setdefault(rw[2], rw[0])
    s, W, H = (1.0, 1920, 1080) if wide else (1080/608, 1080, 1920)
    half = 0.5/30
    out = []
    for a, b, w, h, r in B:
        bw, bh, rr = int(w*s)//2*2, int(h*s)//2*2, int(r*s)
        # every run of consecutive output frames (one segment) whose picture falls inside [a, b]
        runs, cur = [], None
        for row in rows:
            ok = a - 0.0005 <= row[3] <= b + 0.0005
            if ok and cur and row[2] == cur[-1][2] and row[0] == cur[-1][0] + 1: cur.append(row)
            elif ok: cur = [row]; runs.append(cur)
            else: cur = None
        for run in [r for r in runs if r[0][2] in stacks]:
            top = 0
            for p in stacks[run[0][2]]:
                ps, (_, x0), (t1, x1) = 1080 / p["w"], *p["x"]
                left = lambda rw: x0 + (x1 - x0) * (rw[0] - first[rw[2]]) / 30 / t1
                pos = lambda rw: (interp(K, rw[3], 1) - left(rw), interp(K, rw[3], 2) - p["y"])
                part = []
                for rw in run + [None]:                   # the stretches where the box touches this pane
                    if rw:
                        cx, cy = pos(rw)
                        if -w/2 < cx < p["w"] + w/2 and -h/2 < cy < p["sh"] + h/2: part.append(rw); continue
                    if part:
                        kx = [(q[1], pos(q)[0] * ps, top + pos(q)[1] * ps) for q in part]
                        kx = [q for i, q in enumerate(kx) if i in (0, len(kx) - 1) or any(
                              abs((kx[i+1][c] - q[c]) - (q[c] - kx[i-1][c])) > 0.01 for c in (1, 2))]     # only where it changes speed
                        out.append((part[0][1] - half/2, part[-1][1] + half/2, min(int(w*ps)//2*2, 1080), min(int(h*ps)//2*2, p["h"]),
                                    int(r*ps), pw(kx, 1), pw(kx, 2), top, top + p["h"]))
                        part = []
                top += p["h"]
        for run in [r for r in runs if r[0][2] not in stacks]:
            # keyframes in render time: the run's ends, each source keyframe inside it, and every frame where
            # the source steps unevenly (a held frame), so position and crop follow the picture exactly
            pts = [run[0], run[-1]] + [rw for rw in run if any(abs(rw[3] - k[0]) < 0.5/30 for k in K)]
            pts += [rw for p, rw in zip(run, run[1:]) if rw[3] == p[3]] + [p for p, rw in zip(run, run[1:]) if rw[3] == p[3]]
            pts = sorted({rw[0]: rw for rw in pts}.values())
            kx = [(rw[1], (interp(K, rw[3], 1) - (0 if wide else rw[4])) * s, interp(K, rw[3], 2) * s) for rw in pts]
            out.append((run[0][1] - half/2, run[-1][1] + half/2, bw, bh, rr, pw(kx, 1), pw(kx, 2)))
    return out, W, H

if __name__ == "__main__":
    if len(sys.argv) < 6: sys.exit(__doc__)
    src, outp, mode = sys.argv[1], sys.argv[2], sys.argv[5]
    if mode == "src":
        if len(sys.argv) != 7: sys.exit("src mode needs the render's map.tsv\n\n" + __doc__)
        K, B = parse(sys.argv[3], 3, {0}), parse(sys.argv[4], 5, {0, 1})
        P, W, H = from_source(K, B, sys.argv[6])
        if not P: sys.exit("none of the boxes' source times are in this render (shot not in the cut?)")
    elif mode in ("wide", "vert"):
        K, B = parse(sys.argv[3], 3, set()), parse(sys.argv[4], 5, set())
        P, W, H = legacy(K, B, mode, sys.argv[6:10])
    else:
        sys.exit("mode must be src (or legacy wide/vert)")
    graph, last = blur_graph(P, W, H)
    subprocess.run(["ffmpeg","-v","error","-y","-i",src,"-filter_complex",graph,
        "-map",f"[{last}]","-map","0:a","-c:v","libx264","-preset","medium","-crf","17","-pix_fmt","yuv420p",
        "-profile:v","high","-r","30","-c:a","copy","-movflags","+faststart",outp], check=True)
    print("wrote", outp, f"({len(P)} blur placement(s))")
