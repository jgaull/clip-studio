#!/usr/bin/env python3
"""Check that a clip's picture and sound come from the same moment of the source recording.

Usage: tools/sync-check.py <clip.mp4> <source> <src_start_s> <crop_x> [clip_t_s]
  src_start_s: where in the source this clip (or segment) is supposed to begin
  clip_t_s:    a point in the clip to test (default 1.0), inside one segment
Finds which source frame the clip's picture shows at clip_t, and where the clip's audio around
clip_t lines up in the source audio. If the two offsets match, picture and sound are in sync
with each other (and with the source). Prints both offsets and their difference in ms.
Source frames are placed by their REAL timestamps (showinfo with -copyts), not by counting k/30 from the
seek point: the recordings run at ~29.97 with uneven steps, and counting read up to a frame (+33 ms) off.
"""
import subprocess, sys, struct, re

clip, src, S, cx = sys.argv[1], sys.argv[2], float(sys.argv[3]), int(sys.argv[4])
T = float(sys.argv[5]) if len(sys.argv) > 5 else 1.0
W, H = 27, 48  # tiny thumbnails are enough to tell frames apart

def frames(path, start, dur, vf):
    """[(time, thumbnail)]: each frame's real timestamp, relative to the file start like -ss"""
    f0 = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=start_time", "-of", "csv=p=0", path],
        capture_output=True, text=True).stdout.strip() or 0)
    r = subprocess.run(["ffmpeg", "-hide_banner", "-ss", f"{start:.3f}", "-t", f"{dur:.3f}", "-copyts", "-i", path,
        "-fps_mode", "passthrough", "-vf", vf + f",showinfo,scale={W}:{H},format=gray", "-f", "rawvideo", "-"],
        capture_output=True, check=True)
    ts = [float(m) - f0 for m in re.findall(rb"pts_time:\s*([-0-9.e]+)", r.stderr)]
    return list(zip(ts, [r.stdout[i:i + W * H] for i in range(0, len(r.stdout) - W * H + 1, W * H)]))

def pcm(path, start, dur, sr=1000):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{start:.3f}", "-t", f"{dur:.3f}", "-i", path,
        "-ac", "1", "-ar", "16000", "-f", "s16le", "-"], capture_output=True, check=True).stdout
    s = struct.unpack(f"<{len(raw)//2}h", raw[:len(raw)//2*2])
    step = 16000 // sr
    return [sum(abs(v) for v in s[i:i+step]) / step for i in range(0, len(s) - step, step)]  # 1 ms envelope

# --- picture: which source frame matches the clip frame at T?
Tf, target = frames(clip, T, 1/30, "null")[0]   # the clip frame shown from Tf (~T)
SEARCH = 1.5
cands = frames(src, S + T - SEARCH, 2 * SEARCH, f"crop=608:1080:{cx}:0")
diffs = [sum(abs(a - b) for a, b in zip(target, c)) for _, c in cands]
k = min(range(len(diffs)), key=diffs.__getitem__)
v_off = cands[k][0] - (S + Tf)  # seconds: the clip frame shown from Tf is the source frame at S+Tf+v_off

# --- sound: where does the clip's audio around T line up in the source?
ca = pcm(clip, Tf, 2.0)
sa = pcm(src, S + Tf - SEARCH, 2.0 + 2 * SEARCH)
def score(lag):
    seg = sa[lag:lag + len(ca)]
    ma, mb = sum(ca) / len(ca), sum(seg) / len(seg)
    num = sum((a - ma) * (b - mb) for a, b in zip(ca, seg))
    da = sum((a - ma) ** 2 for a in ca) ** .5; db = sum((b - mb) ** 2 for b in seg) ** .5
    return num / (da * db or 1)
lags = range(0, len(sa) - len(ca))
best = max(lags, key=score)
a_off = best / 1000 - SEARCH  # the clip's sound at Tf is the source's sound at S+Tf+a_off

print(f"picture {v_off*1000:+6.0f} ms   sound {a_off*1000:+6.0f} ms   "
      f"=> picture ahead of sound by {(v_off - a_off)*1000:+.0f} ms   "
      f"(frame match {min(diffs)/(W*H):.1f}, audio match {score(best):.2f})")
