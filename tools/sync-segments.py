#!/usr/bin/env python3
"""Check lip sync in every on-camera segment of a cut, using its 16:9 ("wide") render.

Usage: tools/sync-segments.py <date> <wide_render.mp4> "<ranges as given to make-select.sh>"
Narration pieces (A-B@V / @+) are skipped: their picture is intentionally from elsewhere.
For each on-camera segment longer than 1.2 s it measures at the middle (and 3/4 point for long ones).
Good: within about one frame (|offset| <= ~45 ms). Readings with audio match < 0.6, or on a segment
under ~2 s, are unreliable (the 2 s audio window spills into the next segment): re-measure where the
window fits, and trust the picture offset plus the fact that picture and sound share one cut point.
"""
import subprocess, sys, os, math, tempfile
sys.path.insert(0, os.path.dirname(__file__)); from _common import *
date, wide, R = sys.argv[1], sys.argv[2], sys.argv[3]; src = source(date)
def probe(args): return subprocess.run(["ffprobe","-v","error"]+args+["-of","csv=p=0",src],capture_output=True,text=True).stdout.split("\n")[0].strip()
f0 = float(probe(["-show_entries","format=start_time"])); tb = probe(["-select_streams","v:0","-show_entries","stream=time_base"])
tn, td = (int(x) for x in tb.split("/"))
def snap(t):
    """the first real source frame at or after t, as make-select.sh cuts (frame timestamps, not a 1/30 grid)"""
    out = subprocess.run(["ffprobe","-v","error","-select_streams","v:0","-read_intervals",f"{max(0, f0+t-2):.6f}%{f0+t+2:.6f}",  # absolute end: "%+4" counted from the keyframe before, short on 2 s GOPs
        "-show_entries","packet=pts","-of","csv=p=0",src],capture_output=True,text=True).stdout
    ts = sorted(int(x.split(",")[0])*tn/td - f0 for x in out.split() if x.split(",")[0].lstrip("-").isdigit())
    return next(x for x in ts if x >= t - 0.001)
strip = os.path.join(tempfile.mkdtemp(prefix="clip-sync-"), "strip.mp4")
subprocess.run(["ffmpeg","-v","error","-y","-i",wide,"-vf","crop=608:1080:656:0","-c:a","copy",strip], check=True)
chk = os.path.join(os.path.dirname(__file__), "sync-check.py"); o = 0
for i, piece in enumerate(R.split(",")):
    narr = "@" in piece; a, b = piece.split("@")[0].split("-"); s = snap(secs(a)); d = secs(b) - s
    if not narr and d > 1.2:
        for T in ([o+d/2] + ([o+d*0.75] if d > 4 else [])):
            r = subprocess.run(["python3",chk,strip,src,f"{s-o:.3f}","656",f"{T:.2f}"],capture_output=True,text=True).stdout.strip().splitlines()
            print(f"seg {i+1:2d} ({d:4.1f}s) at {T:6.2f}s: " + (r[-1].split("=>")[1].strip() if r else "?"))
    o += math.ceil(d*30 - 0.001)/30
print(f"expected length {o:.2f}s")
