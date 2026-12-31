#!/usr/bin/env python3
"""Lift a voice out of a noisy background, or measure how clear it is. Runs on this Mac (macOS voice isolation); nothing is uploaded.
Run with tools/.venv-align/bin/python.

  isolate-voice.py measure <clip> [start end]     how far the voice stands above the background while someone talks
  isolate-voice.py make <clip> <out> [--under 11] the voice, with the original sound kept <under> dB below it so it still sounds like the place.
                                                  A video keeps its picture untouched; <out>.wav writes the sound alone.
Start `make` from sound that hasn't been normalized; run normalize-audio.py after it."""
import argparse, os, subprocess, sys, tempfile
import numpy as np
from _common import ROOT
R = 48000; SRC = os.path.join(ROOT, "tools", "voice-isolate.swift"); BIN = os.path.join(ROOT, "tools", ".build", "voice-isolate")
db = lambda x: 20 * np.log10(np.sqrt((x ** 2).mean()) + 1e-9)

def read(path, start=0, dur=None):
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(0, start):.4f}", *(["-t", f"{dur:.4f}"] if dur else []), "-i", path, "-vn", "-ac", "2", "-ar", str(R), "-f", "f32le", "-"],
                       capture_output=True, check=True)
    return np.frombuffer(r.stdout, np.float32).reshape(-1, 2).astype(float)

def write(x, out, src=None):
    """x to <out>; with src, src's picture with x as its sound"""
    pic = ["-i", src, "-map", "1:v", "-map", "0:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart"] if src else ["-c:a", "pcm_f32le"]
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(R), "-ac", "2", "-i", "-", *pic, out], input=x.astype(np.float32).tobytes(), check=True)

def isolate(x):
    """the voice in x, same length, in step with it"""
    if not os.path.exists(BIN) or os.path.getmtime(BIN) < os.path.getmtime(SRC):
        os.makedirs(os.path.dirname(BIN), exist_ok=True)
        tmp = f"{BIN}.{os.getpid()}"; subprocess.run(["swiftc", "-O", "-suppress-warnings", SRC, "-o", tmp], check=True); os.replace(tmp, BIN)
    with tempfile.TemporaryDirectory() as d:
        write(x, d + "/in.wav")
        r = subprocess.run([BIN, d + "/in.wav", d + "/out.wav"], capture_output=True, text=True)
        if r.returncode: sys.exit("voice isolation failed: " + r.stderr.strip()[-300:])
        y = read(d + "/out.wav")
    k = round(float(r.stdout) * R); y = y[k:k + len(x)]
    return np.pad(y, ((0, len(x) - len(y)), (0, 0)))

def talking(v, hop=R // 20):
    """50 ms blocks where the isolated voice is within 20 dB of its loud level"""
    lv = np.array([db(v[i:i + hop]) for i in range(0, len(v) - hop + 1, hop)])
    return np.repeat(lv > max(np.percentile(lv, 95) - 20, -60), hop)

def clear(x, v):
    """dB of voice over everything else, ear-weighted, while someone talks"""
    f = np.fft.rfftfreq(len(x), 1 / R); f2 = f ** 2 + 1e-9
    w = 12194 ** 2 * f2 ** 2 / ((f2 + 20.6 ** 2) * np.sqrt((f2 + 107.7 ** 2) * (f2 + 737.9 ** 2)) * (f2 + 12194 ** 2))   # A-weighting
    aw = lambda s: np.fft.irfft(np.fft.rfft(s.mean(1)) * w, len(s))
    on = talking(v); n = len(on)
    if not on.any(): return None, 0
    return db(aw(v)[:n][on]) - db(aw(x - v)[:n][on]), on.mean() * n / R

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); sp = ap.add_subparsers(dest="cmd", required=True)
    m = sp.add_parser("measure"); m.add_argument("clip"); m.add_argument("start", type=float, nargs="?", default=0); m.add_argument("end", type=float, nargs="?")
    k = sp.add_parser("make"); k.add_argument("clip"); k.add_argument("out"); k.add_argument("--under", type=float, default=11)
    a = ap.parse_args()
    if a.cmd == "measure":
        x = read(a.clip, a.start, a.end - a.start if a.end else None); c, t = clear(x, isolate(x))
        print("no voice found" if c is None else f"voice {c:+.1f} dB over the background ({t:.1f} s of talking)" + ("" if c >= 10 else "  UNDER 10: hard to hear, unless the music is the point")); return
    if os.path.abspath(a.clip) == os.path.abspath(a.out): sys.exit("write to a new file, not over the original")
    x = read(a.clip); v = isolate(x); y = v + x * 10 ** (-a.under / 20); y *= min(1, .98 / np.abs(y).max())
    write(y, a.out, None if a.out.endswith(".wav") else a.clip); print("wrote", a.out)
if __name__ == "__main__": main()
