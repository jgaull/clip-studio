#!/usr/bin/env python3
"""Find the separate runs inside a stream recorder's .ts, and join the ones that belong to one recording.

Some recorders append every encoder start to the same file, and each run's clock starts over. So one file can hold a crash and
restart from a minute ago, or last week's event. A run is one unbroken stretch between two starts.

  tools/runs.py scan <rec.ts> [--full] [--out runs.json]   list the runs. Without --full it samples the file (seconds, good over a network) and
                                                can miss a run under about a minute; --full reads every packet.
  tools/runs.py sheet <runs.json> <out.jpg>     four pictures from each run, one row per run, to tell which event it is
  tools/runs.py pick <runs.json> [choice]       print the chosen runs, or exit 3 if someone has to choose. choice: all, 2, 2-3, 1,3
                                                Without a choice: one run is taken; several are joined only if the file's own created and
                                                modified times leave no room for a long break (under 30 min in total).
  tools/runs.py list <runs.json> <choice> <list.txt>   write an ffmpeg concat list of those runs (no copy is made). Use it with
                                                -f concat -safe 0 -protocol_whitelist file,subfile -i list.txt
Joined runs follow each other directly: the time the encoder was down isn't in the file. `list` prints where each join lands."""
import json, os, subprocess, sys, tempfile
P, CHUNK, SAMPLES = 188, 1 << 20, 400
hms = lambda t: f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{int(t % 60):02d}"
def psi(b):
    """is this TS packet a table (PAT, PMT, SDT)? A run opens with them, just before its first picture or sound"""
    if len(b) < P or b[0] != 0x47 or not b[1] & 0x40: return False
    o = 4 + (1 + b[4] if b[3] & 0x20 else 0)
    return o + 1 < P and b[o] == 0 and b[o + 1] in (0, 2, 0x42)
def run_start(h, pos):
    """step back from the first picture/sound packet of a run over the tables in front of it"""
    while pos >= P:
        h.seek(pos - P)
        if not psi(h.read(P)): break
        pos -= P
    return pos
def stamps(b, base):
    """[(byte position, pid, seconds)] for every timestamped picture/sound packet in a piece of the file"""
    out, i = [], 0
    while i + 3 * P <= len(b):
        if not (b[i] == 0x47 and b[i + P] == 0x47 and b[i + 2 * P] == 0x47): i += 1; continue
        if b[i + 1] & 0x40 and b[i + 3] & 0x10:
            o = i + 4 + (1 + b[i + 4] if b[i + 3] & 0x20 else 0)
            if o + 14 <= i + P and b[o:o + 3] == b"\0\0\1" and b[o + 3] >= 0xC0 and b[o + 7] & 0x80:
                q = b[o + 14 if b[o + 7] & 0x40 else o + 9:][:5]   # the decode time where there is one
                if len(q) == 5: out.append((base + i, (b[i + 1] & 31) << 8 | b[i + 2],
                                            ((q[0] >> 1 & 7) << 30 | q[1] << 22 | (q[2] >> 1) << 15 | q[3] << 7 | q[4] >> 1) / 90000))
        i += P
    return out
def quick(src, size):
    with open(src, "rb") as h:
        def at(p, n=CHUNK):
            while True:                            # one big picture can fill a whole chunk without a timestamp: read more
                h.seek(p); t = stamps(h.read(n), p)
                if t or p + n >= size: return t
                n *= 2
        step = max(CHUNK, size // SAMPLES); S = []
        for p in range(0, size, step):
            t = at(p)
            if t: S.append((p, t[0][2]))
        t = at(max(0, size - CHUNK)); S.append((size, max(x[2] for x in t)))
        starts = [0]
        for (a, ta), (b, tb) in zip(S, S[1:]):
            if tb > ta - 0.5: continue
            lo, hi = a, b                          # the clock is >= ta at lo, and has started over by hi
            while hi - lo > CHUNK:
                mid = (lo + hi) // 2; t = at(mid)
                if t and t[0][2] < ta - 0.05: hi = mid
                else: lo = mid
            last, cut = {}, None
            for pos, pid, s in at(max(starts[-1], lo - 2 * CHUNK), 6 * CHUNK):   # from a little earlier, to have both streams' old clocks
                if pid in last and s < last[pid] - 0.5 and s < ta: cut = pos; break
                last[pid] = max(s, last.get(pid, 0))
            if cut is None: sys.exit(f"the clock starts over near byte {lo}, but the exact place wasn't found: use --full")
            starts.append(run_start(h, cut))
        out = []
        for a, b in zip(starts, starts[1:] + [size]):
            A, Z = at(a, 4 * CHUNK), at(max(a, b - 4 * CHUNK), min(4 * CHUNK, b - a))
            out.append((a, b, min(x[2] for x in A), max(x[2] for x in Z)))
    return out
def full(src, size):
    p = subprocess.Popen(["ffprobe", "-v", "error", "-show_entries", "packet=codec_type,dts_time,pos", "-of", "csv=p=0", src], stdout=subprocess.PIPE, text=True)
    last, cuts, span, pend = {}, [0], [[None, None]], {}
    for line in p.stdout:
        c = line.strip().split(",")
        if len(c) < 3 or c[0] not in ("video", "audio") or c[1] == "N/A": continue
        k, t = c[0], float(c[1]); pos = int(c[2]) if c[2].isdigit() else None
        # a run's first second can hold a few repeated or slightly backward stamps; a real restart goes back to (about) where the first run began
        if k in last and t < last[k] - 0.1 and (t < last[k] - 1 or abs(t - span[0][0]) < 0.5) and pos is not None:
            if k in pend: pend.pop(k)              # the other stream announced this restart already
            else: cuts.append(pos); span.append([None, None]); pend = {x: 1 for x in last if x != k}
            last[k] = t
        last[k] = max(t, last.get(k, t)) if k not in pend else last[k]
        s = span[-1]
        if k in pend and t > (s[1] or t) + 1: continue
        s[0] = t if s[0] is None else min(s[0], t); s[1] = t if s[1] is None else max(s[1], t)
    if p.wait() or span[0][0] is None: sys.exit(f"can't read {src}")
    with open(src, "rb") as h: cuts = [0] + [run_start(h, c) for c in cuts[1:]]
    return [(a, b, *s) for a, b, s in zip(cuts, cuts[1:] + [size], span)]
def scan(src, *o):
    size = os.path.getsize(src); st = os.stat(src); out = o[o.index("--out") + 1] if "--out" in o else None
    try: d = json.load(open(out))                  # the same file was scanned before: asking again shouldn't read a whole card twice
    except (TypeError, OSError, ValueError): d = {}
    if (d.get("source"), d.get("size"), d.get("modified")) == (os.path.abspath(src), size, st.st_mtime) and (d.get("full") or "--full" not in o):
        print("scanned before:", end=" "); show(d); return
    R = (full if "--full" in o else quick)(src, size)
    runs = [dict(n=i + 1, start=a, end=b, seconds=round(z - s, 2)) for i, (a, b, s, z) in enumerate(R)]
    d = dict(full="--full" in o, source=os.path.abspath(src), size=size, born=st.st_birthtime, modified=st.st_mtime, runs=runs)
    if out: json.dump(d, open(out, "w"), indent=1)
    show(d)
def show(d):
    runs = d["runs"]; print(f"{len(runs)} run{'s' * (len(runs) > 1)} in {os.path.basename(d['source'])}")
    for r in runs: print(f"  run {r['n']}: {hms(r['seconds'])}, {(r['end'] - r['start']) / 1e9:.2f} GB, from byte {r['start']}")
def piece(d, r, start=None): return f"subfile,,start,{r['start'] if start is None else start},end,{r['end']},,:{d['source']}"
def sheet(f, out):
    d = json.load(open(f)); T = tempfile.mkdtemp(); n = 0; J = []
    for r in d["runs"]:
        for q in (0.02, 0.33, 0.66, 0.95):
            a = r["start"] + int((r["end"] - r["start"]) * q) // P * P
            J.append(subprocess.Popen(["ffmpeg", "-v", "quiet", "-y", "-f", "mpegts", "-i", piece(d, r, a), "-frames:v", "1", "-vf", "scale=384:216", f"{T}/{n:04d}.png"])); n += 1
            if len(J) >= 4: [j.wait() for j in J]; J = []
    [j.wait() for j in J]
    for i in range(n):                             # a run too short for a picture gets a grey tile, so rows still match runs
        if not os.path.exists(f"{T}/{i:04d}.png"): subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=gray:s=384x216", "-frames:v", "1", f"{T}/{i:04d}.png"], check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", f"{T}/%04d.png", "-vf", f"tile=4x{len(d['runs'])}:padding=4", "-frames:v", "1", out], check=True)
    print(f"one row per run: {out}")
def choose(d, c):
    N = len(d["runs"])
    if c == "all": return list(range(1, N + 1))
    try: got = [x for p in c.split(",") for x in (range(int(p.split("-")[0]), int(p.split("-")[-1]) + 1))]
    except ValueError: got = []
    if not got or got != sorted(set(got)) or got[0] < 1 or got[-1] > N: sys.exit(f"choose from runs 1-{N}, in order: all, 2, 2-3 or 1,3")
    return got
def pick(f, c=""):
    d = json.load(open(f)); N = len(d["runs"]); total = sum(r["seconds"] for r in d["runs"]); down = d["modified"] - d["born"] - total
    if c: print(",".join(map(str, choose(d, c)))); return
    if N == 1: print("1"); return
    if -60 < down < 1800:
        print(f"the file was created and last written {hms(d['modified'] - d['born'])} apart and holds {hms(total)}: one recording, encoder down about {hms(max(0, down))} in all", file=sys.stderr)
        print(",".join(str(r["n"]) for r in d["runs"])); return
    print(f"{N} runs, and the file's dates don't show that they're one recording", file=sys.stderr); sys.exit(3)
def concat(f, c, out):
    d = json.load(open(f)); t = 0.0
    with open(out, "w") as h:
        h.write("ffconcat version 1.0\n")
        for n in choose(d, c):
            r = d["runs"][n - 1]; h.write("file '" + piece(d, r).replace("'", "'\\''") + "'\n")
            if t: print(f"join at about {hms(t)} (run {n} starts)")
            t += r["seconds"]
    print(f"total {t:.2f} s")
if __name__ == "__main__":
    a = sys.argv[1:]; F = {"scan": scan, "sheet": sheet, "pick": pick, "list": concat}
    if len(a) < 2 or a[0] not in F: sys.exit(__doc__)
    F[a[0]](*a[1:])
