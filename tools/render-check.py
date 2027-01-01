#!/usr/bin/env python3
"""Render a clip and run the whole technical check, with everything that can overlap running at once.

Usage: tools/render-check.py <date> <NN-slug> --finish [--why "..."] [--pics <folder>]
         The fine cut, from timeline.otio to the finished vertical: clean.mp4 (picture, layers and sound), then any blurs, the captions and the
         loudness, into final.mp4, then every check on that file. After any change to the timeline, run this again. It needs no 16:9 render.
       tools/render-check.py <date> <NN-slug> <kind> [--wide] [--why "..."] [--pics <folder>]
         Just a render, checked. A rough cut is tight-16x9 --wide.
       tools/render-check.py <date> <NN-slug> --file <video.mp4> [--pics <folder>]
         Checks a video that's already made (the finished one, with captions and final sound) and renders nothing.
       tools/render-check.py <date> <NN-slug> --draft <video.mp4> [--wide]
         A quick half-size copy for judging the story. Prints its words and its cuts' flags. Never goes to the creator.

Runs join-check, picture-check, hitch-check, frame-check, a transcript of the whole clip, and the length, loudness, format, and lip sync (how far each
frame's moment in the recording is from its sound's).
Ends with one line per thing to look at. Exit 0: nothing flagged. 1: look at the flags. 2: a check couldn't run, so the clip is NOT checked.
It can't compare the words with the script or judge a flag: read the transcript, and look at the picture of every join flag (--pics).
"""
import json, os, re, shutil, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from _common import *
T = os.path.join(ROOT, "tools"); PY = os.path.join(T, ".venv-align", "bin", "python")

def opt(a, name, flag=False):
    if name not in a: return False if flag else None
    i = a.index(name)
    if flag: a.pop(i); return True
    if i + 1 >= len(a): sys.exit(__doc__)
    v = a[i + 1]; del a[i:i + 2]; return v
def run(*cmd):
    r = subprocess.run(cmd, capture_output=True, text=True, stdin=subprocess.DEVNULL); return r.returncode, r.stdout.strip(), r.stderr.strip()

def tool(name, *args):
    """A check that exits 0 (clean) or 1 (flags, which it prints) -> (lines to look at, everything it said)"""
    code, out, err = run(PY, os.path.join(T, name), *args)
    last = out.split("\n")[-1]
    if code not in (0, 1) or not re.search(r"\d+ to look at", last): raise RuntimeError(err[-1500:] or out[-1500:] or f"exit {code}")
    return ([] if code == 0 else out.split("\n")[:-1]), out
def joins(date, slug, pics):
    flags, out = tool("join-check.py", date, slug, *(["--pics", pics] if pics else []))
    return [l for l in flags if re.search(r"  (INSIDE|TIGHT) ", l)], out
def frames(f):
    code, out, err = run(PY, os.path.join(T, "frame-check.py"), f)
    if code or "repeated frames at:" not in out or out.startswith("0 frames"): raise RuntimeError(err or out or "no answer")
    return ([] if out.endswith("none") else [out.split("; ")[-1]]), out
def words(f):
    with tempfile.TemporaryDirectory() as d:
        w = os.path.join(d, "x.wav"); code, _, err = run("ffmpeg", "-v", "error", "-y", "-i", f, "-vn", "-ac", "1", "-ar", "16000", w)
        if code: raise RuntimeError(err)
        code, out, err = run(whisper(), "-m", MODEL, "-f", w, "-l", "en", "-np", "-nt")
        if code or not out: raise RuntimeError(err[-800:] or "no words came back")
    return [], " ".join(out.split())
def facts(f, tl):
    """length against the timeline, size, and how loud the loudest moment is"""
    with ThreadPoolExecutor(2) as p:
        a = p.submit(run, "ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height,nb_frames,duration,start_time", "-of", "json", f)
        b = p.submit(run, "ffmpeg", "-hide_banner", "-nostats", "-i", f, "-vn", "-af", "volumedetect", "-f", "null", "-")
        st, vol = json.loads(a.result()[1] or "{}").get("streams", []), b.result()[2]
    v = next((s for s in st if s["codec_type"] == "video"), None); s = next((s for s in st if s["codec_type"] == "audio"), None); m = re.search(r"max_volume: (\S+) dB", vol)
    if not (v and s and m): raise RuntimeError("the video or the sound is missing")
    code, out, err = run(PY, "-c", "import sys,opentimelineio as o;t=o.adapters.read_from_file(sys.argv[1]);v=next(x for x in t.tracks if x.kind=='Video');"
                                  "print(sum(round(c.source_range.duration.to_seconds()*30) for c in v if not isinstance(c,o.schema.Transition)))", tl)
    if code: raise RuntimeError(err[-800:])
    n, flags = int(v["nb_frames"]), []
    if n != int(out): flags.append(f"{n} frames, but the timeline has {out}: was it made from this version?")
    if abs(float(v["duration"]) - float(s["duration"])) > .1: flags.append(f"picture {v['duration']} s, sound {s['duration']} s")
    if abs(float(v["start_time"]) - float(s["start_time"])) > .005: flags.append(f"the picture starts at {v['start_time']} s and the sound at {s['start_time']} s")
    if float(m[1]) < -12: flags.append(f"very quiet: the loudest moment is {m[1]} dB")
    return flags, f"{v['width']}x{v['height']}, {n} frames ({n / 30:.2f} s), loudest moment {m[1]} dB"

def lips(mapf, tl):
    """Every frame's moment in the recording against its sound's, for shots where the two belong together. (picture-check lists the rest.)"""
    code, out, err = run(PY, "-c", """import sys
sys.path.insert(0, sys.argv[3]); import timeline as T
tl = T.otio.adapters.read_from_file(sys.argv[2]); A = [(p, p + d, T.sec(c.source_range.start_time)) for k, c, p, d, _, _ in T.items(T.track(tl, 'A1')) if k == 'clip']
worst, n = {}, 0
for l in open(sys.argv[1]):
    if l[0] == '#': continue
    f, t, shot, src, _ = l.split('\\t'); t, src = float(t), float(src); a = next((a for a in A if a[0] <= t + 1e-3 < a[1]), None)
    if src < 0 or not a: continue
    off = src - (a[2] + t - a[0])
    if abs(off) <= .1: n += 1; worst[shot] = max(worst.get(shot, 0), off, key=abs)
for s, o in worst.items(): print(s, round(o * 1000), n)""", mapf, tl, T)
    if code: raise RuntimeError(err[-800:])
    R = [l.split() for l in out.splitlines()]
    return [f"shot {s}: picture {o} ms off its sound" for s, o, _ in R if abs(int(o)) > 45], f"{len(R)} shots in sync to within {max((abs(int(r[1])) for r in R), default=0)} ms" if R else "no shot has its own sound"

def finished(folder, tl, clean):
    """clean render -> blurs -> captions -> loudness -> final.mp4. The finished file appears only when every step worked."""
    final, mapf = os.path.join(folder, "final.mp4"), os.path.join(folder, "clean.map.tsv")
    def step(what, *cmd):
        code, out, err = run(*cmd)
        if code: print(f"{what} FAILED\n{(err or out)[-1500:]}\nNOT FINISHED, NOT CHECKED"); sys.exit(2)
        print(f"{what}: {out.splitlines()[-1] if out else 'done'}", *[l for l in err.splitlines() if l.startswith("NOTE")], sep="\n  ", flush=True)
    with tempfile.TemporaryDirectory() as d:
        now = clean; blurs = json.load(open(tl)).get("metadata", {}).get("bike_curious", {}).get("blurs", [])
        for k, (track, boxes) in enumerate(blurs): n = os.path.join(d, f"b{k}.mp4"); step("blur", PY, os.path.join(T, "plateblur.py"), now, n, track, boxes, "src", mapf); now = n
        caps = run(os.path.join(T, "timeline.py"), "captions", tl)
        if caps[0]: print(f"captions FAILED\n{caps[2][-1500:]}\nNOT FINISHED, NOT CHECKED"); sys.exit(2)
        n = os.path.join(d, "final.mp4")
        if caps[1]:
            c = os.path.join(d, "caps.txt"); open(c, "w").write(caps[1] + "\n"); step("captions", sys.executable, os.path.join(T, "subtitles.py"), "burn", now, c, n)
        else: print("captions: none on the timeline"); shutil.copy(now, n)
        step("loudness", sys.executable, os.path.join(T, "normalize-audio.py"), n); shutil.move(n, final)
    shutil.copy(mapf, os.path.join(folder, "final.map.tsv")); return final

def main():
    a = sys.argv[1:]; wide = opt(a, "--wide", True); finish = opt(a, "--finish", True); why = opt(a, "--why"); pics = opt(a, "--pics"); file = opt(a, "--file"); draft = opt(a, "--draft")
    if len(a) != (2 if file or draft or finish else 3) or bool(file) + bool(draft) + finish > 1 or (finish and wide): sys.exit(__doc__)
    if finish: a.append("clean")
    date, slug = a[:2]; folder = clip_dir(date, slug); tl = os.path.join(folder, "timeline.otio"); t0 = time.time()
    if not os.path.exists(tl): sys.exit(f"no {tl}")
    out = os.path.abspath(file or draft or os.path.join(folder, a[2] + ".mp4"))
    if file and not os.path.exists(out): sys.exit(f"no {out}")
    with ThreadPoolExecutor(8) as pool:
        jobs = [("joins", pool.submit(joins, date, slug, pics)), ("picture from another moment", pool.submit(tool, "picture-check.py", date, slug))]
        if not file:
            base = [os.path.join(T, "timeline.py"), "render", tl]
            todo = [[*base, "draft", "--draft", "--out", out, *(["--wide"] if wide else [])]] if draft else [[*base, a[2], "--why", why or "", *(["--wide"] if wide else [])]]
            done = [run(*c) for c in todo]
            for code, said, err in done: print("\n".join(x for x in (said, err) if x), flush=True)
            if any(d[0] for d in done): print("NOT RENDERED, NOT CHECKED"); sys.exit(2)
            if finish: out = finished(folder, tl, out)
            if not draft: jobs.append(("lip sync", pool.submit(lips, os.path.splitext(out)[0] + ".map.tsv", tl)))
        jobs.append(("words", pool.submit(words, out)))
        if not draft:
            jobs += [("sound", pool.submit(tool, "hitch-check.py", date, slug, out)), ("repeated frames", pool.submit(frames, out)), ("file", pool.submit(facts, out, tl))]
        flags, broken = [], []
        for name, j in jobs:
            try: bad, said = j.result()
            except BaseException as e: broken.append(name); print(f"\n== {name}: COULDN'T RUN\n{e}"); continue
            flags += [(name, l.strip()) for l in bad]
            print(f"\n== {name}\n{said if name in ('words', 'file', 'lip sync') or not bad else said.split(chr(10))[-1]}")
    print(f"\n== {'DRAFT, for the story only' if draft else 'RESULT'}: {out} ({time.time() - t0:.0f} s)")
    for name, l in flags: print(f"LOOK  {name}: {l}")
    if broken: print("NOT CHECKED: " + ", ".join(broken) + " couldn't run"); sys.exit(2)
    print(f"{len(flags)} to look at. Now read the words against the script.")
    sys.exit(1 if flags else 0)
if __name__ == "__main__": main()
