#!/usr/bin/env python3
"""Non-speech sound detection (YAMNet, 521 AudioSet sound types) over a stream's audio.wav.

Run with the project venv:  tools/.venv/bin/python tools/sounds.py <command> <date> ...

  scan  <date>                       score every 0.48 s of audio.wav for all 521 types -> sounds.npz (~2 min)
  top   <date> <type> [n]            the n strongest moments for one type (or group), for tuning by ear
  at    <date> <time> [secs]         the strongest types around one moment ("what is this sound?")
  find  <date> <type> [min]          events of a type above a score (default its tuned cutoff, else 0.3)
  mark  <date>                       writes sounds.txt for the TUNED types and adds "[laugh]"-style
                                     lines to transcript.txt (re-runnable; old marks are replaced)

<type> is a YAMNet display name ("Cough"), a substring of one, or a GROUPS key ("laugh").
Only TUNED types go into transcripts; everything else stays in sounds.npz until it's checked.
"""
import os, sys, re, wave, csv
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import ROOT, stream_dir, work_dir, secs, hms

MODELS = os.path.join(ROOT, "tools", "models")
WIN, HOP, SR = 15600, 7680, 16000          # YAMNet: 0.975 s windows, 0.48 s hop, 16 kHz mono

GROUPS = {
    "laugh": ["Laughter", "Giggle", "Snicker", "Belly laugh", "Chuckle, chortle"],
}
# Types checked by ear on our footage and trusted in transcripts: name -> (cutoff, min_len_s, merge_gap_s).
# Add a type here only after listening to its `top` hits (see tools/README.md "Sound detection").
# laugh, 2026-12-16: the first creator listened to the 12 strongest hits on 2026-12-13 (scores 0.11-0.20); all but one
# were real laughs. YAMNet scores our laughs low (bike mic, laughs mixed into talking), hence the low cutoff.
# It misses laughs inside speech; what it marks is ~90% right.
TUNED = {
    "laugh": (0.10, 0.0, 1.0),
}

def labels():
    with open(os.path.join(MODELS, "yamnet_class_map.csv")) as f:
        return [r["display_name"] for r in csv.DictReader(f)]

def resolve(name, L):
    if name in GROUPS: return name, [L.index(n) for n in GROUPS[name]]
    exact = [i for i, n in enumerate(L) if n.lower() == name.lower()]
    if exact: return L[exact[0]], exact
    sub = [i for i, n in enumerate(L) if name.lower() in n.lower()]
    if len(sub) == 1: return L[sub[0]], sub
    raise SystemExit(f"type {name!r}: " + ("no match" if not sub else "ambiguous: " + "; ".join(L[i] for i in sub)))

def npz_path(date): return os.path.join(work_dir(date), "sounds.npz")

def scan(date):
    from ai_edge_litert.interpreter import Interpreter
    wav = os.path.join(work_dir(date), "audio.wav")
    with wave.open(wav) as w:
        assert w.getframerate() == SR and w.getnchannels() == 1 and w.getsampwidth() == 2, "audio.wav must be 16 kHz mono s16"
        x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
    it = Interpreter(os.path.join(MODELS, "yamnet.tflite"), num_threads=8); it.allocate_tensors()
    inp, out = it.get_input_details()[0]["index"], it.get_output_details()[0]["index"]
    n = max(0, (len(x) - WIN) // HOP + 1)
    S = np.zeros((n, 521), dtype=np.float16)
    for i in range(n):
        it.set_tensor(inp, x[i*HOP:i*HOP+WIN].astype(np.float32) / 32768.0); it.invoke()
        S[i] = it.get_tensor(out)[0]
        if i % 2000 == 0: print(f"\r{hms(i*HOP/SR)} / {hms(len(x)/SR)}", end="", file=sys.stderr, flush=True)
    np.savez_compressed(npz_path(date), scores=S, hop=HOP/SR, win=WIN/SR)
    print(f"\nwrote {npz_path(date)}: {n} windows x 521 types", file=sys.stderr)

def load(date):
    p = npz_path(date)
    if not os.path.exists(p): raise SystemExit(f"no {p}: run `sounds.py scan {date}` first")
    d = np.load(p); return d["scores"].astype(np.float32), float(d["hop"]), float(d["win"])

def track(S, idx): return S[:, idx].max(axis=1)        # a group scores as its strongest member

def events(v, hop, win, cut, min_len=0.0, gap=1.0):
    """Runs of windows >= cut, joined across gaps <= gap s. Returns (start, end, peak) in stream seconds.
    A window covers i*hop .. i*hop+win; the sound is somewhere inside, so times are +-0.5 s."""
    ev, on = [], np.flatnonzero(v >= cut)
    for i in on:
        s, e = i*hop, i*hop + win
        if ev and s - ev[-1][1] <= gap: ev[-1] = [ev[-1][0], e, max(ev[-1][2], v[i])]
        else: ev.append([s, e, v[i]])
    return [tuple(e) for e in ev if e[1] - e[0] >= min_len]

def cmd_top(date, name, n=25):
    L = labels(); S, hop, win = load(date); name, idx = resolve(name, L)
    cut = TUNED.get(name, (0.1,))[0] * 0.5 if name in TUNED else 0.1
    ev = sorted(events(track(S, idx), hop, win, cut), key=lambda e: -e[2])[:int(n)]
    print(f"{name}: strongest {len(ev)} (listen to each; set its cutoff between the real ones and the junk)")
    for s, e, p in ev: print(f"  {hms(s)}  {e-s:4.1f}s  {p:.2f}")

def cmd_at(date, t, span=3):
    L = labels(); S, hop, win = load(date); t, span = secs(t), float(span)
    a, b = max(0, int((t - span) / hop)), int((t + span) / hop) + 1
    m = S[a:b].max(axis=0)
    for i in np.argsort(-m)[:12]: print(f"  {m[i]:.2f}  {L[i]}")

def cmd_find(date, name, cut=None):
    L = labels(); S, hop, win = load(date); name, idx = resolve(name, L)
    c, ml, g = TUNED.get(name, (0.3, 0.0, 1.0))
    if cut is not None: c = float(cut)
    ev = events(track(S, idx), hop, win, c, ml, g)
    print(f"{name} >= {c}: {len(ev)} events")
    for s, e, p in ev: print(f"  {hms(s)}  {e-s:4.1f}s  {p:.2f}")

MARK = re.compile(r"^\d\d:\d\d:\d\d \[(" + "|".join(list(TUNED) + list(GROUPS)) + r")\]$")

def cmd_mark(date):
    if not TUNED: raise SystemExit("no TUNED types yet: nothing to mark")
    L = labels(); S, hop, win = load(date); d = work_dir(date)
    found = []
    for name, (c, ml, g) in TUNED.items():
        _, idx = resolve(name, L)
        found += [(s, e, p, name) for s, e, p in events(track(S, idx), hop, win, c, ml, g)]
    found.sort()
    with open(os.path.join(d, "sounds.txt"), "w") as f:
        f.write("# start     len    peak  type   (sounds.py mark; times +-0.5 s)\n")
        for s, e, p, name in found: f.write(f"{hms(s)}  {e-s:4.1f}s  {p:.2f}  {name}\n")
    tp = os.path.join(d, "transcript.txt")
    lines = [l.rstrip("\n") for l in open(tp) if not MARK.match(l.rstrip("\n"))]
    def stamp(t): t = int(t); return f"{t//3600:02d}:{t%3600//60:02d}:{t%60:02d}"
    # the sound sits somewhere in its window: stamp the middle of the event's first window
    marks = [f"{stamp(s + win/2)} [{name}]" for s, e, p, name in found]
    merged = sorted(lines + marks, key=lambda l: l[:8])   # stable: a mark goes after a line with the same second
    open(tp, "w").write("\n".join(merged) + "\n")
    print(f"{len(found)} marks -> sounds.txt and transcript.txt ({', '.join(TUNED)})")

if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) < 2: raise SystemExit(__doc__)
    {"scan": scan, "top": cmd_top, "at": cmd_at, "find": cmd_find, "mark": cmd_mark}[a[0]](*a[1:])
