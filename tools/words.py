#!/usr/bin/env python3
"""Exact word edges in a short stretch: where each word really starts and ends, and the gaps between them.

Usage: tools/words.py <date> <start> <end> [<start> <end> ...] [--fresh]      (each a few seconds to a minute; stream times like 1:48:49.5)
       tools/words.py prepare <date> <start>-<end> [<start>-<end> ...]        times whole moments once, for everyone; later lookups inside them are instant
Ask for several stretches in one command: they're measured at the same time.
Lookups from prepare say SHARED. They're for finding and choosing lines. Take cut points from a fresh measurement: --fresh, or a stretch under 8 s,
which is always fresh (whisper also hears ums and repeated words in a short piece that it tidies away in a long one).
Output, one word per line, in stream time:
    1:48:51.58  1:48:52.03  cents
                            gap 0.04
    1:48:52.07  1:48:52.15  for
Cut at a word's end or start: an out point at the end of the last word kept, an in point at the start of
the first. make-select.sh then snaps each cut to a zero crossing. A "gap" is the room between two words;
where words run together there is none, and a cut at the edge is still clean.
A gap marked "SOUND here" is not silence: whisper drops beeps, ums and laughs. Listen before cutting it.

How (tested 2026-12-16 on 7 joins, see README "Word timing"):
 1. whisper.cpp transcribes the stretch (the words, not their times: its times smear 0.1-0.3 s).
 2. WhisperX's aligner (tools/align.py, in tools/.venv-align) places those known words in the audio.
    Its starts land within ~10 ms; its ends come 40-90 ms early (it drops quiet tails like a final "s").
 3. Each end is walked forward, and each start back, to where voice (100-1000 Hz) and hiss (3 kHz+, where
    an "s" or "f" shows) reach the noise floor, never into the next or previous word. Ends land within
    +-20 ms where words run together; in a pause they can land up to ~0.1 s late, which is harmless.
Measures the recording's own audio (as make-select.sh cuts it); falls back to audio.wav if raw/ is absent.
"""
import subprocess, struct, math, sys, os, json, re, tempfile, time
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from _common import *; import _cache
TOOLS = os.path.dirname(os.path.abspath(__file__))
VPY = os.path.join(TOOLS, ".venv-align", "bin", "python")

def bands(wav):
    """10 ms loudness (dB) of the voice band and the hiss band."""
    out = []
    for af in ("highpass=f=100,lowpass=f=1000", "highpass=f=3000"):
        r = subprocess.run(["ffmpeg", "-v", "error", "-i", wav, "-af", af, "-f", "s16le", "-"], capture_output=True).stdout
        s = struct.unpack(f"<{len(r) // 2}h", r)
        out.append([20 * math.log10(math.sqrt(sum(v * v for v in s[i:i + 160]) / 160) + 1) for i in range(0, len(s) - 160, 160)])
    return out

def edges(words, lo, hi, hold=3):
    """Snap aligner times to the real sound edges (see 3. above)."""
    fl, fh = sorted(lo)[len(lo) // 10], sorted(hi)[len(hi) // 10]
    quiet = lambda j: 0 <= j < len(lo) and lo[j] < fl + 14 and hi[j] < fh + 8
    n, out = len(words), []
    for k, (w, s, e) in enumerate(words):
        if s is None or e is None: out.append([w, None, None]); continue
        prev = out[-1][2] if out and out[-1][2] is not None else 0
        nxt = next((x[1] for x in words[k + 1:] if x[1] is not None), len(lo) / 100)
        i = int(round(e * 100))
        while i < nxt * 100 and not all(quiet(j) for j in range(i, i + hold)): i += 1
        e2 = min(i / 100, nxt)
        i = int(round(s * 100))
        while i > prev * 100 and not all(quiet(j) for j in range(i - hold, i)): i -= 1
        s2 = max(i / 100, prev)
        out.append([w, s2, max(e2, s2)])
    return out

def sound_of(date):
    try: return source(date), "recording"
    except SystemExit: return os.path.join(work_dir(date), "audio.wav"), "audio.wav (no recording in raw/)"
def extract(src, S, E, wav):
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-ss", f"{S:.3f}", "-i", src, "-t", f"{E - S:.3f}", "-vn",
                    "-af", "aresample=async=1:first_pts=0", "-ac", "1", "-ar", "16000", wav], check=True)
def hear(wav):
    return " ".join(subprocess.run([whisper(), "-m", MODEL, "-f", wav, "-l", "en", "-np", "-nt"], capture_output=True, text=True).stdout.split())
def aligner(*args):
    if not os.path.exists(VPY): sys.exit("tools/.venv-align is missing; set it up as in tools/README.md (\"Word timing\").")
    env = dict(os.environ)
    try: env.setdefault("SSL_CERT_FILE", subprocess.run([VPY, "-m", "certifi"], capture_output=True, text=True).stdout.strip())
    except Exception: pass
    r = subprocess.run([VPY, os.path.join(TOOLS, "align.py"), *args], capture_output=True, text=True, env=env)
    if r.returncode: sys.exit("align.py failed:\n" + r.stderr[-2000:])
    return json.loads(r.stdout)

# ---- whole moments, timed once (prepare) and looked up by everyone
PIECE, FRESH, EDGE = 25, 8, 1.0      # seconds: length of a piece, the shortest lookup answered from them, and the extra heard on each side
def shelf(src): return os.path.join("wordmap", _cache.key("map 1", _cache.file_id(src), _cache.file_id(MODEL), _cache.code("words.py", "align.py")))
def pieces(src):
    """The stretches already timed: [(from, to, file)], in order, never overlapping."""
    d = os.path.join(_cache.HOME, shelf(src)); out = []
    if _cache.OFF or not os.path.isdir(d): return out
    for a, b, f in sorted((*map(float, f[:-5].split("_")), f) for f in os.listdir(d) if re.fullmatch(r"[\d.]+_[\d.]+\.json", f)):
        if out: a = max(a, out[-1][1])
        if b > a: out.append((a, b, f[:-5]))
    return out
def missing(have, a, b):
    for p, q, _ in have:
        if q <= a: continue
        if p >= b: break
        if p > a + .005: yield a, p
        a = max(a, q)
    if b > a + .005: yield a, b

def prepare(date, spans):
    """Time these stretches [(start, end), ...] once. Split where it's quietest, so no word falls between two pieces. -> seconds newly timed"""
    src, _ = sound_of(date); have = pieces(src); merged, todo = [], []
    for a, b in sorted((math.floor(max(0, a) * 100) / 100, math.ceil(b * 100) / 100) for a, b in spans):
        if merged and a <= merged[-1][1]: merged[-1][1] = max(b, merged[-1][1])
        else: merged.append([a, b])
    with tempfile.TemporaryDirectory(prefix="clip-words-") as tmp:
        def split(k, a, b):
            w = os.path.join(tmp, f"s{k}.wav"); extract(src, a, b, w); lo, hi = bands(w); cuts = [a]; b = min(b, a + len(lo) / 100)
            while b - cuts[-1] > PIECE * 1.4:
                i0 = int((cuts[-1] - a + PIECE - 7) * 100); span = range(i0, min(i0 + 1400, len(lo) - 20))
                quiet = lambda i: sum(lo[i - 12:i + 12]) + sum(hi[i - 12:i + 12])
                cuts.append(round(a + min(span, key=quiet) / 100, 2))
            return list(zip(cuts, [*cuts[1:], round(b, 2)]))
        with ThreadPoolExecutor(4) as pool:
            for r in pool.map(lambda j: split(*j), [(k, a, b) for k, (a, b) in enumerate((m for p in merged for m in missing(have, *p)))]): todo += r
            def listen(j):
                k, (a, b) = j; S = max(0, a - EDGE); w = os.path.join(tmp, f"p{k}.wav"); extract(src, S, b + EDGE, w); return S, w, hear(w), bands(w)
            heard = list(pool.map(listen, enumerate(todo)))
        if not todo: return 0
        jobs = os.path.join(tmp, "jobs.json"); json.dump([[w, t] for _, w, t, _ in heard], open(jobs, "w"))
        for (a, b), (S, _, text, (lo, hi)), r in zip(todo, heard, aligner("--spans", jobs)):
            if not text and max(lo, default=0) > sorted(lo)[len(lo) // 10] + 25: print(f"NOTE no words heard in {hms(a)}-{hms(b)}, though it isn't silent")
            _cache.put(shelf(src), f"{a:.2f}_{b:.2f}", {"S": S, **r, "lo": [round(v, 1) for v in lo], "hi": [round(v, 1) for v in hi]})
    return sum(b - a for a, b in todo)

def looked_up(src, note, S, E):
    """A stretch's words from the pieces prepare made, or None if they don't cover it. The edges are worked out here, as for a fresh one."""
    have = pieces(src)
    if any(True for _ in missing(have, S, E)): return None
    base = math.floor(S * 100) / 100; W, said, lo, hi = [], [], [], []
    for a, b, f in have:
        a, b = max(a, base), min(b, E)
        if b <= a: continue
        p = _cache.get(shelf(src), f)
        if p is None: return None
        k = lambda t: int(round((t - p["S"]) * 100)); lo += p["lo"][k(a):k(b)]; hi += p["hi"][k(a):k(b)]; inside, mid = [], None
        for _, s, e in p["words"]:                      # a word belongs where its middle is; one that wasn't placed goes with the word before it
            if s is not None and e is not None: mid = p["S"] + (s + e) / 2
            inside.append(mid is not None and a <= mid < b)
        W += [[w, *(None if t is None else t + p["S"] - base for t in (s, e))] for (w, s, e), yes in zip(p["words"], inside) if yes]
        i = 0
        for w, n in p["said"]: said += [w] * (any(inside[i:i + n])); i += n
        if not p["said"]: said += [w[0] for w, yes in zip(p["words"], inside) if yes]
    if len(lo) < 20: return None
    words = [[w, *(None if t is None else max(0, t + base - S) for t in (s, e))] for w, s, e in edges(W, lo, hi)]
    return {"words": words, "text": " ".join(said), "note": note + " (SHARED timings: for choosing lines. For cut points add --fresh)", "lo": lo, "floor": sorted(lo)[len(lo) // 10]}

def measure(date, S, E, shared=False):
    """The words of a stretch with their real edges, for this tool and others (beats.py):
    {words: [[word, start, end], ...] in seconds from S (None where not placed), text, note, lo, floor}.
    shared: may answer from what prepare made, which is not exact enough to cut on."""
    src, note = sound_of(date)
    saved = _cache.key("words 1", _cache.file_id(src), f"{S:.3f}", f"{E:.3f}", _cache.file_id(MODEL), _cache.code("words.py", "align.py"))
    if (old := _cache.get("words", saved)): return old
    if shared and E - S >= FRESH and (old := looked_up(src, note, S, E)): return old
    with tempfile.TemporaryDirectory(prefix="clip-words-") as tmp:
        C = os.path.join(tmp, "c.wav"); extract(src, S, E, C); text = hear(C)
        lo, hi = bands(C); words = edges(aligner(C, text), lo, hi)
    out = {"words": words, "text": text, "note": note, "lo": lo, "floor": sorted(lo)[len(lo) // 10]}
    if text: _cache.put("words", saved, out)      # no words can mean whisper failed: try again next time
    return out

def gap_sound(lo, floor, a, b):
    """Seconds of sound in a gap between words that isn't silent: a "beep beep", "um", "ooh" or laugh the transcriber left out.
    0 if the gap is quiet or too short to matter."""
    g = lo[int(a * 100):int(b * 100)]; loud = sum(v > floor + 14 for v in g) / 100
    return loud if b - a >= 0.3 and loud >= 0.2 else 0

def show(date, S, E, m):
    words, text, note, lo, floor = m["words"], m["text"], m["note"], m["lo"], m["floor"]
    def sound(a, b):
        loud = gap_sound(lo, floor, a, b)
        return f"   << {loud:.1f} s of SOUND here, not words: listen (beep? um? laugh?)" if loud else ""
    said = []
    try:
        for l in open(os.path.join(work_dir(date), "transcript.txt")):
            h = l[:8].split(":")
            if len(h) == 3 and all(x.isdigit() for x in h) and S - 6 <= int(h[0]) * 3600 + int(h[1]) * 60 + int(h[2]) <= E: said.append(l.rstrip())
    except OSError: pass
    if said: print("# stream transcript (whole-stream pass; can hold sounds this pass drops):\n#   " + "\n#   ".join(said))
    print(f"# {hms(S)}-{hms(E)} from the {note}: {text}")
    last = None
    for w, s, e in words:
        if s is None: print(f"{'?':>11}  {'?':>11}  {w}   (not placed: say it differently? check by ear)"); continue
        if last is not None and s - last >= 0.02: print(f"{'':24}gap {s - last:.2f}{sound(last, s)}")
        print(f"{hms(S + s):>11}  {hms(S + e):>11}  {w}"); last = e

if __name__ == "__main__":
    a = sys.argv[1:]; fresh = "--fresh" in a; a = [x for x in a if x != "--fresh"]
    if a[:1] == ["prepare"] and len(a) > 2 and all("-" in x for x in a[2:]):
        t0 = time.time(); n = prepare(a[1], [tuple(secs(t) for t in x.split("-")) for x in a[2:]]); print(f"{n:.0f} s of sound timed in {time.time() - t0:.0f} s" if n else "all of it was timed already"); sys.exit()
    if len(a) < 3 or len(a) % 2 == 0: sys.exit(__doc__)
    todo = [(secs(x), secs(y)) for x, y in zip(a[1::2], a[2::2])]
    with ThreadPoolExecutor(3) as pool:       # each loads two models: three at once is enough for a laptop
        for (S, E), m in zip(todo, pool.map(lambda w: measure(a[0], *w, not fresh), todo)):
            if len(todo) > 1: print(f"\n##### {hms(S)}-{hms(E)}")
            show(a[0], S, E, m)
