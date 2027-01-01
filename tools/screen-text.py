#!/usr/bin/env python3
"""Read what's written on the screen (chat, a typed reply, a pop-up) around chosen moments. Local, no AI tokens.

Usage: tools/screen-text.py <date> "<A-B,A-B,...>" [--area x,y,w,h] [--every 1] [--pad 10] [--all]
  The ranges are stream time, like make-select.sh's. --pad also reads that many seconds on each side.
  --area reads one part of the 1920x1080 picture (a chat box): quicker, with less clutter. --every is the seconds between looks.
Prints each line of text once: when it was first and last seen, where it is (x,y of its left end and its middle), and the words.
Bits without a real word in them (clocks, scores) are left out unless you add --all.

Only around moments you're already using, not the whole recording: it takes about a second per 5-10 looks. It stops over 15 minutes of footage.
It misreads small or stylised text. Look at the frame before quoting it, or putting it on screen.
"""
import sys, os, re, subprocess, tempfile, difflib
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from _common import *; import _cache
SRC = os.path.join(ROOT, "tools", "screen-text.swift"); BIN = os.path.join(ROOT, "tools", ".build", "screen-text"); MOST = 15 * 60

def opt(a, name, default):
    if name not in a: return default
    i = a.index(name); v = a[i + 1]; del a[i:i + 2]; return v
def reader():
    if not os.path.exists(BIN) or os.path.getmtime(BIN) < os.path.getmtime(SRC):
        os.makedirs(os.path.dirname(BIN), exist_ok=True)
        tmp = f"{BIN}.{os.getpid()}"; subprocess.run(["swiftc", "-O", "-suppress-warnings", SRC, "-o", tmp], check=True); os.replace(tmp, BIN)
    return BIN
def read(src, a, b, area, every):
    """[(time, x, y, text)] for one range"""
    k = _cache.key("screen 1", _cache.file_id(src), a, b, area, every, _cache.code("screen-text.swift"))
    if (old := _cache.get("screen", k)) is not None: return old
    x, y, w, h = area
    with tempfile.TemporaryDirectory() as d:
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-ss", f"{a:.3f}", "-t", f"{b - a:.3f}", "-i", src, "-an", "-vf",
                        f"fps=1/{every}:round=up:start_time=0,scale=1920:1080,crop={w}:{h}:{x}:{y}", "-q:v", "2", os.path.join(d, "%06d.jpg")], check=True)
        r = subprocess.run([reader(), d], capture_output=True, text=True)
        if r.returncode: sys.exit("the text reader failed on some frames: " + r.stderr[-500:])
        out = []
        for l in r.stdout.splitlines():
            f, box, text = l.split("\t", 2); p = [float(v) for v in box.split(",")]
            out.append((a + (int(f[:6]) - 1) * every, round(x + p[0] * w), round(y + (p[1] + p[3] / 2) * h), text))
    _cache.put("screen", k, out); return out

def same(a, b):
    a, b = (re.sub(r"\W", "", v.lower()) for v in (a, b)); return a == b or (min(len(a), len(b)) > 5 and difflib.SequenceMatcher(None, a, b).ratio() > .85)
def main():
    a = sys.argv[1:]; everything = "--all" in a; a = [v for v in a if v != "--all"]; area = [int(v) for v in opt(a, "--area", "0,0,1920,1080").split(",")]; every = float(opt(a, "--every", 1)); pad = float(opt(a, "--pad", 10))
    if len(a) != 2 or len(area) != 4 or every <= 0: sys.exit(__doc__)
    R = []
    for r in a[1].split(","):
        s, e = (secs(v) for v in r.split("-")); s, e = max(0, s - pad), e + pad
        if e <= s: sys.exit(f"{r}: the end is before the start")
        R.append([s, e])
    R.sort(); M = [R[0]]
    for s, e in R[1:]:
        if s <= M[-1][1]: M[-1][1] = max(e, M[-1][1])
        else: M.append([s, e])
    if sum(e - s for s, e in M) > MOST: sys.exit(f"that's {sum(e - s for s, e in M) / 60:.0f} minutes. Read only around the moments you're using (15 minutes at most at once).")
    src = source(a[0]); reader()
    with ThreadPoolExecutor(2) as pool: got = list(pool.map(lambda r: read(src, *r, area, every), M))
    for (s, e), rows in zip(M, got):
        print(f"# {hms(s)}-{hms(e)}"); seen = []
        for t, x, y, text in rows:
            if not everything and not re.search(r"[^\W\d_]{3}", text): continue
            o = next((o for o in reversed(seen) if t - o[1] <= 3 * every and same(o[4], text) and abs(o[2] - x) < 60), None)
            if o: o[1] = t
            else: seen.append([t, t, x, y, text])
        for t, u, x, y, text in seen: print(f"{hms(t)}-{hms(u)}  {x:>4},{y:<4}  {text}")
        if not seen: print("no text found")
if __name__ == "__main__": main()
