#!/usr/bin/env python3
"""Exact word edges in a short stretch: where each word really starts and ends, and the gaps between them.

Usage: tools/words.py <date> <start> <end>        (a few seconds to a minute; stream times like 1:48:49.5)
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
import subprocess, struct, math, sys, os, json, tempfile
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

def measure(date, S, E):
    """The words of a stretch with their real edges, for this tool and others (beats.py):
    {words: [[word, start, end], ...] in seconds from S (None where not placed), text, note, lo, floor}."""
    if not os.path.exists(VPY):
        sys.exit("tools/.venv-align is missing; set it up as in tools/README.md (\"Word timing\").")
    tmp = tempfile.mkdtemp(prefix="clip-words-"); C = os.path.join(tmp, "c.wav")
    try: src, note = source(date), "recording"
    except SystemExit: src, note = os.path.join(work_dir(date), "audio.wav"), "audio.wav (no recording in raw/)"
    saved = _cache.key("words 1", _cache.file_id(src), f"{S:.3f}", f"{E:.3f}", _cache.file_id(MODEL), _cache.code("words.py", "align.py"))
    if (old := _cache.get("words", saved)): return old
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{S:.3f}", "-i", src, "-t", f"{E - S:.3f}", "-vn",
                    "-af", "aresample=async=1:first_pts=0", "-ac", "1", "-ar", "16000", C], check=True)
    t = subprocess.run([whisper(), "-m", MODEL, "-f", C, "-l", "en", "-np", "-nt"], capture_output=True, text=True).stdout
    text = " ".join(t.split())
    env = dict(os.environ)
    try: env.setdefault("SSL_CERT_FILE", subprocess.run([VPY, "-m", "certifi"], capture_output=True, text=True).stdout.strip())
    except Exception: pass
    r = subprocess.run([VPY, os.path.join(TOOLS, "align.py"), C, text], capture_output=True, text=True, env=env)
    if r.returncode: sys.exit("align.py failed:\n" + r.stderr[-2000:])
    lo, hi = bands(C); words = edges(json.loads(r.stdout), lo, hi)
    out = {"words": words, "text": text, "note": note, "lo": lo, "floor": sorted(lo)[len(lo) // 10]}
    if text: _cache.put("words", saved, out)      # no words can mean whisper failed: try again next time
    return out

def gap_sound(lo, floor, a, b):
    """Seconds of sound in a gap between words that isn't silent: a "beep beep", "um", "ooh" or laugh the transcriber left out.
    0 if the gap is quiet or too short to matter."""
    g = lo[int(a * 100):int(b * 100)]; loud = sum(v > floor + 14 for v in g) / 100
    return loud if b - a >= 0.3 and loud >= 0.2 else 0

if __name__ == "__main__":
    if len(sys.argv) != 4: sys.exit(__doc__)
    date, S, E = sys.argv[1], secs(sys.argv[2]), secs(sys.argv[3])
    m = measure(date, S, E); words, text, note, lo, floor = m["words"], m["text"], m["note"], m["lo"], m["floor"]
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
