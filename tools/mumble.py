#!/usr/bin/env python3
"""What was said here? Transcribes one short moment six ways, with and without the background, and stops.
Run with tools/.venv-align/bin/python.

  mumble.py <date or file> <start> <end> [--names "Ana Diaz, @anabikes"] [--out <dir>]     times as h:mm:ss.xx or seconds, tight around the words

Prints every try, then what at least 3 of the 6 agree on, both readings if they split, or UNCLEAR, and saves a sound file for a person to listen to: the voice alone, then the original.
For a name, a handle or a line that goes on screen. If the answer wouldn't change the cut, don't run it. UNCLEAR means ask, not try again.
Agreement is what it sounds like, not proof: check a name's spelling somewhere else. --names adds two tries that know those names. They don't count, because a
hinted transcriber can hear a name that isn't there."""
import argparse, importlib, os, re, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from _common import MODEL, hms, secs, source, whisper, work_dir
iv = importlib.import_module("isolate-voice"); R = iv.R

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for k in ("what", "start", "end", "--names", "--out"): ap.add_argument(k)
    o = ap.parse_args(); what, a, b = o.what, secs(o.start), secs(o.end); is_file = os.path.isfile(what)
    if not 0 < b - a <= 12: sys.exit("give one short moment, 12 s at most")
    src = what if is_file else source(what); s0 = max(0, a - 4)          # isolation works better with some sound around the words
    x = iv.read(src, s0, b + 4 - s0); v = iv.isolate(x); W = whisper()
    cut = lambda s, pad: s[max(0, round((a - pad - s0) * R)):round((b + pad - s0) * R)]
    tries = [(n, s, pad) for pad in (0.05, 0.3, 1.5) for n, s in (("voice alone", v), ("original", x))]
    if o.names: tries += [("voice, names", v, 0.3), ("orig., names", x, 0.3)]
    with tempfile.TemporaryDirectory() as d:
        def hear(i):
            n, s, pad = tries[i]; c = cut(s, pad); c = c * min(30, .7 / (np.abs(c).max() + 1e-9)); q = np.zeros((R // 2, 2)); f = f"{d}/{i}.wav"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(R), "-ac", "2", "-i", "-", "-ac", "1", "-ar", "16000", f],
                           input=np.vstack([q, c, q]).astype(np.float32).tobytes(), check=True)
            r = subprocess.run([W, "-m", MODEL, "-f", f, "-l", "en", "-nt", "-np", *(["--prompt", o.names] if i > 5 else [])], capture_output=True, text=True)
            if r.returncode: sys.exit(f"transcription failed: {r.stderr.strip()[-200:]}")
            return " ".join(r.stdout.split())
        with ThreadPoolExecutor(3) as p: said = list(p.map(hear, range(len(tries))))
    for (n, _, pad), t in zip(tries, said): print(f"  {n:<12} +{pad:<4} s  {t or '(nothing)'}")
    key = lambda t: re.sub(r"[^a-z0-9 ]", "", t.lower()).replace(" ", "")
    votes = lambda t: sum(key(t) in key(u) for u in said[:6]) if len(key(t)) > 2 else 0      # a wider try that contains the words agrees too
    found = []
    for t in sorted(said[:6], key=lambda t: (-votes(t), -len(t))):      # a second, different reading with as much support is shown too, never dropped
        if votes(t) >= 3 and not any(key(t) in key(u) or key(u) in key(t) for u in found): found.append(t)
    if len(found) > 1: print("SPLIT, let the creator listen: " + "  or  ".join(f"{t} ({votes(t)} of 6)" for t in found))
    elif found: print(f"SOUNDS LIKE ({votes(found[0])} of 6 agree): {found[0]}")
    else: print("UNCLEAR: use your best guess or no caption, and let the creator listen")
    out = o.out or os.path.join(os.path.dirname(os.path.abspath(what)) if is_file else work_dir(what), "mumble"); os.makedirs(out, exist_ok=True)
    f = os.path.join(out, "mumble-" + hms(a).replace(":", "-") + ".wav"); g = lambda s: (c := cut(s, 1)) * min(8, .8 / (np.abs(c).max() + 1e-9))
    iv.write(np.vstack([g(v), np.zeros((R // 2, 2)), g(x)]), f); print("listen:", f)
if __name__ == "__main__": main()
