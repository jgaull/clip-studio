#!/usr/bin/env python3
"""Is the sound late (or early) against the speaker's mouth? Measures the file itself, so it catches a recording that was out of sync before we got it.
Every other sync check compares a render with its recording, and passes when both are wrong.
Run with tools/.venv-align/bin/python. macOS only (Apple's face tracking).

  lip-delay.py <video> <start>-<end> [<start>-<end> ...]      times as h:mm:ss or seconds; stretches where one face is on screen, talking

Two measurements, both with what an in-sync clip reads (lips move before the sound does) already taken off:
  lips shut   P, B and M need closed lips: how long after the lips shut those sounds come. Best, with 12 sounds or more.
  movement    the lag where mouth movement and loudness match best. Backs the first one up.
The reading can be off by about 100 ms on a given speaker, so it finds a problem and a first number; it doesn't prove a fix. To prove one, step through 3 or 4 clear P/B sounds
in the render: the lips should leave closed 0-60 ms before the burst in a spectrogram, and never after it. Don't use a finished clip as the zero: it can be late too.
+400 ms = the sound is 400 ms late: show the picture from 12 frames (at 30 fps) EARLIER than the sound. -400 ms = it's early: show the picture from 12 frames LATER. Over about 60 ms, step through the frames.
A live stream's delay can change during the recording: measure close to each clip, and measure the render again after fixing it."""
import logging, os, shutil, subprocess, sys, tempfile, warnings
warnings.filterwarnings("ignore"); logging.disable(50)
import numpy as np
from scipy.signal import butter, sosfiltfilt
from _common import MODEL, secs, whisper
HERE = os.path.dirname(os.path.abspath(__file__)); SHUT, MOVE = .04, .05      # readings of clips checked frame by frame: lips part 0-60 ms before the sound
G = np.arange(-.9, 1.3, .01); L = np.arange(-120, 121)

def lips():
    exe = os.path.expanduser("~/.cache/clips-lips"); src = f"{HERE}/lips.swift"
    if not os.path.exists(exe) or os.path.getmtime(exe) < os.path.getmtime(src): subprocess.run(["swiftc", "-O", src, "-o", exe], check=True, stderr=subprocess.DEVNULL)
    return exe

def measure(src, a, d, model, meta):
    import align, whisperx
    ff = ["ffmpeg", "-v", "error", "-ss", str(a), "-t", str(d), "-i", src]
    with tempfile.TemporaryDirectory() as t:
        subprocess.run([*ff, "-vf", "fps=30,scale=960:-2:out_range=full,format=yuvj420p", "-q:v", "3", f"{t}/%05d.jpg"], check=True)
        o = [l.split() for l in subprocess.run([lips(), t], capture_output=True, text=True).stdout.strip().split("\n")]
        subprocess.run([*ff, "-vn", "-ac", "1", "-ar", "16000", f"{t}/a.wav"], check=True)
        txt = " ".join(subprocess.run([whisper(), "-m", MODEL, "-f", f"{t}/a.wav", "-l", "en", "-nt", "-np"], capture_output=True, text=True).stdout.split())
        au = whisperx.load_audio(f"{t}/a.wav")
    inner = np.array([float(x[1]) for x in o]); outer = np.array([float(x[3]) if len(x) > 3 else np.nan for x in o]); ok = np.isfinite(inner); tt = (np.arange(len(o)) + .5) / 30
    if ok.mean() < .5: return ok.mean(), [], None
    r = whisperx.align([{"text": align.spell(txt), "start": 0., "end": len(au) / 16000}], model, meta, au, "cpu", return_char_alignments=True) if txt else {"segments": []}
    ev = [c["start"] for s in r["segments"] for c in s["chars"] if c["char"] in "pbm" and c.get("start") and c.get("score", 0) > .3]
    z = (inner - np.nanmedian(inner)) / (np.nanstd(inner) + 1e-9)
    E = [np.where((e - G > 0) & (e - G < d), np.interp(e - G, tt[ok], z[ok]), np.nan) for e in ev]
    c = None
    if d >= 8:
        x = sosfiltfilt(butter(4, [250, 3500], "band", fs=16000, output="sos"), au); n = len(x) // 160; e = np.log10(np.sqrt((x[:n * 160].reshape(n, 160) ** 2).mean(1)) + 1e-4)
        hp = butter(2, [.7, 9], "band", fs=100, output="sos"); A = sosfiltfilt(hp, e); B = sosfiltfilt(hp, np.interp(np.arange(n) / 100 + .005, tt[ok], outer[ok])); k = 150
        c = np.array([np.corrcoef(A[k + l:len(A) - k + l], B[k:len(B) - k])[0, 1] for l in L])
    return ok.mean(), E, c

def main():
    if len(sys.argv) < 3 or sys.argv[1] in ("-h", "--help"): sys.exit(__doc__)
    import whisperx
    model, meta = whisperx.load_align_model("en", "cpu"); src = sys.argv[1]; E, C = [], []
    for w in sys.argv[2:]:
        a, b = (secs(x) for x in w.split("-")); cov, e, c = measure(src, a, b - a, model, meta); E += e; C += [c] if c is not None and np.isfinite(c).all() else []      # a muted stretch has no lag
        print(f"  {w}: face on screen {cov:.0%}, {len(e)} P/B/M sounds" + ("" if cov >= .5 else "  (skipped)"))
    if len(E) >= 4:
        E = np.array(E); f = lambda q: G[np.convolve(np.nan_to_num(np.nanmean(q, 0), nan=9), np.ones(5) / 5, "same")[3:-3].argmin() + 3]
        rng = np.random.default_rng(1); lo, hi = np.percentile([f(E[rng.integers(0, len(E), len(E))]) for _ in range(300)], [16, 84])
        print(f"lips shut: sound {1000 * (f(E) - SHUT):+.0f} ms   (likely {1000 * (lo - SHUT):+.0f} to {1000 * (hi - SHUT):+.0f}; {len(E)} sounds)" + ("   WEAK: too spread out to trust alone" if hi - lo > .08 or len(E) < 12 else ""))
    else: print("lips shut: too few P/B/M sounds")
    if C:
        c = np.mean(C, 0); i = c.argmax(); far = c[np.abs(L - L[i]) > 25].max()
        print(f"movement:  sound {L[i] * 10 - 1000 * MOVE:+.0f} ms   (match {c[i]:.2f}, next best {far:.2f})" + ("   WEAK" if c[i] < 1.4 * far else ""))

if __name__ == "__main__": main()
