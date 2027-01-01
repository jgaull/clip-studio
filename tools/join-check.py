"""Find audio cuts that land inside a sound: a clipped word, or a scrap of a word left behind.

Run with tools/.venv-align/bin/python (numpy, matplotlib, opentimelineio).
Usage: tools/.venv-align/bin/python tools/join-check.py <date> <NN-slug | "ranges"> [--pics <folder>] [--all]
  A slug reads A1 of work/<slug>/timeline.otio. A ranges string is make-select.sh's ("A-B,A-B@V,...").
  Prints every place the sound is cut, with a verdict. Exits 1 if any needs a look.
    ok      it's quiet at the cut
    TIGHT   a sound starts (in) or ends (out) within 15 ms of the cut: its first or last instant can be lost
    INSIDE  sound runs across the cut: a clipped word, a scrap of the next one, or two words run together
  For INSIDE and TIGHT it prints the word at the cut (words.py; a hint, it can name the neighbour) and the nearest quiet
  spots, and --pics saves a picture of the sound around it (red = thrown away). --all pictures the ok ones too.

Why: a transcript of the render can read clean over a clipped "s" or 0.1 s of a leftover word. This looks at the
recording on BOTH sides of the cut. Loud wind or traffic can flag a clean cut; look at the picture before moving it.
"""
import sys, os, re, subprocess
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from _common import *
import numpy as np
SR, HOP, WIN = 16000, 80, 240            # 5 ms steps, 15 ms window
PAD = 3.0                                # seconds of recording read on each side of a cut

def edges_from_ranges(s):
    """[(start, end, when it starts in the clip)]"""
    out, at = [], 0.0
    for r in s.split(","):
        a, b = r.split("@")[0].split("-"); out.append((secs(a), secs(b), at)); at += secs(b) - secs(a)
    return out

def edges_from_timeline(path):
    import opentimelineio as otio
    tl = otio.adapters.read_from_file(path)
    A = next(t for t in tl.tracks if t.name == "A1")
    out, kids, at = [], list(A), 0.0; fade = lambda i: isinstance(kids[i], otio.schema.Transition) if 0 <= i < len(kids) else False
    for i, c in enumerate(kids):
        if isinstance(c, otio.schema.Transition): continue
        if isinstance(c, otio.schema.Clip):                   # a crossfade plays past the edit point on both sides
            head, tail = kids[i - 1].in_offset.to_seconds() if fade(i - 1) else 0, kids[i + 1].out_offset.to_seconds() if fade(i + 1) else 0
            out.append((c.source_range.start_time.to_seconds() - head, c.source_range.end_time_exclusive().to_seconds() + tail, at - head))
        at += c.source_range.duration.to_seconds()            # gaps count too
    return out

def load(src, t):
    t0 = max(0, t - PAD)
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t0:.3f}", "-i", src, "-t", f"{t - t0 + PAD:.3f}", "-vn", "-af",
                        "aresample=async=1:first_pts=0", "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(r, np.float32), t - t0

def levels(x):
    """Loudness above the background, as a share of how loud speech gets here (0 = background, 1 = speech),
    the larger of the voice band (100-1000 Hz) and the hiss band (3-8 kHz, where s, f, t and ch are)."""
    n = (len(x) - WIN) // HOP + 1
    if n < 20: return np.zeros(1)
    fr = np.lib.stride_tricks.sliding_window_view(x, WIN)[::HOP][:n] * np.hanning(WIN)
    P, f, out = np.abs(np.fft.rfft(fr, 512)) ** 2, np.fft.rfftfreq(512, 1 / SR), []
    for lo, hi in ((100, 1000), (3000, 8000)):
        e = 10 * np.log10(P[:, (f >= lo) & (f < hi)].sum(1) + 1e-9)
        a, b = np.percentile(e, 10), np.percentile(e, 90)
        out.append((e - a) / max(b - a, 12))      # 12 dB: don't blow quiet stretches up into "speech"
    return np.maximum(*out)

LOUD = 0.4
def judge(lv, c, side):
    """c = the cut, s from the start of lv"""
    at = lambda s: lv[max(0, min(len(lv) - 1, int(round((s * SR - WIN / 2) / HOP))))]
    before, after = max(at(c - .010), at(c - .015)), max(at(c + .010), at(c + .015))
    if before > LOUD and after > LOUD: return "INSIDE"
    if (after if side == "in" else before) > LOUD: return "TIGHT"
    return "ok"

def quiet_near(lv, c, t):
    """the nearest quiet 20 ms on each side of the cut, within 0.25 s: where to move it"""
    i0, out = int(round((c * SR - WIN / 2) / HOP)), []
    for d in (-1, 1):
        for k in range(1, 51):
            i = i0 + d * k
            if 2 <= i < len(lv) - 2 and lv[i - 2:i + 3].max() < LOUD / 2: out.append(f"{hms(t + d * k * HOP / SR)} ({d * k * HOP / SR:+.2f})"); break
    return "; quiet at " + " or ".join(out) if out else "; no quiet spot within 0.25 s"

def words_at(date, t):
    r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "words.py"), date, f"{max(0, t - 1.5):.3f}", f"{t + 1.5:.3f}"], capture_output=True, text=True)
    return [(secs(m[1]), secs(m[2]), m[3]) for m in re.finditer(r"^ *(\d+:\d\d:[\d.]+) +(\d+:\d\d:[\d.]+)  (\S+)", r.stdout, re.M)]

def say(words, t, side):
    for a, b, w in words:
        if a + .015 < t < b - .015:
            kept = (b - t if side == "in" else t - a) / (b - a)
            return f'cuts through "{w}" (keeps {kept * 100:.0f}% of it; it runs {hms(a)}-{hms(b)})'
    prev = next((w for w in reversed(words) if w[1] <= t + .015), None); nxt = next((w for w in words if w[0] >= t - .015), None)
    return f'between "{prev[2] if prev else "?"}" and "{nxt[2] if nxt else "?"}": run together, or a sound that isn\'t a word'

def picture(x, c, t, side, words, title, path):
    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    R = .45; a, b = int(max(0, c - R) * SR), int((c + R) * SR); y = x[a:b]; T = np.arange(len(y)) / SR + a / SR - c
    fig, (p, q) = plt.subplots(2, 1, figsize=(11, 5.2), sharex=True, gridspec_kw={"hspace": .05})
    p.plot(T, y, lw=.5, color="black"); m = np.abs(y).max() * 1.35 + 1e-6; p.set_ylim(-m, m); p.set_yticks([])
    q.specgram(y + 1e-7, NFFT=256, Fs=SR, noverlap=224, xextent=(T[0], T[-1]), cmap="magma"); q.set_ylabel("Hz")
    for k in (p, q):
        k.axvspan(*((-R, 0) if side == "in" else (0, R)), color="red", alpha=.22)
        k.axvline(0, color="red", lw=2)
    for wa, wb, w in words:
        if wb > t - R and wa < t + R:
            u, v = max(wa - t, -R), min(wb - t, R); p.axvspan(u, v, ymin=.88, color="tab:blue", alpha=.35); p.text((u + v) / 2, m * .87, w, ha="center", va="center", fontsize=11)
    p.set_title(title + "   (red = thrown away)", fontsize=11, loc="left"); q.set_xlabel("seconds from the cut"); q.set_xlim(-R, R)
    fig.savefig(path, dpi=90, bbox_inches="tight"); plt.close(fig)

if __name__ == "__main__":
    a = sys.argv[1:]; everything = "--all" in a; a = [v for v in a if v != "--all"]; pics = None
    if "--pics" in a: i = a.index("--pics"); pics = a[i + 1]; del a[i:i + 2]; os.makedirs(pics, exist_ok=True)
    if len(a) != 2: sys.exit(__doc__)
    date, what = a
    tl = os.path.join(clip_dir(date, what), "timeline.otio")
    segs = edges_from_timeline(tl) if os.path.exists(tl) else edges_from_ranges(what) if "-" in what and what[-1].isdigit() and ("," in what or ":" in what) else sys.exit(f"no {tl}")
    try: src = source(date)
    except SystemExit: src = os.path.join(work_dir(date), "audio.wav"); print("# no recording in raw/: reading audio.wav, which can sit up to 0.1 s off in places")
    cuts = []                                 # (piece, side, time in the recording, time in the clip)
    for k, (s, e, at) in enumerate(segs):
        for side, t in (("in", s), ("out", e)):
            other = segs[k - 1][1] if side == "in" and k else segs[k + 1][0] if side == "out" and k + 1 < len(segs) else None
            skip = (t - other if side == "in" else other - t) if other is not None else 9
            if -.002 < skip < (.034 if os.path.exists(tl) else .002): continue     # the sound runs straight on (a timeline starts pieces on the next real frame): not a cut
            cuts.append((k + 1, side, t, at + (0 if side == "in" else e - s)))
    def check(cut):
        x, c = load(src, cut[2]); lv = levels(x); v = judge(lv, c, cut[1])
        return x, c, v, words_at(date, cut[2]) if v != "ok" else [], quiet_near(lv, c, cut[2]) if v != "ok" else ""
    bad = 0
    with ThreadPoolExecutor(3) as pool:       # naming words loads two models: three at once is enough for a laptop
        for (k, side, t, ct), (x, c, v, w, near) in zip(cuts, pool.map(check, cuts)):
            print(f"{int(ct // 60)}:{ct % 60:05.2f}  piece {k:<2} {side:<3} {hms(t)}  {v:<6} {say(w, t, side) + near if v != 'ok' else ''}".rstrip(), flush=True)
            bad += v != "ok"
            if pics and (v != "ok" or everything):
                picture(x, c, t, side, w, f"piece {k} {side} at {ct:.2f} s in the clip, {hms(t)}: {v}", os.path.join(pics, f"{k:02d}-{side}.png"))
    print(f"{len(cuts)} cuts, {bad} to look at"); sys.exit(1 if bad else 0)
