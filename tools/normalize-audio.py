#!/usr/bin/env python3
"""Peak-normalize a clip's audio, like Premiere Pro's "Normalize Max Peak to 0 dB".

Usage: tools/normalize-audio.py <clip.mp4> [target_db=0] [--dry-run]
Finds the single loudest sample (either channel) and applies one gain to the whole track so
that peak lands at the target. Relative levels inside the clip don't change. The video
stream is copied untouched; the audio is re-encoded (AAC 192k, 48 kHz) and the file is replaced.

- Reports where the peak is, so you can check it's the speaker's voice and not a wind gust, bump or
  handlebar knock (normalizing to a noise spike leaves the voice too quiet; fix the spike first).
- AAC encoding can overshoot a peak set exactly at 0 dB (clipping on playback). The result is
  measured after encoding; if it overshoots, the gain is trimmed and the encode redone.
"""
import sys, os, subprocess, array, re, tempfile, shutil

def peak(path):
    """(peak dB, time s) of the decoded audio."""
    raw = subprocess.run(["ffmpeg","-v","error","-i",path,"-vn","-f","f32le","-ac","2","-ar","48000","-"],
                         capture_output=True, check=True).stdout
    a = array.array("f"); a.frombytes(raw)
    m = max(range(len(a)), key=lambda i: abs(a[i])) if a else 0
    v = abs(a[m]) if a else 0.0
    import math
    return (20*math.log10(v) if v > 0 else -120.0), (m // 2) / 48000

def encode(src, gain, out):
    subprocess.run(["ffmpeg","-v","error","-y","-i",src,"-map","0:v","-map","0:a","-c:v","copy",
                    "-af",f"volume={gain:.3f}dB","-c:a","aac","-b:a","192k","-ar","48000",
                    "-movflags","+faststart",out], check=True)

def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    clip = args[0]; target = float(args[1]) if len(args) > 1 else 0.0
    p, t = peak(clip)
    print(f"before: peak {p:+.2f} dB at {int(t//60)}:{t%60:05.2f}")
    gain = target - p
    if "--dry-run" in sys.argv: print(f"would apply {gain:+.2f} dB"); return
    tmp = tempfile.mkdtemp(); out = os.path.join(tmp, "out.mp4")
    # AAC moves peaks by a few tenths of a dB either way, so measure the encoded result and
    # correct until it lands within 0.05 dB under the target (never over). Each attempt
    # encodes from the original file, so the audio is only ever encoded once.
    best = None
    for attempt in range(6):
        encode(clip, gain, out)
        q, tq = peak(out)
        if q <= target + 0.005 and (best is None or q > best[0]):
            best = (q, tq, gain); shutil.copy(out, out + ".best.mp4")
        if target - 0.05 <= q <= target + 0.005: break
        gain += (target - q) - (0.01 if q > target else 0)
    if best is None: raise SystemExit("could not get under the target; nothing changed")
    q, tq, gain = best; shutil.move(out + ".best.mp4", out)
    print(f"applied {gain:+.2f} dB -> after: peak {q:+.2f} dB at {int(tq//60)}:{tq%60:05.2f}")
    shutil.move(out, clip)

main()
