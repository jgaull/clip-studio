#!/usr/bin/env python3
"""The beats in a stretch of a recording: where each phrase ends, and what happens next in the picture and the sound.

Usage: tools/beats.py <date> <start> <end> [<start> <end> ...] [--all]      (each a few seconds to a minute; stream times like 1:48:49.5)
Ask for several stretches in one command: they're measured at the same time.

A cut feels right where the speaker moves on: the next line starts, a smile comes or goes, the head turns away, the eyes drop.
For every pause between phrases this lists those moments in order, in stream time, with how long after the last word each one comes:

    == after "...it wants the same time every day"  (sentence ends)   words end 0:40:12.68, next words 0:40:15.21, pause 2.53 s
       0:40:12.80  +0.12  mouth closes
       0:40:13.93  +1.25  head moves right                    <- first beat
       0:40:15.02  +2.34  mouth opens
       0:40:15.21  +2.53  next words: "that's all it"
       cut on the first beat: 0:40:13.93

"First beat" is the first sign of the next moment. It is the place to cut most of the time, not every time: a laugh or a look
that belongs to the line stays in (cut on the beat after it), and two phrases that are one thought need no cut between them.
The writer says which pauses are beats of the story. `--all` also lists what the picture does while words are being said.

What it measures:
  words        tools/words.py: each word's real start and end. A pause of 0.2 s or more ends a phrase.
  mouth        closes / opens (the gap between the lips, from the face's landmarks). It often opens a moment before the next word.
  smile        starts / ends (the mouth getting wider or narrower and staying that way).
  head         moves or turns: which way, and when it starts.
  face         goes out of view / comes back (looking away, a cutaway, a camera switch).
  eyes         close or drop (a blink, a squint, a look down), only where the eyes show. Behind dark glasses none are listed, and the
               output says so. At a stream's resolution this mostly catches looks down and squints; a quick blink can slip between frames.
  sound        a pause that holds sound that isn't words is flagged, not named or timed: listen to it. It may be the beat.

Limits. It measures the biggest face in the frame, 30 times a second, with macOS's built-in Vision (face-scan.swift, compiled on first use).
A small, turned or badly lit face is measured loosely, and a talking mouth changes shape all the time, so treat each line as a
candidate and look at the frames around the one you'd cut on. Times are good to about a frame.
"""
import os, sys, re, subprocess, tempfile, shutil
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import ROOT, source, secs, hms
import words as W

FPS = 30
BIN = os.path.join(ROOT, "tools", ".build", "face-scan")
PAUSE = 0.2          # a gap this long between words ends a phrase
CLOSED_FOR = 5       # frames the mouth stays shut before it counts as closed
SMILE_STEP = 0.035   # change in mouth width (as a share of the face's width) that counts as a smile starting or ending
HEAD_MOVE = 0.30     # how far the face travels in a third of a second, in face widths, to count as a head move
HEAD_TURN = 9.0      # or how many degrees it turns in that time
GLASSES = 0.62       # eye area darker than this share of the cheeks: the eyes are hidden

def scanner():
    src = os.path.join(ROOT, "tools", "face-scan.swift")
    if not os.path.exists(BIN) or os.path.getmtime(BIN) < os.path.getmtime(src):
        os.makedirs(os.path.dirname(BIN), exist_ok=True)
        tmp = f"{BIN}.{os.getpid()}"; subprocess.run(["swiftc", "-O", src, "-o", tmp], check=True); os.replace(tmp, BIN)
    return BIN

def faces(src, S, E):
    """One entry per 1/30 s from S: None, or the face's measurements (see face-scan.swift)."""
    tmp = tempfile.mkdtemp(prefix="clip-beats-")
    try:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{S:.3f}", "-t", f"{E - S:.3f}", "-i", src, "-vf", f"fps={FPS},scale=1280:-2",
                        "-q:v", "3", "-start_number", "0", os.path.join(tmp, "%06d.jpg")], stdin=subprocess.DEVNULL, check=True)
        r = subprocess.run([scanner(), tmp], capture_output=True, text=True, check=True).stdout
    finally: shutil.rmtree(tmp, ignore_errors=True)
    rows = {}
    keys = ("cx", "cy", "w", "h", "yaw", "pitch", "roll", "open", "wide", "eye_l", "eye_r", "dark")
    for l in r.splitlines():
        p = l.split("\t")
        if len(p) < 13 or not p[0].isdigit(): continue
        try: rows[int(p[0])] = {k: float(v) if v else 0.0 for k, v in zip(keys, p[1:])}
        except ValueError: pass
    return [rows.get(i) for i in range(max(rows) + 1 if rows else 0)]

# ---- small helpers for noisy per-frame numbers
def med(v):
    v = sorted(v); n = len(v)
    return (v[n // 2] + v[(n - 1) // 2]) / 2 if n else None
def pct(v, q):
    v = sorted(v); return v[min(len(v) - 1, int(q * len(v)))] if v else None
def series(fs, key):
    """A measurement per frame with short dropouts bridged (4 frames or fewer) and single-frame jumps smoothed. None where there's no face."""
    v = [f[key] if f else None for f in fs]; n = len(v); i = 0
    while i < n:
        if v[i] is None:
            j = i
            while j < n and v[j] is None: j += 1
            if 0 < i and j < n and j - i <= 4:
                for k in range(i, j): v[k] = v[i - 1] + (v[j] - v[i - 1]) * (k - i + 1) / (j - i + 1)
            i = j
        else: i += 1
    return [med([x for x in v[max(0, i - 1):i + 2] if x is not None]) if v[i] is not None else None for i in range(n)]
def window(v, a, b):
    return [x for x in v[max(0, a):max(0, b)] if x is not None]
def peaks(score, least, apart):
    """Frames where a score is at least `least` and the highest within `apart` frames."""
    out = []
    for i, x in enumerate(score):
        if x is None or x < least: continue
        near = [y for y in score[max(0, i - apart):i + apart + 1] if y is not None]
        if x >= max(near) and not (out and i - out[-1] <= apart): out.append(i)
    return out

def picture_beats(fs):
    """[(frame, kind, text)] for everything the face does, and whether the eyes show."""
    n, out = len(fs), []
    have = [f is not None for f in fs]
    # the face going out of view and coming back
    i = 0
    while i < n:
        if not have[i]:
            j = i
            while j < n and not have[j]: j += 1
            if j - i >= 8:
                if i > 0: out.append((i, "face", "face goes out of view"))
                if j < n: out.append((j, "face", "face comes back"))
            i = j
        else: i += 1
    if not any(have): return out, None
    # mouth closing and opening
    mo = series(fs, "open"); vals = [x for x in mo if x is not None]
    lo, hi = pct(vals, 0.10), pct(vals, 0.90)
    if hi - lo >= 0.015:
        thr = lo + 0.35 * (hi - lo)
        shut = [x is not None and x < thr for x in mo]; i = 0
        while i < n:
            if shut[i]:
                j = i
                while j < n and shut[j]: j += 1
                if j - i >= CLOSED_FOR:
                    if i > 0 and mo[i - 1] is not None: out.append((i, "close", "mouth closes"))
                    if j < n and mo[j] is not None: out.append((j, "open", "mouth opens"))
                i = j
            else: i += 1
    # a smile starting or ending: the mouth gets wider or narrower and stays that way
    mw = series(fs, "wide"); k = 8
    step = [None] * n
    for i in range(k, n - k):
        a, b = window(mw, i - k, i), window(mw, i, i + k)
        if len(a) >= 5 and len(b) >= 5: step[i] = med(b) - med(a)
    for i in peaks([abs(x) if x is not None else None for x in step], SMILE_STEP, k):
        out.append((i, "smile", "smile starts" if step[i] > 0 else "smile ends"))
    # the head moving or turning
    cx, cy, fw = series(fs, "cx"), series(fs, "cy"), series(fs, "w")
    ang = {a: series(fs, a) for a in ("yaw", "pitch", "roll")}
    k = 5; move, how = [None] * n, [""] * n
    for i in range(k, n - k):
        if None in (cx[i - k], cx[i + k], fw[i]) or not fw[i]: continue
        dx, dy = (cx[i + k] - cx[i - k]) * 16, (cy[i + k] - cy[i - k]) * 9
        d = (dx * dx + dy * dy) ** 0.5 / (fw[i] * 16)
        turn = 0
        for a in ang:
            p, q = window(ang[a], i - k, i), window(ang[a], i, i + k)
            if len(p) >= 3 and len(q) >= 3: turn = max(turn, abs(med(q) - med(p)))
        move[i] = max(d / HEAD_MOVE, turn / HEAD_TURN)
        way = ("right" if dx > 0 else "left") if abs(dx) >= abs(dy) else ("down" if dy > 0 else "up")
        how[i] = f"head moves {way}" if d / HEAD_MOVE >= turn / HEAD_TURN else "head turns"
    for i in peaks(move, 1.0, 10):
        j = i
        while j > 0 and move[j - 1] is not None and move[j - 1] >= 0.4 * move[i]: j -= 1     # back to where the move starts
        out.append((j, "head", how[i]))
    # the eyes closing or dropping (a blink, a squint, a look down), where they show
    dark = med([f["dark"] for f in fs if f])
    eyes = dark is not None and dark >= GLASSES
    if eyes:
        e = [None if f is None else (f["eye_l"] + f["eye_r"]) / 2 for f in fs]; i = 0
        while i < n:
            base = med(window(e, i - 20, i + 21))
            if e[i] is not None and base and e[i] < 0.6 * base:
                j = i
                while j < n and e[j] is not None and e[j] < 0.7 * base: j += 1
                if 2 <= j - i <= 10: out.append((i, "blink", "eyes close or drop"))
                i = j
            else: i += 1
    return sorted(out), eyes

def sentence_ends(text, words):
    """Indexes of the words that end a sentence, found by walking the transcript's sentences through the aligned words."""
    ends, at = set(), 0
    for s in re.split(r"(?<=[.?!])\s+", text):
        toks = re.findall(r"[A-Za-z']+|\d[\d,.]*", s)
        if not toks: continue
        last = toks[-1].lower()
        for i in range(min(len(words) - 1, at + len(toks) - 1), min(len(words), at + len(toks) * 4 + 4)):
            if words[i][0].lower().strip("'") == last.strip("'") or (last[0].isdigit() and i == at + len(toks) - 1):
                ends.add(i); at = i + 1; break
        else: at = min(len(words), at + len(toks))
    return ends

def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]; everything = "--all" in sys.argv
    if len(args) < 3 or len(args) % 2 == 0: sys.exit(__doc__)
    if len(args) > 3:
        scanner(); flag = ["--all"] if everything else []       # built once, before several need it
        run = lambda w: subprocess.run([sys.executable, os.path.abspath(__file__), args[0], *w, *flag], capture_output=True, text=True)
        todo = list(zip(args[1::2], args[2::2])); bad = 0
        with ThreadPoolExecutor(3) as pool:
            for w, r in zip(todo, pool.map(run, todo)): print(f"\n##### {w[0]}-{w[1]}\n{r.stdout}{r.stderr}".rstrip(), flush=True); bad |= r.returncode != 0
        sys.exit(int(bad))
    date, S, E = args[0], secs(args[1]), secs(args[2])
    if E - S > 75: sys.exit("at most about a minute at a time: the words are placed less well over longer stretches")
    m = W.measure(date, S, E)
    words = [w for w in m["words"] if w[1] is not None]
    fs = faces(source(date), S, E)
    pb, eyes = picture_beats(fs)
    pb = [(i / FPS, kind, text) for i, kind, text in pb]
    seen = sum(f is not None for f in fs)
    print(f"# {hms(S)}-{hms(E)}: {m['text']}")
    print(f"# face in {seen} of {len(fs)} frames" + ("" if seen else ": nothing to measure in the picture, words only") +
          ("" if eyes or not seen else "; eyes hidden (dark glasses?), so nothing is listed for them") +
          (f"; eyes close or drop {sum(k == 'blink' for _, k, _ in pb)} times" if eyes else ""))
    ends = sentence_ends(m["text"], words)
    quote = lambda ws: " ".join(w[0] for w in ws)
    shown = 0
    for i, (w, s, e) in enumerate(words):
        nxt = words[i + 1] if i + 1 < len(words) else None
        gap = (nxt[1] if nxt else E - S) - e
        if nxt and gap < PAUSE: continue
        to = nxt[1] if nxt else E - S
        phrase = []
        for x in reversed(words[:i + 1]):
            phrase.insert(0, x)
            if len(phrase) >= 5: break
        kind = "sentence ends" if i in ends else "pause inside a sentence"
        print(f'\n== after "...{quote(phrase)}"  ({kind})   words end {hms(S + e)}, ' +
              (f"next words {hms(S + to)}, pause {gap:.2f} s" if nxt else "end of this stretch"))
        # a head turn, a look away or a blink during the last word already belongs to the next moment; mouth and smile are only read once the word is over
        early = max(s, e - 1.0)
        rows = [(t, k, text) for t, k, text in pb if (early if k in ("head", "face", "blink") else e - 0.05) <= t <= to + 0.1]
        loud = W.gap_sound(m["lo"], m["floor"], e, to)
        if nxt: rows.append((to, "words", f'next words: "{quote(words[i + 1:i + 4])}"'))
        rows.sort()
        gap_frames = fs[int(e * FPS):int(to * FPS) + 1]
        if gap_frames and not any(gap_frames): print("   no face in the picture here: go by the sound, and look at the frames")
        if loud: print(f"   {loud:.1f} s of sound in this pause that isn't words (a laugh? a breath? an um?): listen, it may be the beat")
        # the mouth keeps moving for a moment after a word, so a mouth or smile change in the first 0.15 s is the word itself, not a beat
        counts = lambda r: r[1] in ("head", "face", "blink", "words") or (r[1] != "close" and r[0] >= e + 0.15)
        first = next((r for r in rows if counts(r)), None)
        for r in rows:
            print(f"   {hms(S + r[0]):>11}  {r[0] - e:+.2f}  {r[2]:<38}" + ("<- first beat" if r is first else ""))
        if first:
            # the next words and an opening mouth are cut just before, so neither leaks in; anything else is cut on
            back = {"words": 2 / FPS, "open": 1 / FPS}.get(first[1], 0)
            cut = max(e, first[0] - back); note = f"  ({'2 frames' if first[1] == 'words' else '1 frame'} before it)" if back else ""
            if first[0] < e: note = "  (the beat comes during the last word: cut as the word ends)"
            if nxt and cut > to - 2 / FPS: cut, note = max(e, to - 2 / FPS), "  (pulled back 2 frames from the next words)"
            print(f"   cut on the first beat: {hms(S + cut)}{note}")
        shown += 1
    if everything:
        print("\n== everything in the picture, in order")
        for t, k, text in pb: print(f"   {hms(S + t):>11}  {text}")
    if not shown: print("\nno pause of 0.2 s or more between words here")

if __name__ == "__main__": main()
