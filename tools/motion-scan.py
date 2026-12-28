#!/usr/bin/env python3
"""Find moments when something moves through one region of the picture (B-roll hunting).

Usage: tools/motion-scan.py <date> <start> <dur_s> <w:h:x:y crop of the 1920x1080 frame> [factor=3]
Example: the bike-lane side of a parked-camera shot:  tools/motion-scan.py 2026-12-06 1:03:30 330 900:500:1020:250
Prints time ranges whose frame-to-frame change is above factor x the median (cars, bikes, people, but
also the speaker's own hand gestures). Then look at a contact sheet of each to see what it is.
"""
import subprocess, sys, os
sys.path.insert(0, os.path.dirname(__file__)); from _common import *
date, S, D, crop = sys.argv[1], secs(sys.argv[2]), float(sys.argv[3]), sys.argv[4]; k = float(sys.argv[5]) if len(sys.argv) > 5 else 3
b = subprocess.run(["ffmpeg","-v","error","-ss",str(S),"-t",str(D),"-i",source(date),"-vf",f"fps=5,crop={crop},scale=90:50,format=gray","-f","rawvideo","-"],capture_output=True).stdout
n = 90*50; fr = [b[i:i+n] for i in range(0, len(b)-n+1, n)]
d = [sum(abs(x-y) for x, y in zip(a, c))/n for a, c in zip(fr, fr[1:])]
med = sorted(d)[len(d)//2]; ev = []
for i, v in enumerate(d):
    if v > k*med:
        t = S + (i+1)/5
        if ev and t - ev[-1][1] < 1.5: ev[-1][1] = t; ev[-1][2] = max(ev[-1][2], v)
        else: ev.append([t, t, v])
print("median", round(med, 2))
for a, c, v in ev: print(f"{hms(a)}-{hms(c)}  peak {v:.1f}")
