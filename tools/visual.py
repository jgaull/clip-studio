#!/usr/bin/env python3
"""Search a recording by what's in the picture (macOS's built-in Vision: scene labels, faces, people). Runs on this Mac, no AI tokens.

  scan   <date>                  look at a keyframe about every 2 s -> visual.tsv (about a minute for 3 h)
  labels <date> [text]           which labels this recording has, and how often (check here before a search)
  find   <date> "<query>" [n]    count the matching moments, list the n best (default 12) and tile them into one sheet
  at     <date> <time>           what the scan saw around one moment

Query: words separated by spaces must all match; "a|b" is either; "-x" is not. Words are labels (tools/visual.py labels) or:
  face / -face        a detected face / none
  person / -person    a person / nobody (-person also drops frames labelled "people")
  closeup / -closeup  someone filling half the frame's height or more / nobody that near (the speaker, on a selfie camera)
  crowd               four or more people
  transit             streetcar, tramway, bus, train or railroad (tracks count too)
Examples:  "bridge water -person"   "transit -closeup"   "bicycle person -face -closeup"   "child"

Hits are candidates: look at the sheet, then at real frames. It misses faces in profile or bent down, and a label can be wrong.
"""
import os, sys, subprocess, tempfile, shutil, re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import ROOT, work_dir, source, secs, hms

EVERY, CUT, JOIN = 2.0, 0.15, 6.0     # seconds between frames; lowest label score that counts; hits this close are one moment
GROUPS = {"transit": ["streetcar", "tramway", "bus", "train", "railroad"]}
BIN = os.path.join(ROOT, "tools", ".build", "visual-scan")

def scanner():
    src = os.path.join(ROOT, "tools", "visual-scan.swift")
    if not os.path.exists(BIN) or os.path.getmtime(BIN) < os.path.getmtime(src):
        os.makedirs(os.path.dirname(BIN), exist_ok=True)
        tmp = f"{BIN}.{os.getpid()}"; subprocess.run(["swiftc", "-O", src, "-o", tmp], check=True); os.replace(tmp, BIN)   # two scans may start at once
    return BIN

def scan(date):
    v, exe = source(date), scanner()
    q = subprocess.run(["ffprobe","-v","error","-show_entries","format=duration,start_time","-of","default=nw=1:nk=1",v],capture_output=True,text=True,check=True).stdout.split()
    start, dur = float(q[0]), float(q[1])
    out = os.path.join(work_dir(date), "visual.tsv"); tmp = tempfile.mkdtemp(prefix="visual-")
    n = 4; part = dur / n
    def grab(i):        # keyframes only; the file name is the frame's real time in ms, so times match the recording
        a = i * part
        return subprocess.run(["ffmpeg","-v","fatal","-threads","2","-discard:v","nokey","-skip_frame","nokey","-ss",f"{a:.3f}","-t",f"{part:.3f}","-copyts","-i",v,"-an",
            "-vf",f"setpts=PTS-{start}/TB,select='isnan(prev_selected_t)+gte(t-prev_selected_t,{EVERY-0.1})',scale=448:-2,settb=1/1000",
            "-fps_mode","passthrough","-enc_time_base","1/1000","-frame_pts","1","-q:v","4",os.path.join(tmp,"%09d.jpg")]).returncode
    try:
        with ThreadPoolExecutor(n) as ex: codes = list(ex.map(grab, range(n)))
        if any(codes): raise SystemExit(f"ffmpeg failed on part(s) {[i+1 for i, c in enumerate(codes) if c]} of {n}")
        r = subprocess.run([exe, tmp], stdout=subprocess.PIPE, text=True, check=True)
    finally: shutil.rmtree(tmp, ignore_errors=True)
    if not r.stdout.strip(): raise SystemExit("no frames labelled")
    with open(out + ".part", "w") as f: f.write(r.stdout)
    os.replace(out + ".part", out)
    T = [x["t"] for x in load(date)]
    gap, at = max(((b - a, a) for a, b in zip([0] + T, T + [dur])), default=(0, 0))
    print(f"{len(T)} frames -> visual.tsv; longest stretch not seen: {gap:.0f} s at {hms(at)}")

def load(date):
    p = os.path.join(work_dir(date), "visual.tsv")
    if not os.path.exists(p): raise SystemExit(f"no visual.tsv: run  tools/visual.py scan {date}")
    box = lambda s: [tuple(map(float, b.split(","))) for b in s.split(";") if b]
    R = []
    for l in open(p):
        t, f, h, lab = l.rstrip("\n").split("\t")
        R.append(dict(t=float(t), faces=box(f), people=box(h), lab={k: float(v) for k, v in (x.rsplit(":", 1) for x in lab.split())}))
    return sorted(R, key=lambda r: r["t"])

def score(r, w):
    """How strongly one frame matches one word, 0 to 1."""
    L = r["lab"]
    if w == "face": return 1.0 if r["faces"] else 0.0
    if w == "person": return 1.0 if r["people"] else 0.0
    if w == "crowd": return 1.0 if len(r["people"]) >= 4 or L.get("crowd", 0) >= CUT else 0.0
    if w == "closeup": return 1.0 if any(b[3] >= 0.5 for b in r["people"]) or any(b[3] >= 0.12 for b in r["faces"]) else 0.0
    return max((L.get(x, 0) for x in GROUPS.get(w, [w])), default=0)

def match(r, need, ban):
    for w in ban:
        if score(r, w) >= CUT: return 0
        if w == "person" and (r["faces"] or r["lab"].get("people", 0) >= 0.5): return 0
    got = [max(score(r, w) for w in alt) for alt in need]
    return sum(got) / len(got) if got and min(got) >= CUT else (1 if not got else 0)

def cmd_find(date, query, n=12):
    R, n = load(date), int(n)
    words = query.lower().split()
    need, ban = [w.split("|") for w in words if w[0] != "-"], [w[1:] for w in words if w[0] == "-"]
    known = {k for r in R for k in r["lab"]} | set(GROUPS) | {"face", "person", "crowd", "closeup"}
    for w in [x for a in need for x in a] + ban:
        if w not in known: print(f"note: {w!r} is never seen in this recording (try: tools/visual.py labels {date} {w[:4]})")
    runs = []
    for r in R:
        s = match(r, need, ban)
        if not s: continue
        if runs and r["t"] - runs[-1]["b"] <= JOIN: x = runs[-1]; x["b"] = r["t"]
        else: x = dict(a=r["t"], b=r["t"], s=0); runs.append(x)
        x["n"] = x.get("n", 0) + 1
        if s > x["s"]: x["s"], x["t"] = s, r["t"]
    print(f"{query!r}: {len(runs)} separate moments, about {sum(x['n'] for x in runs)*EVERY:.0f} s in all")
    best = sorted(sorted(runs, key=lambda x: (-round(x["s"], 1), -x["n"]))[:n], key=lambda x: x["t"])
    if not best: return
    for i, x in enumerate(best, 1): print(f"  {i:2d}. best {hms(x['t'])}   {hms(x['a'])}-{hms(x['b'])}   {x['s']:.2f}")
    v, tmp = source(date), tempfile.mkdtemp(prefix="visual-")
    try:
        def shot(i):
            subprocess.run(["ffmpeg","-v","fatal","-ss",f"{best[i]['t']:.3f}","-i",v,"-frames:v","1","-vf","scale=384:216:force_original_aspect_ratio=decrease,pad=384:216:-1:-1,format=yuvj420p",f"{tmp}/{i:03d}.jpg"], check=True)
        with ThreadPoolExecutor(4) as ex: list(ex.map(shot, range(len(best))))
        d = os.path.join(work_dir(date), "visual"); os.makedirs(d, exist_ok=True)
        out = os.path.join(d, re.sub(r"[^a-z0-9]+", "-", query.lower().replace("-", "no-")).strip("-") + ".jpg")
        subprocess.run(["ffmpeg","-v","error","-y","-i",f"{tmp}/%03d.jpg","-vf",f"tile=4x{-(-len(best)//4)}:padding=4,format=yuvj420p","-frames:v","1",out], check=True)
    finally: shutil.rmtree(tmp, ignore_errors=True)
    print(f"sheet (4 across, in the order above): {out}")

def cmd_labels(date, text=""):
    R = load(date); c = Counter(k for r in R for k, v in r["lab"].items() if v >= CUT and text.lower() in k)
    print(f"{len(R)} frames; share of frames with each label:")
    print("  ".join(f"{k} {100*v/len(R):.1f}%" for k, v in c.most_common(150)) or "none")

def cmd_at(date, t):
    t = secs(t)
    for r in sorted(load(date), key=lambda r: abs(r["t"] - t))[:3]:
        top = sorted(r["lab"].items(), key=lambda x: -x[1])[:14]
        print(f"{hms(r['t'])}  faces {len(r['faces'])}  people {len(r['people'])}  " + " ".join(f"{k}:{v:.2f}" for k, v in top))

if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) < 2 or a[0] not in ("scan", "labels", "find", "at"): raise SystemExit(__doc__)
    {"scan": scan, "labels": cmd_labels, "find": cmd_find, "at": cmd_at}[a[0]](*a[1:])
