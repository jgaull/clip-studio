#!/usr/bin/env python3
"""Find repeated (frozen) frames in an export: each shows as a hitch in moving footage.

Usage: tools/frame-check.py <clip.mp4> [threshold=0.15]
Prints the frame count and the time of every frame nearly identical to the one before. A finished
cut should list none (a real hold, e.g. a parked camera with nothing moving, is the only exception:
check those against the source with the same scan).
"""
import subprocess, sys
clip = sys.argv[1]; th = float(sys.argv[2]) if len(sys.argv) > 2 else 0.15; W, H = 54, 96
b = subprocess.run(["ffmpeg","-v","error","-i",clip,"-fps_mode","passthrough","-vf",f"scale={W}:{H},format=gray","-f","rawvideo","-"],capture_output=True).stdout
n = W*H; fr = [b[i:i+n] for i in range(0, len(b)-n+1, n)]
d = [sum(abs(x-y) for x, y in zip(a, c))/n for a, c in zip(fr, fr[1:])]
rep = [f"{(i+1)/30:.2f}" for i, v in enumerate(d) if v < th]
med = sorted(d)[len(d)//2] if d else 0
print(f"{len(fr)} frames ({len(fr)/30:.2f}s), median change {med:.2f}; repeated frames at: {rep or 'none'}")
