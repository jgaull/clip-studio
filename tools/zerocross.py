#!/usr/bin/env python3
"""Zero crossings at a segment's audio edges, for make-select.sh.

Usage: tools/zerocross.py <src> <seek> <dur> <pre> <d>
  Decodes the audio exactly as make-select.sh does for one segment (-ss <seek> -t <dur> -i <src>, then the
  segment is <pre> .. <pre>+<d> s into that), and prints "<zin> <zout>": seconds from the segment's start of
  the first zero crossing at or after its start, and of the last one at or before its end, each searched
  within 10 ms. make-select.sh silences the few samples outside them, so every join goes from zero to zero
  and doesn't click, without moving the cut (picture and sound stay frame-locked).
  Prints "0 <d>" (no gating) where no crossing is found, e.g. digital silence.
Our recordings are dual mono (L = R) with no DC offset (measured 2026-12-16), so one crossing serves both
channels. A new source with true stereo or a DC offset would need per-channel crossings or a highpass first.
"""
import subprocess, struct, sys
src, seek, dur, pre, d = sys.argv[1], *map(float, sys.argv[2:6])
SR, WIN = 48000, 0.010
raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{seek:.6f}", "-t", f"{dur:.6f}", "-i", src, "-vn",
                      "-af", f"atrim=start={pre:.6f}:end={pre + d:.6f},asetpts=PTS-STARTPTS",
                      "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True, check=True).stdout
x = struct.unpack(f"<{len(raw) // 4}f", raw)
n, w = len(x), int(WIN * SR)
def crossing(rng):
    """First i in rng where the wave touches or crosses zero between samples i-1 and i."""
    for i in rng:
        if 0 < i < n and (x[i] == 0 or (x[i - 1] < 0) != (x[i] < 0)):
            # of the two samples around the crossing, keep the one nearer zero
            return i if abs(x[i]) <= abs(x[i - 1]) else i - 1
    return None
zi = crossing(range(1, min(w, n)))
zo = crossing(range(n - 1, max(n - w, 1), -1))
print(f"{(zi or 0) / SR:.6f} {(zo / SR if zo is not None else d):.6f}")
