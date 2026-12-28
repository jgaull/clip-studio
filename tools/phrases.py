#!/usr/bin/env python3
"""Map phrases and the pauses between them, each phrase transcribed on its own.

Usage: tools/phrases.py <date> <start> <dur_s> [min_gap=0.5]
  start: seconds or h:mm:ss.xx into the stream (stream time = analysis audio.wav time = recording time)
Prints each phrase with its in/out and the gap before it. Use the silences, not whisper's word
timestamps (they smear), to pick cut points. Reads streams/<date>/audio.wav, which was extracted with
aresample=async so it is on the video's clock.
"""
import subprocess, struct, math, sys, os, tempfile
sys.path.insert(0, os.path.dirname(__file__)); from _common import *
date, S, D = sys.argv[1], secs(sys.argv[2]), float(sys.argv[3]); MINGAP = float(sys.argv[4]) if len(sys.argv) > 4 else 0.5
A = os.path.join(work_dir(date), "audio.wav"); W = whisper()
raw = subprocess.run(["ffmpeg","-v","error","-ss",str(S),"-t",str(D),"-i",A,"-af","highpass=f=300,lowpass=f=3000","-f","s16le","-"],capture_output=True).stdout
s = struct.unpack(f"<{len(raw)//2}h", raw); hop = 320   # 20 ms at 16 kHz
db = [20*math.log10(math.sqrt(sum(v*v for v in s[i:i+hop])/hop)+1) for i in range(0, len(s)-hop, hop)]
floor = sorted(db)[len(db)//5]; thr = floor + 6; on = [x > thr for x in db]
segs = []; i = 0
while i < len(on):
    if on[i]:
        j = i
        while j < len(on) and (on[j] or any(on[j:j+8])): j += 1
        if j - i >= 3: segs.append((S+i*0.02, S+j*0.02))
        i = j
    else: i += 1
ph = []
for a, b in segs:
    if ph and a - ph[-1][1] < MINGAP: ph[-1] = (ph[-1][0], b)
    else: ph.append((a, b))
C = os.path.join(tempfile.mkdtemp(prefix="clip-phrase-"), "c.wav"); prev = None
print(f"noise floor {floor:.1f} dB")
for a, b in ph:
    subprocess.run(["ffmpeg","-v","error","-y","-ss",f"{a-0.05:.2f}","-to",f"{b+0.1:.2f}","-i",A,"-af","apad=pad_dur=0.6",C], check=True)
    t = subprocess.run([W,"-m",MODEL,"-f",C,"-l","en","-nt","-np"],capture_output=True,text=True).stdout.replace("\n"," ").strip()
    if prev: print(f"      gap {a-prev:.2f}")
    print(f"{hms(a)}-{hms(b)}  {t}"); prev = b
