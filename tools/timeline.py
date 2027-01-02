#!/usr/bin/env python3
"""Clip timelines (OpenTimelineIO): convert, edit, render.

A clip's edit is one .otio file (its clip folder's timeline.otio): V1 picture, A1 dialogue, A2 and up
patches / room tone / music. Times are STREAM time (the recording's own clock, like make-select.sh ranges).
Spec: tools/README.md "Timelines (.otio)".

  tools/timeline.py from-ranges <date> <NN-slug> "<ranges>" "<crop>" [--out file.otio] [--legacy-rounding]
      make-select.sh ranges + crop string -> timeline (same frames, same sound as make-select.sh renders).
      Times are kept as written. --legacy-rounding rounds them as make-select.sh did before 2026-12-16 (6
      significant digits), to rebuild an old render exactly; check with a frame-map diff.
  tools/timeline.py crop <file.otio> "<x0>x1;x0>x1;...>"
      Sets each V1 clip's crop pan (one entry per V1 clip in order, the last repeats), as make-select.sh's crop.
      An entry can also be a ZOOM, one part of the picture blown up to fill the video (a face from a small camera box):
        "zoom 1500,578,282"   x,y,width of the part; its height follows (width x 16/9). x can pan: 1500>1540
      Or a STACK, parts of the picture one above the other (a game and the player's camera):
        "stack 900:1405,600,515|300,20,900"   panes top to bottom, each  height:x,y,width
      height is the pane's height in the 1080x1920 video (the last one takes what's left); x,y,width is the part of the
      1920x1080 source it shows. Its source height follows from those, so nothing is ever stretched. x can pan: 300>420.
  tools/timeline.py swap <file.otio> <cut_in> <cut_out> <with_in> <with_out> [--xfade 0.004]
                    [--gain 1] [--roomtone <from>] [--label text]
      Word swap on A1: cut cut_in..cut_out (stream time) out of the A1 clip that holds it and put
      with_in..with_out of the recording in its place, with S-curve crossfades centred on both joins. The line
      gets shorter (or longer) by the difference; the picture doesn't move. If shorter, the end of that
      picture clip is filled on A2 with room tone read from the recording at <from> (a quiet stretch).
  tools/timeline.py render <file.otio> <kind> [--wide] [--draft] [--out file.mp4] [--why "..."]
      Renders <kind>.mp4 + <kind>.map.tsv into the clip folder (or --out, map next to it) and logs it in
      edit.txt (not with --out). Vertical uses each V1 clip's crop pan; --wide ignores crops (16:9).
      Each shot is drawn on its own and kept, so a later render only draws the shots that changed (README, "Saved results").
      --draft: half size and quick, for judging the story. Never for the creator, and never for the technical check.
  tools/timeline.py show <file.otio>
      One line per item: track, record time, source range, crop, gain.

Changing a cut (layers.py). Everything after it moves along: added sounds, added pictures and captions. Shots are numbered from 1, as show prints them.
  trim <file.otio> <shot> [--in T] [--out T]     a new start and/or end, in the recording's time
  insert <file.otio> <after shot, 0 = first> "<ranges>" "<crop>"  |  remove <file.otio> <shot>  |  move <file.otio> <shot> <after shot>
  sound <file.otio> <shot> [--db N] [--fade-in S] [--fade-out S] [--file voice.flac]      the shot's own sound
  add-sound <file.otio> --name N --on <shot> [--at S] (--for S | --until <shot|end> [--until-at S]) [--from T] [--file F] [--db N] [--fade-in S] [--fade-out S]
  add-picture <file.otio> --name N --on <shot> [--at S] (--for S | --until ...) (--from T [--file F] | --same) --show x,y,w,h --put x,y,w,h
              [--put-wide x,y,w,h] [--track V3] [--lift floor,gain] [--lighten]
      --show is the part of the source, --put where it goes in the 1080x1920 video, --put-wide where in a 16:9 render (without it, 16:9 leaves it out). --same: the shot's own picture at that moment. --file can be a still.
      --lift brightens everything above a floor; --lighten keeps whichever is brighter (pale text over a dark box).
  attach <file.otio> "<name>" [--on shot] [--at S] [--for S | --until shot]  |  detach <file.otio> "<name>"
  captions <file.otio> <captions.txt>     puts captions on the timeline, each attached to its words; without a file, prints them as they are now
  grade <file.otio> <shot> "<filters>"    light and colour of one shot, an ffmpeg chain such as "lutyuv=y=val*1.1"; "" takes it off
  blur <file.otio> "<track>" "<boxes>"    a plateblur.py blur this clip needs, done by render-check.py --finish
"""
import os, sys, json, math, shutil, subprocess, tempfile, datetime, urllib.parse
from decimal import Decimal

HERE = os.path.dirname(os.path.abspath(__file__))
try:
    import opentimelineio as otio
    import numpy as np
except ImportError:  # system python: re-run with the venv that has opentimelineio + numpy
    py = os.path.join(HERE, ".venv-align", "bin", "python")
    os.execv(py, [py, os.path.abspath(__file__), *sys.argv[1:]])
sys.path.insert(0, HERE)
from _common import ROOT, clip_dir, source, hms
import _cache

NS = "bike_curious"     # our metadata namespace on every object (historic name; every saved timeline uses it, so keep it)
FPS = 30
SR = 48000
EPS = 0.0001            # make-select.sh: trim this far before a frame's time so rounding never drops it
EDGE_FADE = 0.003       # make-select.sh: backup fade from/to each zero crossing
ZC_WIN = 0.010          # make-select.sh / zerocross.py: zero-crossing search window
RT = lambda s: otio.opentime.RationalTime(round(s * FPS, 6), FPS)
def sec(rt): return round(rt.to_seconds(), 6)
def f6(x): return f"{x:.6f}"

# ---------------------------------------------------------------- source facts (as make-select.sh reads them)
_probe = {}
def probe(src):
    if src not in _probe:
        q = lambda *a: subprocess.run(["ffprobe", "-v", "error", *a, "-of", "csv=p=0", src],
                                      capture_output=True, text=True).stdout.split("\n")[0].strip().rstrip(",")
        foff = float(q("-show_entries", "format=start_time") or 0)
        tb = q("-select_streams", "v:0", "-show_entries", "stream=time_base")
        vstart = float(q("-select_streams", "v:0", "-show_entries", "stream=start_time") or 0)
        dur = float(q("-show_entries", "format=duration"))
        n, d = (int(x) for x in tb.split("/"))
        col = [q("-select_streams", "v:0", "-show_entries", f"stream={k}") or "unknown" for k in ("color_primaries", "color_transfer", "color_space")]
        _probe[src] = dict(foff=foff, tbn=n, tbd=d, vstart=vstart - foff, dur=dur, color=col)
    return _probe[src]

def vframes(src, t, span):
    """make-select.sh vframes(): real video frame times (file-relative) from the first at or after t (1 ms
    tolerance), covering about span s. Returns floats rounded like its printf %.6f."""
    p = probe(src); f = p["foff"]
    a = f + t - 2 if f + t > 2 else 0
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-read_intervals",
                          f"{a:.6f}%{f + t + span + 1:.6f}", "-show_entries", "packet=pts", "-of", "csv=p=0", src],
                         capture_output=True, text=True).stdout
    pts = sorted({int(x.split(",")[0]) for x in out.split() if x.split(",")[0].lstrip("-").isdigit()})
    xs = [x * p["tbn"] / p["tbd"] - f for x in pts]
    return [float(f6(x)) for x in xs if x >= t - 0.001]

def secs6g(x):
    """make-select.sh's secs() before 2026-12-16: awk printed with OFMT %.6g, so a time over 1000 s kept only 2
    decimals (2:15:47.128 -> 8147.13) and over 10000 s only 1. from-ranges --legacy-rounding uses it, to
    rebuild a clip rendered before the fix exactly as it was."""
    p = [float(v) for v in str(x).split(":")]
    v = p[0] * 3600 + p[1] * 60 + p[2] if len(p) == 3 else (p[0] * 60 + p[1] if len(p) == 2 else p[0])
    return v if v == int(v) else float(f"{v:.6g}")

def secs(x):
    p = [float(v) for v in str(x).split(":")]
    return round(p[0] * 3600 + p[1] * 60 + p[2] if len(p) == 3 else (p[0] * 60 + p[1] if len(p) == 2 else p[0]), 6)

def slots(frames, nf):
    """make-select.sh slot rule: each real frame takes the next 1/30 slot, a frame before a dropped-frame gap
    holds for the missing slots. Returns [(slot, frame_index_i, frame_time)] for slots 0..nf-1 and the
    first frame after them (where @+ continues)."""
    out, s, nxt = [], 0, None
    for i, t in enumerate(frames):
        if s >= nf: nxt = t; break
        k = int((frames[i + 1] - t) * 30 + 0.5) if i + 1 < len(frames) else 1
        k = max(k, 1)
        for _ in range(k):
            if s < nf: out.append((s, i, t)); s += 1
    if nxt is None:
        # first frame whose slot index reaches nf (same as make-select's VNEXT awk)
        s = 0
        for i in range(1, len(frames)):
            s += max(int((frames[i] - frames[i - 1]) * 30 + 0.5), 1)
            if s >= nf: nxt = frames[i]; break
    return out, nxt

# ---------------------------------------------------------------- timeline building blocks
def media_ref(src, otio_dir):
    p = probe(src)
    rel = os.path.relpath(src, otio_dir)
    return otio.schema.ExternalReference(
        target_url=urllib.parse.quote(rel),  # relative to the .otio's folder
        available_range=otio.opentime.TimeRange(RT(0), RT(p["dur"])))

def md(item):
    return item.metadata.setdefault(NS, {})

def new_timeline(name, date):
    tl = otio.schema.Timeline(name=name, global_start_time=RT(0))
    tl.metadata[NS] = {"format": 1, "stream": date, "fps": FPS,
                       "notes": "times are stream time (s * 30); see tools/README.md 'Timelines (.otio)'"}
    for nm, kind in (("V1", otio.schema.TrackKind.Video), ("A1", otio.schema.TrackKind.Audio)):
        tl.tracks.append(otio.schema.Track(name=nm, kind=kind))
    return tl

def track(tl, name, kind=None):
    for t in tl.tracks:
        if t.name == name: return t
    t = otio.schema.Track(name=name, kind=kind or otio.schema.TrackKind.Audio); tl.tracks.append(t); return t

def from_ranges(date, slug, ranges, crop, out=None, legacy=False):
    src = source(date)
    otio_dir = os.path.dirname(os.path.abspath(out)) if out else clip_dir(date, slug)
    tl = new_timeline(slug, date)
    tl.metadata[NS].update({"from_ranges": ranges, "from_crop": crop})
    if legacy: tl.metadata[NS]["legacy_rounding"] = True
    tsec = secs6g if legacy else secs
    V, A = track(tl, "V1"), track(tl, "A1")
    crops = crop.split(";") if crop != "wide" else []
    vnext = None
    for n, piece in enumerate(ranges.split(",")):
        vspec = None
        if "@" in piece: piece, vspec = piece.split("@")
        a, e = (tsec(x) for x in piece.split("-"))
        fl = vframes(src, a, e - a + 1)
        if not fl: sys.exit(f"no video frames at {a}")
        s = fl[0]
        d = float(Decimal(str(e)) - Decimal(f6(s)))            # bc scale=6: exact
        nf = int(d * 30); nf += 1 if nf < d * 30 - 0.001 else 0
        if vspec is None: vt, pfl = s, fl
        else:
            vt = vnext if vspec == "+" else tsec(vspec)
            if vt is None: sys.exit("@+ needs a piece before it")
            pfl = vframes(src, vt, d + 1); vt = pfl[0]
        _, vnext = slots(pfl, nf)
        label = f"{n + 1}: {hms(s)}-{hms(e)}" + (f" over {hms(vt)}" if vspec else "")
        vc = otio.schema.Clip(name=label, media_reference=media_ref(src, otio_dir),
                              source_range=otio.opentime.TimeRange(RT(vt), otio.opentime.RationalTime(nf, FPS)))
        md(vc)["pan_span"] = d   # make-select.sh pans reach x1 at the sound's length d, not the clip's whole frames
        if crops: set_crop(vc, crops[n] if n < len(crops) else crops[-1])
        V.append(vc)
        ac = otio.schema.Clip(name=label, media_reference=media_ref(src, otio_dir),
                              source_range=otio.opentime.TimeRange(RT(s), RT(d)))
        A.append(ac)
        pad = nf / FPS - d
        if pad > 1e-7: A.append(otio.schema.Gap(source_range=otio.opentime.TimeRange(RT(0), RT(pad))))
    return tl

OUT_W, OUT_H = 1080, 1920
def parse_stack(spec, span):
    """"stack H:x,y,w|...|x,y,w" -> panes [{"h": out height, "x": [[0,x0],[span,x1]], "y", "w", "sh": source height}]"""
    panes, left, who = [], OUT_H, "stack pane"
    if spec.strip().startswith("zoom"):
        rect = spec.strip()[len("zoom"):]
        if "|" in rect or ":" in rect: sys.exit(f"zoom takes one x,y,width, got {rect.strip()!r}")
        spec, who = "stack" + rect, "zoom, part"
    parts = spec.strip()[len("stack"):].split("|")
    for i, p in enumerate(parts):
        try:
            hs, rect = p.split(":") if ":" in p else ("", p)
            x, y, w = rect.split(",")
            x0, x1 = (float(v) for v in (x.split(">") * 2)[:2])
            y, w = int(y), int(w)
            h = int(hs) if hs.strip() else left if i == len(parts) - 1 else None
        except ValueError: sys.exit(f"{who} {i + 1}: expected height:x,y,width, got {p.strip()!r}")
        if h is None: sys.exit(f"{who} {i + 1}: only the last pane can leave out its height")
        if h < 2 or h % 2 or w < 2: sys.exit(f"{who} {i + 1}: the height must be even, and both sizes at least 2 (height {h}, width {w})")
        sh = round(w * h / OUT_W); left -= h
        if min(x0, x1) < 0 or max(x0, x1) + w > 1920 or y < 0 or y + sh > 1080:
            sys.exit(f"{who} {i + 1}: shows x {num(min(x0, x1))}-{num(max(x0, x1) + w)}, y {y}-{y + sh}, which is outside the 1920x1080 picture")
        panes.append({"h": h, "x": [[0.0, num(x0)], [span, num(x1)]], "y": y, "w": w, "sh": sh})
    if left: sys.exit(f"stack heights add up to {OUT_H - left}, not {OUT_H}")
    return panes

def stack_graph(panes, k):
    """the filter that turns one 16:9 clip into its stacked panes; same sub-pixel pan as a plain crop"""
    f = f"format=yuv444p,split={len(panes)}" + "".join(f"[s{k}_{j}]" for j in range(len(panes))) + ";"
    for j, p in enumerate(panes):
        (_, x0), (t1, x1) = p["x"]; w, sh, y = int(p["w"]), int(p["sh"]), int(p["y"])
        if x0 == x1 and float(x0) == int(x0): cut = f"crop={w}:{sh}:{int(x0)}:{y}"
        else:
            L = int(min(x0, x1)); ww = min(w + math.ceil(max(x0, x1)) - L + 2, 1920); L = min(L, 1920 - ww)
            dx = f"({num(x0)}-{L})+({num(x1)}-{num(x0)})*in/30/{f6(t1)}"
            cut = (f"crop={ww}:{sh}:{L}:{y},perspective=x0='{dx}':y0=0:x1='{dx}+{ww}':y1=0:x2='{dx}':y2=H:"
                   f"x3='{dx}+{ww}':y3=H:interpolation=cubic:eval=frame,crop={w}:{sh}:0:0")
        f += f"[s{k}_{j}]{cut},scale={OUT_W}:{int(p['h'])}:flags=lanczos,setsar=1[p{k}_{j}];"
    f += "".join(f"[p{k}_{j}]" for j in range(len(panes)))
    return f + (f"vstack=inputs={len(panes)}," if len(panes) > 1 else "") + "format=yuv420p,setsar=1"

def set_crop(vc, spec):
    """segment-relative pan, like keyframes on a clip in an editor: "x0>x1" puts x0 on the clip's first frame and
    reaches x1 at pan_span (make-select.sh's d) or else at the clip's end."""
    m = md(vc); span = m.get("pan_span", sec(vc.source_range.duration))
    if spec.strip().startswith("zoom"): m["crop"] = {"stack": parse_stack(spec, span)}; return    # drawn as a single pane
    if spec.strip().startswith("stack"): m["crop"] = {"stack": parse_stack(spec, span)}; return
    x0, x1 = (float(v) for v in (spec.split(">") * 2)[:2])   # "600" = "600>600", as in make-select.sh
    m["crop"] = {"x": [[0.0, num(x0)], [span, num(x1)]]}

def set_crops(otio_path, spec):
    tl = otio.adapters.read_from_file(otio_path)
    V = [c for c in track(tl, "V1") if isinstance(c, otio.schema.Clip)]
    fr = spec.split(";")
    for i, c in enumerate(V): set_crop(c, fr[i] if i < len(fr) else fr[-1])
    otio.adapters.write_to_file(tl, otio_path, indent=1)
    print(f"set crops on {len(V)} V1 clips" + (f" (last entry repeated for {len(V) - len(fr)})" if len(fr) < len(V) else ""))

def plain(v):
    """OTIO AnyDictionary / AnyVector -> dict / list"""
    if hasattr(v, "items"): return {k: plain(x) for k, x in v.items()}
    if isinstance(v, (str, bytes)): return v
    if hasattr(v, "__iter__"): return [plain(x) for x in v]
    return v

def num(x): return int(x) if float(x) == int(x) else x

# ---------------------------------------------------------------- reading a timeline back
def src_path(clip, otio_path):
    url = urllib.parse.unquote(clip.media_reference.target_url)
    if url.startswith("file://"): url = url[7:]
    return url if os.path.isabs(url) else os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(otio_path)), url))

def items(trk):
    """[(kind, obj, rec_start_s, rec_dur_s, head_ext_s, tail_ext_s)] with transition overlaps."""
    out, pos = [], 0.0
    ch = list(trk)
    for i, it in enumerate(ch):
        if isinstance(it, otio.schema.Transition): continue
        dur = sec(it.source_range.duration)
        prev = ch[i - 1] if i > 0 and isinstance(ch[i - 1], otio.schema.Transition) else None
        nxt = ch[i + 1] if i + 1 < len(ch) and isinstance(ch[i + 1], otio.schema.Transition) else None
        head = sec(prev.in_offset) if prev else 0.0
        tail = sec(nxt.out_offset) if nxt else 0.0
        out.append(("gap" if isinstance(it, otio.schema.Gap) else "clip", it, pos, dur, head, tail))
        pos = round(pos + dur, 6)
    return out

def pan_x(c, i, wide):
    """crop left edge on real frame i of V clip c, as make-select.sh: x0+(x1-x0)*i/30/d"""
    if wide or "crop" not in c.metadata.get(NS, {}): return -1.0
    if "stack" in c.metadata[NS]["crop"]: return -2.0
    k = c.metadata[NS]["crop"]["x"]
    (t0, x0), (t1, x1) = k[0], k[-1]
    if len(k) > 2:  # piecewise: find the segment holding t = i/30
        t = i / 30
        for (ta, xa), (tb, xb) in zip(k, k[1:]):
            if t <= tb or (tb, xb) == tuple(k[-1]): (t0, x0), (t1, x1) = (ta, xa), (tb, xb); break
        return x0 + (x1 - x0) * (i / 30 - t0) / (t1 - t0)
    return x0 + (x1 - x0) * i / 30 / t1 if t1 > 0 else x0

# ---------------------------------------------------------------- audio
def decode(src, start, dur, mono=False):
    """the recording's sound start..start+dur, decoded exactly as make-select.sh does (seek <=3 s early,
    trim in the filter). float32, stereo (or mono for the zero-crossing search like zerocross.py)."""
    pre = start if start < 3 else 3
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f6(start - pre), "-t", f6(dur + pre + 2), "-i", src, "-vn",
                          "-af", f"atrim=start={f6(pre)}:end={f6(pre + dur)},asetpts=PTS-STARTPTS",
                          "-ac", "1" if mono else "2", "-ar", str(SR), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    a = np.frombuffer(raw, dtype="<f4")
    return a if mono else a.reshape(-1, 2)

def zerocross(x):
    """zerocross.py: first crossing in the first 10 ms, last in the last 10 ms (sample indices)."""
    n, w = len(x), int(ZC_WIN * SR)
    def crossing(rng):
        for i in rng:
            if 0 < i < n and (x[i] == 0 or (x[i - 1] < 0) != (x[i] < 0)):
                return i if abs(x[i]) <= abs(x[i - 1]) else i - 1
        return None
    zi = crossing(range(1, min(w, n)))
    zo = crossing(range(n - 1, max(n - w, 1), -1))
    return (zi or 0) / SR, (zo / SR if zo is not None else n / SR)

def s_curve(n, up):
    """S-curve fade (sin^2 / cos^2, gains sum to 1), as the 2026-12-16 car->bike splice used."""
    g = np.sin(np.linspace(0, np.pi / 2, n)) ** 2
    return g if up else g[::-1]

ROOM = 0.080            # room tone read for a join; repeats if the hole is longer
HOLE = 0.080            # a longer gap between two A1 clips is meant (a pickup placeholder), so it stays silent
def room_tone(src, t):
    """The quietest 80 ms of the recording within 1 s of t: the background between words. Skips true silence
    (a muted or missing stretch), which would put the hole back."""
    a = max(0.0, t - 1); x = decode(src, a, t + 1 - a).astype(np.float64)
    n, hop = int(ROOM * SR), int(0.005 * SR)
    lv = [(float(np.mean(x[i:i + n] ** 2)), i) for i in range(0, len(x) - n + 1, hop)]
    lv = [v for v in lv if v[0] > 1e-8] or lv
    if not lv: return np.zeros((n, 2))
    i = min(lv)[1]; return x[i:i + n]

def runs_on(a, b, hole):
    """b's sound carries straight on from a's (only the picture was cut): the time between their starts is the same
    in the recording and in the clip, within the retiming's few ms."""
    return (a.media_reference.target_url == b.media_reference.target_url
            and -0.002 < sec(b.source_range.start_time) - sec(a.source_range.end_time_exclusive()) < 0.034
            and abs(sec(b.source_range.start_time) - sec(a.source_range.end_time_exclusive()) - hole) < 0.012)

def clip_audio(c, otio_path, head, tail, more=0.0):
    """(sound, envelope): the envelope is the edge fades alone, so mix() knows what a join left silent"""
    src = src_path(c, otio_path); m = c.metadata.get(NS, {})
    s, d = sec(c.source_range.start_time), sec(c.source_range.duration) + more
    start, dur = s - head - EPS, d + head + tail
    x = decode(src, start, dur).astype(np.float64)
    n = len(x)
    g = np.ones(n)
    zc = m.get("zero_cross", True)
    if zc and (head == 0 or tail == 0):
        # make-select.sh joins: silence outside the zero crossings, 3 ms linear fade from/to them
        zi, zo = zerocross(decode(src, start, dur, mono=True))
        fo = zo - EDGE_FADE
        if not fo > zi: zi, fo = 0.0, dur - EDGE_FADE
        t = np.arange(n) / SR
        if head == 0: g *= np.clip((t - zi) / EDGE_FADE, 0, 1)
        if tail == 0: g *= np.clip((fo + EDGE_FADE - t) / EDGE_FADE, 0, 1)
    if head > 0: k = int(round(head * 2 * SR)); g[:k] *= s_curve(k, True)       # centred crossfade
    if tail > 0: k = int(round(tail * 2 * SR)); g[n - k:] *= s_curve(k, False)
    fi, fo2 = m.get("fade_in", 0), m.get("fade_out", 0)
    if fi: k = int(round(fi * SR)); g[:k] *= s_curve(k, True)
    if fo2: k = int(round(fo2 * SR)); g[n - k:] *= s_curve(k, False)
    return x * (g * m.get("gain", 1.0))[:, None], g

def side_by_side(f, jobs):
    """f(*job) for each job, several at once, answers in order (each is a small ffmpeg read)"""
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(6) as pool: return list(pool.map(lambda j: f(*j), jobs))

def mix(tl, otio_path, total_s):
    N = int(round(total_s * SR))
    out = np.zeros((N, 2))
    for trk in tl.tracks:
        if trk.kind != otio.schema.TrackKind.Audio or not trk.enabled: continue
        its = [v for v in items(trk) if v[0] == "clip" and v[1].enabled]
        ext = [[v[4], v[5], 0.0] for v in its]         # head and tail crossfades, sound run on past the end
        joins = []                              # A1 joins to fill with room tone
        for k, (p, q) in enumerate(zip(its, its[1:])) if trk.name == "A1" else []:
            hole = round(q[2] - (p[2] + p[3]), 6)
            if p[5] or q[4] or hole > HOLE: continue          # crossfaded, or a real gap
            if p[1].metadata.get(NS, {}).get("fade_out") or q[1].metadata.get(NS, {}).get("fade_in"): continue
            if runs_on(p[1], q[1], hole): ext[k][1:], ext[k + 1][0] = [0.002, hole], 0.002     # keep the real sound, 4 ms crossfade
            else: joins.append((k, p[2] + p[3], q[2]))
        env = np.zeros(N) if joins else None
        sounds = side_by_side(clip_audio, [(v[1], otio_path, *e) for v, e in zip(its, ext)])
        for (_, it, pos, dur, _, _), (head, tail, more), (a, g) in zip(its, ext, sounds):
            i0 = int(round((pos - head) * SR)); want = int(round((pos + dur + more + tail) * SR)) - i0
            a = a[:want] if len(a) >= want else np.vstack([a, np.zeros((want - len(a), 2))])
            g = g[:want] if len(g) >= want else np.concatenate([g, np.zeros(want - len(g))])
            lo, hi = max(i0, 0), min(i0 + want, N)
            if hi > lo:
                out[lo:hi] += a[lo - i0:hi - i0]
                if env is not None: env[lo:hi] += g[lo - i0:hi - i0]
        tones = side_by_side(room_tone, [(src_path(c, otio_path), t) for k, _, _ in joins for c, t in
                                         ((its[k][1], sec(its[k][1].source_range.end_time_exclusive())), (its[k + 1][1], sec(its[k + 1][1].source_range.start_time)))])
        for j, (k, end, start) in enumerate(joins):
            # the zero-crossing trims and the whole-frame padding leave 5-80 ms of dead silence here, heard as a
            # hitch over any background: fill exactly what they removed, going from one side's room tone to the other's
            w = ZC_WIN + EDGE_FADE
            lo, hi = max(int(round((end - w) * SR)), 0), min(int(round((start + w) * SR)), N)
            p, q = its[k][1], its[k + 1][1]
            ta = tones[2 * j] * p.metadata.get(NS, {}).get("gain", 1.0)
            tb = tones[2 * j + 1] * q.metadata.get(NS, {}).get("gain", 1.0)
            n = hi - lo; up = np.linspace(0, np.pi / 2, n)[:, None]
            tone = np.resize(ta, (n, 2)) * np.cos(up) + np.resize(tb, (n, 2)) * np.sin(up)
            out[lo:hi] += tone * np.clip(1 - env[lo:hi], 0, 1)[:, None]
    return out

# ---------------------------------------------------------------- render
_checked = set()
def check_source(src):
    if src in _checked: return
    r = subprocess.run([os.path.join(HERE, "source-check.py"), src], capture_output=True, text=True)
    if r.returncode: sys.exit(r.stderr.strip())
    _checked.add(src)

X264 = ["-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p", "-profile:v", "high", "-r", "30"]
X264_DRAFT = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "27", "-pix_fmt", "yuv420p", "-r", "30"]
SHOTS_KEPT = 8 << 30        # bytes of finished shots to keep

def draw_shots(shots, draft):
    """Each shot as its own little video, from the saved ones where nothing about it changed. -> files, how many were drawn"""
    from concurrent.futures import ThreadPoolExecutor
    enc = X264_DRAFT if draft else X264; todo, files = {}, []
    for srcs, inp, vf in shots:
        k = _cache.key("shot 2", [_cache.file_id(x) for x in srcs], inp, vf, enc); f = _cache.where("shots", k, ".mp4"); files.append(f)
        if os.path.exists(f) and not _cache.OFF: os.utime(f)
        else: todo[f] = (inp, vf)
    os.makedirs(os.path.join(_cache.HOME, "shots"), exist_ok=True)
    def draw(job):
        f, (inp, vf) = job; tmp = f"{f[:-4]}.{os.getpid()}.part.mp4"
        try:
            subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", *inp, "-filter_complex", vf, "-map", "[v]", "-an", *enc, tmp], check=True)
            os.replace(tmp, f)
        finally:
            if os.path.exists(tmp): os.remove(tmp)
    with ThreadPoolExecutor(3) as pool: list(pool.map(draw, todo.items()))      # three at once fills a 10-core Mac
    return files, len(todo)

def even_frames(file, n):
    """Is every frame there, exactly 1/30 s apart?"""
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts_time", "-of", "csv=p=0", file], capture_output=True, text=True).stdout
    t = sorted(float(x.strip(",")) for x in r.split() if x.strip(",") not in ("", "N/A"))
    return len(t) == n and all(abs(x - i / FPS) < .0001 for i, x in enumerate(t))

def same_stream(files):
    """Shots can only be joined without re-encoding if their video headers match (colour tags can differ for a black gap)."""
    from concurrent.futures import ThreadPoolExecutor
    one = lambda f: subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_data_hash", "sha256", "-show_entries", "stream=extradata_hash",
                                    "-of", "csv=p=0", f], capture_output=True, text=True, check=True).stdout.strip()
    with ThreadPoolExecutor(6) as pool: return len(set(pool.map(one, set(files)))) == 1

def render(otio_path, kind, wide=False, out=None, why="", draft=False):
    if draft and not out: sys.exit("--draft needs --out: a draft never goes in the clip folder")
    tl = otio.adapters.read_from_file(otio_path)
    V = next(t for t in tl.tracks if t.kind == otio.schema.TrackKind.Video)
    clipdir = os.path.dirname(os.path.abspath(otio_path))
    file = out or os.path.join(clipdir, f"{kind}.mp4")
    mapf = os.path.splitext(file)[0] + ".map.tsv"
    import layers; added = []
    shots, rows, gf, n, stacks = [], [], 0, 0, []            # shots: (source files, ffmpeg inputs, filter)
    half = ",scale=iw/2:ih/2" if draft else ""
    shown = [(src_path(c, otio_path), sec(c.source_range.start_time), int(round(dur * FPS)) / FPS + 1) for typ, c, _, dur, _, _ in items(V) if typ != "gap" and c.enabled]
    if not shown: sys.exit("nothing on V1 to draw")
    for src in {x[0] for x in shown}: check_source(src); probe(src)
    frame_times = dict(zip(shown, side_by_side(vframes, shown)))
    tags = dict(zip(("color_primaries", "color_trc", "colorspace"), probe(shown[0][0])["color"]))      # some filters drop these, and shots only join if they agree
    half += ",setparams=" + ":".join(f"{k}={v}" for k, v in tags.items())
    for k, (typ, c, pos, dur, _, _) in enumerate(items(V)):
        nf = int(round(dur * FPS))
        if typ == "gap" or not c.enabled:
            shots.append(([], ["-f", "lavfi", "-t", f6(nf / FPS), "-i", f"color=black:s={'1920x1080' if wide else '1080x1920'}:r=30"],
                          f"[0:v]trim=end_frame={nf},setpts=N/(30*TB),setsar=1{half}[v]"))
            rows += [(gf + j, -1, -1.0, -1.0) for j in range(nf)]
            gf += nf; continue
        n += 1
        src = src_path(c, otio_path); check_source(src)
        vs = sec(c.source_range.start_time)
        pfl = frame_times[src, vs, nf / FPS + 1]
        if not pfl or abs(pfl[0] - vs) > 0.001: sys.exit(f"V1 clip {n}: {vs} is not a frame time (first frame {pfl[:1]})")
        vsx = vs - EPS; vpre = vsx if vsx < 3 else 3
        inp = ["-ss", f6(vsx - vpre), "-t", f6(nf / FPS + vpre + 2), "-i", src]
        cm = c.metadata.get(NS, {}).get("crop")
        if wide: vf = "scale=1920:1080,setsar=1"
        else:
            if not cm: sys.exit(f"V1 clip {n} has no crop; render --wide or add one")
        if not wide and "stack" in cm:
            panes = plain(cm["stack"]); vf = stack_graph(panes, 0); stacks.append((n, panes))
        elif not wide:
            ks = cm["x"]
            for _, x in ks:
                if not 0 <= x <= 1312: sys.exit(f"crop x {x} out of range 0-1312")
            (t0, x0), (t1, x1) = ks[0], ks[-1]
            if len(ks) > 2: sys.exit("multi-keyframe crops: render support not written yet (two keys per clip)")
            if x0 == x1 and float(x0) == int(x0):
                vf = f"crop=608:1080:{int(x0)}:0,scale=1080:1920:flags=lanczos,setsar=1"
            else:
                L = int(min(x0, x1)); c_ = math.ceil(max(x0, x1)); ww = 608 + c_ - L + 2; ww += ww % 2
                if L + ww > 1920: L = 1920 - ww
                dx = f"({num(x0)}-{L})+({num(x1)}-{num(x0)})*in/30/{f6(t1)}"
                vf = (f"crop={ww}:1080:{L}:0,format=yuv444p,perspective=x0='{dx}':y0=0:x1='{dx}+{ww}':y1=0:"
                      f"x2='{dx}':y2=H:x3='{dx}+{ww}':y3=H:interpolation=cubic:eval=frame,crop=608:1080:0:0,"
                      f"scale=1080:1920:flags=lanczos,format=yuv420p,setsar=1")
        if c.metadata.get(NS, {}).get("grade"): vf += ",format=yuv444p," + c.metadata[NS]["grade"] + ",format=yuv420p"      # before captions and added pictures
        graph = f"[0:v]trim=start={f6(vpre)},setpts='if(eq(N,0),0,PREV_OUTPTS+max(1,round((PTS-PREV_INPTS)*TB*30))/(30*TB))',trim=end={f6((nf - 0.5) / 30)},{vf}"
        over = layers.pieces(tl, otio_path, gf / FPS, (gf + nf) / FPS)          # pictures added on V2 and up
        if wide: over = [dict(p, put=p["put_wide"]) for p in over if p.get("put_wide")]      # 16:9 shows only the ones given a place there
        if over:
            more, files, top = layers.draw(over, (src, vs), 1)
            shots.append(([src, *files], inp + more, f"{graph}[base];{top}{half}[v]"))
            added += [(gf + p["f0"], gf + p["f1"] - 1, p["name"]) for p in over]
        else: shots.append(([src], inp, f"{graph}{half}[v]"))
        sl, _ = slots(pfl, nf)
        if len(sl) < nf: print(f"  note: V1 clip {n} runs past the end of the video", file=sys.stderr)
        for s, i, t in sl:
            rows.append((gf + s, n, t, pan_x(c, i, wide)))
        gf += nf
    total = gf / FPS
    tmp = tempfile.mkdtemp(prefix="clip-tl-")
    wav = os.path.join(tmp, "mix.wav")
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(1) as pool:                      # the sound is mixed while the shots are drawn
        sound = pool.submit(lambda: write_wav(wav, mix(tl, otio_path, total)))
        files, drawn = draw_shots(shots, draft); sound.result()
    lst = os.path.join(tmp, "shots.txt")
    with open(lst, "w") as f: f.writelines(f"file '{x}'\n" for x in files)
    done = os.path.join(tmp, "done.mp4")
    subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-i", wav, "-map", "0:v", "-map", "1:a",
                    *(["-c:v", "copy", "-bsf:v", "setts=pts=round(PTS*TB*30)/(30*TB):dts=round(DTS*TB*30)/(30*TB)"] if same_stream(files) else X264_DRAFT if draft else X264), "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", done], check=True)
    if not even_frames(done, gf): sys.exit("the shots didn't join into even frames; nothing written. Try again with CLIP_NO_CACHE=1")
    shutil.move(done, file); shutil.rmtree(tmp); _cache.trim("shots", SHOTS_KEPT)
    with open(mapf, "w") as f:
        f.write("# frame\trender_t\tsegment\tsource_t (picture, stream time in s)\tcrop_x (-1 = wide)\n")
        for sn, panes in stacks: f.write(f"# stack\t{sn}\t{json.dumps(panes)}\n")    # crop_x is -2 on these segments
        for p0, p1, name in added: f.write(f"# layer\t{p0}\t{p1}\t{name}\n")       # frames an added picture covers
        for fr, seg, t, x in rows: f.write(f"{fr}\t{fr / 30:.6f}\t{seg}\t{t:.6f}\t{x:.3f}\n")
    if not out:
        with open(os.path.join(clipdir, "edit.txt"), "a") as f:
            f.write(f"[{kind}] {os.path.basename(file)}  {datetime.datetime.now():%Y-%m-%d %H:%M}\n"
                    f"timeline: {os.path.basename(otio_path)} ({'16:9' if wide else 'vertical'}, {gf} frames, {total:.3f}s)\n"
                    f"why: {why}\n\n")
    print(f"wrote {file} ({gf} frames, {total:.3f}s) and {os.path.basename(mapf)}; drew {drawn} of {len(shots)} shots" + (", the rest were unchanged" if drawn < len(shots) else ""))

def write_wav(path, a):
    # float32 WAV through ffmpeg (stdlib wave is int only)
    raw = a.astype("<f4").tobytes()
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-",
                    "-c:a", "pcm_f32le", path], input=raw, check=True)

# ---------------------------------------------------------------- swap (word replacement on A1)
def swap(otio_path, cut_in, cut_out, w_in, w_out, xfade=0.004, gain=1.0, roomtone=None, label="swap"):
    tl = otio.adapters.read_from_file(otio_path)
    A = track(tl, "A1"); h = xfade / 2
    hit = None
    for kind, c, pos, dur, head, tail in items(A):
        if kind != "clip": continue
        s = sec(c.source_range.start_time)
        if s < cut_in and cut_out < s + dur: hit = (c, pos, dur, s); break
    if not hit: sys.exit("no A1 clip holds that cut (it must be inside one clip)")
    c, pos, dur, s = hit
    i = list(A).index(c)
    ref = c.media_reference
    left = c.deepcopy(); left.source_range = otio.opentime.TimeRange(RT(s), RT(cut_in - s))
    right = c.deepcopy(); right.source_range = otio.opentime.TimeRange(RT(cut_out), RT(s + dur - cut_out))
    mid = otio.schema.Clip(name=label, media_reference=ref.deepcopy(),
                           source_range=otio.opentime.TimeRange(RT(w_in), RT(w_out - w_in)))
    md(mid)["gain"] = gain
    mk = lambda: otio.schema.Transition(name="S-curve crossfade", transition_type=otio.schema.TransitionTypes.SMPTE_Dissolve,
                                        in_offset=RT(h), out_offset=RT(h), metadata={NS: {"curve": "sin2"}})
    del A[i]
    for j, it in enumerate([left, mk(), mid, mk(), right]): A.insert(i + j, it)
    short = round((cut_out - cut_in) - (w_out - w_in), 6)
    # keep the track's length: the following gap (or a new one) takes up the change
    nxt = A[i + 5] if i + 5 < len(A) else None
    if isinstance(nxt, otio.schema.Gap):
        nxt.source_range = otio.opentime.TimeRange(RT(0), RT(sec(nxt.source_range.duration) + short))
    elif short:
        A.insert(i + 5, otio.schema.Gap(source_range=otio.opentime.TimeRange(RT(0), RT(short))))
    if roomtone is not None and short > 0:
        # room tone under the now-silent end of the picture clip: on A2, so it can overlap anything on A1
        V = track(tl, "V1"); vend = None
        for kind, vc, vpos, vdur, _, _ in items(V):
            if vpos <= pos + 1e-6 < vpos + vdur: vend = round(vpos + vdur, 6)
        A2 = track(tl, "A2"); end2 = sum(sec(x.source_range.duration) for x in A2 if not isinstance(x, otio.schema.Transition))
        rlen = round(short + xfade, 6); start = round(vend - rlen, 6)
        if start < end2: sys.exit("A2 is busy there")
        if start > end2: A2.append(otio.schema.Gap(source_range=otio.opentime.TimeRange(RT(0), RT(start - end2))))
        rt = otio.schema.Clip(name="room tone", media_reference=ref.deepcopy(),
                              source_range=otio.opentime.TimeRange(RT(roomtone), RT(rlen)))
        md(rt).update({"fade_in": xfade, "zero_cross": False})
        A2.append(rt)
    otio.adapters.write_to_file(tl, otio_path, indent=1)
    print(f"swapped {cut_in}-{cut_out} for {w_in}-{w_out} on A1 (line {short * 1000:.0f} ms shorter)"
          + (f", room tone {rlen:.3f}s on A2 from {roomtone}" if roomtone is not None and short > 0 else ""))

# ---------------------------------------------------------------- show
def show(otio_path):
    tl = otio.adapters.read_from_file(otio_path)
    for trk in tl.tracks:
        k = 0
        for kind, it, pos, dur, head, tail in items(trk):
            if kind == "gap": print(f"{trk.name}  {pos:9.4f}  gap {dur:.4f}"); continue
            s = sec(it.source_range.start_time); m = it.metadata.get(NS, {})
            extra = " ".join(f"{k}={json.dumps(plain(v))}" for k, v in m.items())
            x = f" xfade-in {head*2*1000:.0f}ms" if head else ""
            x += f" xfade-out {tail*2*1000:.0f}ms" if tail else ""
            k += trk.name == "V1"
            print(f"{trk.name}  {pos:9.4f}  {f'shot {k}  ' if trk.name == 'V1' else repr(it.name) + '  ' if trk.name != 'A1' else ''}{hms(s)} ({s:.6f}) +{dur:.6f}{x}  {extra}")

# ---------------------------------------------------------------- CLI
def opt(args, name, default=None, flag=False):
    if name in args:
        i = args.index(name)
        if flag: args.pop(i); return True
        v = args[i + 1]; del args[i:i + 2]; return v
    return False if flag else default

def main():
    a = sys.argv[1:]
    if not a: sys.exit(__doc__)
    cmd = a.pop(0)
    if cmd == "from-ranges":
        fresh = opt(a, "--start-over", flag=True); out = opt(a, "--out"); legacy = opt(a, "--legacy-rounding", flag=True); date, slug, ranges, crop = a
        tl = from_ranges(date, slug, ranges, crop, out, legacy)
        out = out or os.path.join(clip_dir(date, slug), "timeline.otio")
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        old = otio.adapters.read_from_file(out) if os.path.exists(out) and not fresh else None      # keep hold of it: its tracks go empty once it's let go
        if old and any(t.name not in ("V1", "A1") and len(t) for t in old.tracks):
            sys.exit("this timeline has sounds, pictures or captions attached, and from-ranges would throw them away.\nChange it with trim / insert / remove / move instead (or --start-over if you mean it)")
        otio.adapters.write_to_file(tl, out, indent=1); print(f"wrote {out}")
    elif cmd == "swap":
        xf = float(opt(a, "--xfade", 0.004)); g = float(opt(a, "--gain", 1.0)); rt = opt(a, "--roomtone")
        lab = opt(a, "--label", "swap")
        f, ci, co, wi, wo = a
        swap(f, secs(ci), secs(co), secs(wi), secs(wo), xf, g, secs(rt) if rt else None, lab)
    elif cmd == "render":
        wide = opt(a, "--wide", flag=True); out = opt(a, "--out"); why = opt(a, "--why", ""); draft = opt(a, "--draft", flag=True)
        render(a[0], a[1], wide, out, why, draft)
    elif cmd == "crop": set_crops(a[0], a[1])
    elif cmd == "show": show(a[0])
    else:
        import layers
        if cmd not in layers.COMMANDS: sys.exit(__doc__)
        layers.edit(cmd, a)

if __name__ == "__main__":
    sys.modules["timeline"] = sys.modules["__main__"]      # layers.py imports this file: one copy, not two
    main()
