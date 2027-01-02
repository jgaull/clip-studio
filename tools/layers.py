"""Editing a clip's timeline like an editor does: change one shot, and everything after it moves along.
Used through tools/timeline.py (trim, insert, remove, move, add-sound, add-picture, attach, detach, captions, sound, blur).

Everything that isn't V1 or A1 (added sounds on A2+, added pictures on V2+, captions) is ATTACHED to a shot:
metadata "attach" = {on: shot id, at: seconds from that shot's start, len: seconds} or {..., until: shot id or "end", until_at: seconds}.
A caption is attached to the words instead: on/src and until/until_src are times in the recording, so it stays with its line when a shot's start moves.
relayout() works out every position again from that, after every edit."""
import math, os, shutil, sys, uuid
import timeline as T
from timeline import otio, sec, md, NS, FPS, RT, secs, plain, track
O = otio.schema; TR = otio.opentime.TimeRange
CAPTIONS = "Captions"

is_clip = lambda c: isinstance(c, O.Clip)
is_gap = lambda c: isinstance(c, O.Gap)
is_x = lambda c: isinstance(c, O.Transition)
dur = lambda c: 0.0 if is_x(c) else sec(c.source_range.duration)
gap = lambda d: O.Gap(source_range=TR(RT(0), RT(d)))
def main_tracks(tl): return track(tl, "V1"), track(tl, "A1")
def side_tracks(tl): return [t for t in tl.tracks if t.name not in ("V1", "A1")]
def set_range(c, start, d): c.source_range = TR(RT(start), RT(d))

def shots(tl):
    """V1's shots in order: [{id, c, start, end}], giving each a lasting id the first time"""
    out, at, seen = [], 0.0, set()
    for c in main_tracks(tl)[0]:
        if is_x(c): sys.exit("a crossfade on V1: these edits can't move it")
        m = md(c)
        if not m.get("id") or m["id"] in seen: m["id"] = uuid.uuid4().hex[:8]
        seen.add(m["id"]); out.append(dict(id=m["id"], c=c, start=at, end=round(at + dur(c), 6))); at = out[-1]["end"]
    return out
def pick(S, n):
    try: n = int(n); assert 1 <= n <= len(S)
    except (ValueError, AssertionError): sys.exit(f"there is no shot {n}: this clip has shots 1-{len(S)}")
    return n - 1

# ---------------------------------------------------------------- what's attached to what
def sound_at(tl, lo, hi):
    """A1's clips over a stretch: [(start in the clip, end, start in the recording)]"""
    return [(p, p + d, sec(c.source_range.start_time)) for k, c, p, d, _, _ in T.items(track(tl, "A1")) if k == "clip" and p < hi - 1e-4 and p + d > lo + 1e-4]
def to_src(tl, s, t):
    P = sound_at(tl, s["start"], s["end"])
    if not P: return None
    p = min(P, key=lambda p: max(p[0] - t, t - p[1], 0)); return round(p[2] + t - p[0], 4)
def from_src(tl, s, x):
    """where a moment of the recording is in this shot, and whether it's still there"""
    P = sound_at(tl, s["start"], s["end"])
    if not P: return s["start"], False
    p = min(P, key=lambda p: max(p[2] - x, x - (p[2] + p[1] - p[0]), 0)); t = p[0] + x - p[2]
    return min(max(t, s["start"]), s["end"]), s["start"] - .12 < t < s["end"] + .12

def shot_at(S, t): return next((s for s in S if s["start"] - 1e-4 <= t < s["end"] - 1e-4), S[-1])
def guess(S, t, d):
    """Which shot an unattached sound or picture belongs to: the join it covers or leads into, or else the shot it starts in."""
    for s in S[1:]:
        if t < s["start"] - 1e-4 and t + d > s["start"] - .25 and s["start"] - t < 1: return s
    return shot_at(S, t)
def attach_all(tl):
    """Give everything on the side tracks an attachment, if it has none (an older timeline, or one written by a script)."""
    S, names = shots(tl), {}
    for t, c in [x for x in listing(tl) if x[0].kind != CAPTIONS]:       # every added thing needs its own name
        names[c.name] = k = names.get(c.name, 0) + 1
        if k > 1:
            while f"{c.name} {k}" in names: k += 1
            c.name = f"{c.name} {k}"; names[c.name] = 1
    for trk in side_tracks(tl):
        if any(is_x(c) for c in trk): sys.exit(f"{trk.name} has a crossfade: use fade_in / fade_out there, so its clips can move")
        for kind, c, p, d, _, _ in T.items(trk):
            if kind == "gap" or md(c).get("attach"): continue
            if trk.kind == CAPTIONS: md(c)["attach"] = words_of(tl, S, p, p + d)
            else:
                s = guess(S, p, d); md(c)["attach"] = {"on": s["id"], "at": round(p - s["start"], 4), "len": d, "src": sec(c.source_range.start_time)}
def words_of(tl, S, a, b):
    s, e = shot_at(S, a + .05), shot_at(S, max(a, b - .05)); return {"on": s["id"], "src": to_src(tl, s, a), "until": e["id"], "until_src": to_src(tl, e, b)}

def where(tl, S, c, caption):
    """(start, length, still there) from a clip's attachment"""
    a = plain(md(c)["attach"]); by = {s["id"]: s for s in S}
    if caption:
        (t, ok), (e, ok2) = from_src(tl, by[a["on"]], a["src"]), from_src(tl, by[a["until"]], a["until_src"])
        return t, e - t, (ok or ok2) and e - t > .15
    t = by[a["on"]]["start"] + a["at"]
    if "until" in a: d = (S[-1]["end"] if a["until"] == "end" else by[a["until"]]["start"]) + a.get("until_at", 0) - t
    else: d = a["len"]
    return t, d, d > .001

def overhang(S, t, d):
    """how far past its shot something ends"""
    return round(t + d - shot_at(S, t + 1e-3)["end"], 3)

def relayout(tl, before=None):
    """Put every attached thing where its shot is now. -> notes on anything that needs a look"""
    S, notes, total = shots(tl), [], shots(tl)[-1]["end"]
    for kind in (O.TrackKind.Audio, O.TrackKind.Video, CAPTIONS):
        trks = [t for t in side_tracks(tl) if t.kind == kind]; todo = []
        for trk in trks:
            for c in [c for c in trk if is_clip(c)]: todo.append((trk.name, c.deepcopy()))
            del trk[:]
        placed = []
        for name, c in todo:
            a = md(c)["attach"]; t, d, ok = where(tl, S, c, kind == CAPTIONS)
            if kind == CAPTIONS and ok and before is not None:
                new = round(d, 2); old = before.get(("caption", c.name), new)
                if old - new > .1: notes.append(f"{c.name!r} lost {old - new:.2f} s of its words: does the text still match?")
            if not ok: notes.append(f"{c.name!r} no longer fits (its words or its shot were cut away): removed"); continue
            if before and c.name in before and "until" not in a:
                old, new = before[c.name], overhang(S, t, d)
                if abs(new - old) > .03 and new > .03: notes.append(f"{c.name!r} now runs {new:.2f} s past the end of its shot (it was {old:+.2f} s): does it cover the next line?")
            if kind == O.TrackKind.Video: e = round((t + d) * FPS) / FPS; t = round(t * FPS) / FPS; d = e - t
            src = a.get("src", 0.0) if kind != CAPTIONS else 0.0
            if t < 0: src, d, t = src - t, d + t, 0.0
            if kind != O.TrackKind.Audio: d = min(d, total - t)
            if d <= .001: notes.append(f"{c.name!r} falls outside the clip: removed"); continue
            set_range(c, src, d); placed.append((t, d, name, c))
        ends = {t.name: 0.0 for t in trks}
        for t, d, name, c in sorted(placed, key=lambda p: p[0]):
            if kind == CAPTIONS and t < ends[name]:       # a caption gives way to the next one's start
                t, d = ends[name], d - (ends[name] - t)
                if d < .15: notes.append(f"{c.name!r} is covered by the caption before it: removed"); continue
                set_range(c, 0.0, d)
            if t < ends[name] - 1e-6:
                if kind == O.TrackKind.Video: sys.exit(f"{c.name!r} overlaps another picture on {name}: put it on a higher track")
                free = next((n for n, e in ends.items() if t >= e - 1e-6), None)       # sounds are added together, so any track will do
                name = free or f"A{1 + max(int(x.name[1:]) for x in tl.tracks if x.name[:1] == 'A' and x.name[1:].isdigit())}"; ends.setdefault(name, 0.0)
            trk = track(tl, name, kind)
            if t - ends[name] > 1e-6: trk.append(gap(t - ends[name]))
            trk.append(c); ends[name] = round(t + d, 6)
    for t in [t for t in side_tracks(tl) if not len(t)]: tl.tracks.remove(t)
    return notes

# ---------------------------------------------------------------- edits to V1 and A1
def blocks(tl):
    """V1 and A1 cut at every moment where both have an edge: [{v: [...], a: [...]}]. One shot each, unless a sound runs under several."""
    V, A = main_tracks(tl); edge, at = [], 0.0
    for c in V: at = round(at + dur(c), 6); edge.append(at)
    out, cur, at, vi, kids = [], [], 0.0, 0, [c for c in A if is_x(c) or dur(c) > 1e-6]
    def close(t):
        nonlocal cur, vi
        vs = []
        while vi < len(edge) and edge[vi] <= t + 1e-3: vs.append(V[vi]); vi += 1
        out.append(dict(v=vs, a=cur)); cur = []
    for i, c in enumerate(kids):
        cur.append(c); at = round(at + dur(c), 6)
        if any(abs(at - e) < 1e-3 for e in edge[vi:]) and not is_x(c) and not (i + 1 < len(kids) and is_x(kids[i + 1])) and i + 1 < len(kids): close(at)
    close(1e9); return out
def rebuild(tl, B):
    V, A = main_tracks(tl); v = [c.deepcopy() for b in B for c in b["v"]]; a = [c.deepcopy() for b in B for c in b["a"]]
    del V[:]; del A[:]
    for c in v: V.append(c)
    for c in a: A.append(c)
def block_of(B, sid): return next(i for i, b in enumerate(B) if any(md(c).get("id") == sid for c in b["v"]))

def respan(c, old, new):
    """a pan still ends where the shot ends"""
    m = md(c); sp = m.get("pan_span", old) + new - old; m["pan_span"] = round(sp, 6); cr = plain(m.get("crop", {}))
    for keys in [cr.get("x")] + [p["x"] for p in cr.get("stack", [])]:
        if keys: keys[-1][0] = round(sp, 6)
    if cr: m["crop"] = cr

def trim(tl, path, n, new_in=None, new_out=None):
    S = shots(tl); s = S[pick(S, n)]; B = blocks(tl); b = B[block_of(B, s["id"])]; vs, a = b["v"], b["a"]
    clips = [c for c in a if is_clip(c)]
    if not clips: sys.exit(f"shot {n} has no sound on A1")
    which = [md(c)["id"] for c in vs]
    if new_in is not None and which[0] != s["id"] or new_out is not None and which[-1] != s["id"]: sys.exit(f"shot {n} shares one piece of sound with its neighbours: trim the first one's start or the last one's end")
    first, last = clips[0], clips[-1]; old_v = sum(dur(c) for c in vs)
    tail = a.pop() if is_gap(a[-1]) else None; old_a = sum(map(dur, a)); extra = old_v - old_a; extra = extra if extra > 1 / FPS + .001 else 0
    head = 0
    if new_in is not None:
        v0, a0 = sec(vs[0].source_range.start_time), sec(first.source_range.start_time); sync = abs(v0 - a0) < .1
        fr = T.vframes(T.src_path(vs[0], path), new_in if sync else v0 + new_in - a0, 1)
        if not fr: sys.exit("no picture there")
        step = (fr[0] - v0) if sync else new_in - a0; head = round((fr[0] - v0) * FPS)
        if dur(first) - step < .05: sys.exit(f"that leaves nothing of shot {n}")
        set_range(first, a0 + step, dur(first) - step); set_range(vs[0], fr[0], dur(vs[0]))
    if new_out is not None:
        d = new_out - sec(last.source_range.start_time)
        if d < .05: sys.exit(f"that leaves nothing of shot {n}")
        set_range(last, sec(last.source_range.start_time), d)
    D = sum(map(dur, a)); nf = math.ceil((D + extra) * FPS - .03); fs = [round(dur(c) * FPS) for c in vs]
    new = [fs[0] - head, *fs[1:]] if len(fs) > 1 else fs[:]; new[-1] = nf - sum(new[:-1])
    if min(new) < 1: sys.exit("that removes a whole shot: use remove")
    for c, o, k in zip(vs, fs, new): c.source_range = TR(c.source_range.start_time, otio.opentime.RationalTime(k, FPS)); respan(c, o / FPS, k / FPS)
    if nf / FPS - D > 1e-7: a.append(gap(nf / FPS - D))
    rebuild(tl, B)

def insert(tl, path, after, ranges, crop):
    S = shots(tl); i = -1 if int(after) == 0 else block_of(B0 := blocks(tl), S[pick(S, after)]["id"])
    new = T.from_ranges(tl.metadata[NS]["stream"], tl.name, ranges, crop, path); shots(new); B = blocks(tl)
    B[i + 1:i + 1] = blocks(new); rebuild(tl, B)
def remove(tl, n):
    S = shots(tl); k = pick(S, n); sid = S[k]["id"]; B = blocks(tl); i = block_of(B, sid)
    if len(B[i]["v"]) > 1: sys.exit(f"shot {n} shares one piece of sound with its neighbours: trim instead")
    if len(S) == 1: sys.exit("that's the only shot")
    notes, nxt = [], S[k + 1]["id"] if k + 1 < len(S) else "end"
    for trk in side_tracks(tl):
        for c in [c for c in trk if is_clip(c)]:
            at = md(c)["attach"]
            if at["on"] == sid and not (trk.kind == CAPTIONS and at["until"] != sid): trk[list(trk).index(c)] = gap(dur(c)); notes.append(f"{c.name!r} was attached to shot {n}: removed with it")
            elif at["on"] == sid: at["on"] = at["until"]; at["src"] = 0.0
            elif at.get("until") == sid:
                if trk.kind == CAPTIONS: at["until"], at["until_src"] = at["on"], 1e9
                else: at["until"] = nxt
    del B[i]; rebuild(tl, B); return notes
def move(tl, n, after):
    S = shots(tl); B = blocks(tl); b = B[block_of(B, S[pick(S, n)]["id"])]; to = None if int(after) == 0 else B[block_of(B, S[pick(S, after)]["id"])]
    if b is to: sys.exit("it's already there")
    B.remove(b); B.insert(0 if to is None else B.index(to) + 1, b); rebuild(tl, B)

# ---------------------------------------------------------------- adding things
def listing(tl):
    return [(t, c) for t in side_tracks(tl) for c in t if is_clip(c)]
def find(tl, name):
    L = listing(tl); hit = [x for x in L if x[1].name == name] or [x for x in L if name.lower() in x[1].name.lower()]
    if len(hit) != 1: sys.exit(f"{len(hit)} things are called {name!r}: " + ", ".join(repr(c.name) for _, c in (hit or L)))
    return hit[0]
def anchor(S, on, at, until, until_at, length):
    a = {"on": S[pick(S, on)]["id"], "at": float(at)}
    if until: a.update(until="end" if until == "end" else S[pick(S, until)]["id"], until_at=float(until_at))
    elif length: a["len"] = secs(length)
    else: sys.exit("give --for <seconds> or --until <shot or end>")
    return a
def put(tl, name, kind, c):
    if any(x.name == c.name for _, x in listing(tl)): sys.exit(f"something is already called {c.name!r}: give it another --name")
    track(tl, name, kind).append(c); md(c)["attach"]["new"] = True
def ref(path, file, date, start, d):
    if file:
        full = file if os.path.isabs(file) else os.path.join(os.path.dirname(os.path.abspath(path)), file)
        if not os.path.exists(full): sys.exit(f"no {full}")
        return O.ExternalReference(target_url=T.urllib.parse.quote(os.path.relpath(full, os.path.dirname(os.path.abspath(path)))), available_range=TR(RT(0), RT(start + d)))
    return T.media_ref(T.source(date), os.path.dirname(os.path.abspath(path)))

def rect(v, what, W, H):
    try: r = [int(x) for x in v.split(",")]; assert len(r) == 4 and min(r) >= 0 and r[2] > 1 and r[3] > 1 and r[0] + r[2] <= W and r[1] + r[3] <= H
    except (ValueError, AssertionError): sys.exit(f"{what} is x,y,width,height inside {W}x{H}, got {v!r}")
    return r

STILL = (".png", ".jpg", ".jpeg")
def pieces(tl, path, a, b):
    """The added pictures showing between two moments of the clip, bottom first: what to draw, and over which frames of this shot"""
    out = []
    for trk in sorted((t for t in side_tracks(tl) if t.kind == O.TrackKind.Video), key=lambda t: int(t.name[1:])):
        for k, c, p, d, _, _ in T.items(trk):
            lo, hi = max(a, p), min(b, p + d)
            if k != "clip" or not c.enabled or hi - lo < .5 / FPS: continue
            m = plain(c.metadata[NS]); out.append(dict(m["picture"], name=c.name, src=T.src_path(c, path), t=round(sec(c.source_range.start_time) + lo - p, 6), into=lo - p,
                                                     f0=round((lo - a) * FPS), f1=round((hi - a) * FPS)))
    return out

def draw(P, V1, first_input):
    """(ffmpeg inputs, source files, filter from [base] to [v]) for a shot's added pictures"""
    inp, files, f, last = [], [], "[base]format=yuv444p[o0];", "o0"
    for j, p in enumerate(P):
        i = first_input + j; n = p["f1"] - p["f0"]; x, y, w, h = p["show"]; X, Y, W, H = p["put"]; src = p["src"]; files.append(src)
        if src.lower().endswith(STILL):
            inp += ["-loop", "1", "-framerate", "30", "-t", T.f6(n / FPS), "-i", src]; f += f"[{i}:v]format=yuva444p,"
        else:
            if p.get("same"): src, t = V1[0], V1[1] + p["f0"] / FPS; files[-1] = src
            else: t = p["t"]
            near = .017 if p["into"] > 1e-4 or p.get("same") and p["f0"] else 0
            fr = T.vframes(src, max(0, t - near), n / FPS + 1)
            if not fr: sys.exit(f"{p['name']!r}: no picture at {t}")
            s = fr[0] - T.EPS; pre = min(s, 3)
            inp += ["-ss", T.f6(s - pre), "-t", T.f6(n / FPS + pre + 2), "-i", src]
            f += (f"[{i}:v]trim=start={T.f6(pre)},setpts='if(eq(N,0),0,PREV_OUTPTS+max(1,round((PTS-PREV_INPTS)*TB*30))/(30*TB))',trim=end={T.f6((n - .5) / FPS)},format=yuv444p,")
        f += f"crop={w}:{h}:{x}:{y}:exact=1,scale={W}:{H}:flags=lanczos,setsar=1,"
        if p.get("lift"): lo, g = p["lift"]; f += f"lutyuv=y='if(lt(val,{lo}),val,min(235,{lo}+(val-{lo})*{g}))',"
        f += f"setpts=PTS+{p['f0']}/30/TB[l{j}];"; on = f"enable='between(n,{p['f0']},{p['f1'] - 1})'"
        if p.get("lighten"):       # bright text over a dark picture: whichever is brighter shows
            f += (f"[{last}]split[k{j}][u{j}];[u{j}]crop={W}:{H}:{X}:{Y}:exact=1,format=gbrp[c{j}];[l{j}]format=gbrp,tpad=start={p['f0']}:start_mode=clone:stop_mode=clone:stop=-1,setpts=N/30/TB[m{j}];"
                  f"[c{j}][m{j}]blend=all_mode=lighten:shortest=1,format=yuv444p[r{j}];[k{j}][r{j}]overlay={X}:{Y}:format=yuv444:{on}[o{j + 1}];")
        else: f += f"[{last}][l{j}]overlay={X}:{Y}:format=yuv444:eof_action=repeat:{on}[o{j + 1}];"
        last = f"o{j + 1}"
    return inp, files, f + f"[{last}]format=yuv420p,setsar=1"

# ---------------------------------------------------------------- captions
def captions_in(tl, lines):
    S, rows = shots(tl), []
    for l in lines:
        if not l.strip(): continue
        try: a, b, text = l.strip().split(" ", 2); rows.append((float(a), float(b), text))
        except ValueError: sys.exit(f"a caption is 'start end text', got {l.strip()!r}")
    for t in [t for t in side_tracks(tl) if t.kind == CAPTIONS]: tl.tracks.remove(t)
    trk = O.Track(name="C1", kind=CAPTIONS); tl.tracks.append(trk)
    for a, b, text in sorted(rows):
        c = O.Clip(name="caption: " + text, media_reference=O.MissingReference()); set_range(c, 0, b - a); at = words_of(tl, S, a, b)
        if at["src"] is None or at["until_src"] is None: sys.exit(f"no sound under the caption {text!r}")
        md(c).update(text=text, attach=at); trk.append(c)
    return len(rows)
def captions_out(tl):
    return [f"{p:.2f} {p + d:.2f} {c.metadata[NS]['text']}" for t in side_tracks(tl) if t.kind == CAPTIONS for k, c, p, d, _, _ in T.items(t) if k == "clip"]

# ---------------------------------------------------------------- the commands
COMMANDS = ("trim", "insert", "remove", "move", "add-sound", "add-picture", "attach", "detach", "captions", "sound", "blur", "grade")
def edit(cmd, a):
    o = lambda n, d=None, flag=False: T.opt(a, n, d, flag)
    path = a.pop(0) if a and not a[0].startswith("--") else sys.exit(T.__doc__); said = " ".join([cmd, *a]); tl = otio.adapters.read_from_file(path)
    if cmd == "captions" and not a: print("\n".join(captions_out(tl))); return
    attach_all(tl); S = shots(tl); was = S[-1]["end"]; before, notes = {}, []
    for k, t in ((k, t) for t in side_tracks(tl) for k in T.items(t)):
        if k[0] == "clip" and t.kind == CAPTIONS: before["caption", k[1].name] = round(k[3], 2)
        elif k[0] == "clip": before[k[1].name] = overhang(S, k[2], k[3])
    fades = lambda m: [m.update({k: float(v)}) for k, v in (("fade_in", o("--fade-in")), ("fade_out", o("--fade-out"))) if v is not None]
    if cmd == "trim":
        i, e = o("--in"), o("--out")
        if not (i or e): sys.exit("give --in and/or --out: the new start and end, in the recording's time")
        trim(tl, path, a[0], secs(i) if i else None, secs(e) if e else None)
    elif cmd == "insert": insert(tl, path, a[0], a[1], a[2])
    elif cmd == "remove": notes = remove(tl, a[0])
    elif cmd == "move": move(tl, a[0], a[1])
    elif cmd in ("add-sound", "add-picture"):
        att = anchor(S, o("--on"), o("--at", 0), o("--until"), o("--until-at", 0), o("--for")); name, file, start = o("--name"), o("--file"), o("--from"); same = o("--same", flag=True)
        if not name: sys.exit("give it a --name")
        if not (start or same or file): sys.exit("give --from <time in the recording or file>" + (", or --same for the shot's own picture" if cmd == "add-picture" else ""))
        att["src"] = secs(start or 0); c = O.Clip(name=name, media_reference=ref(path, file, tl.metadata[NS]["stream"], att["src"], 3600)); set_range(c, att["src"], 1); m = md(c); m["attach"] = att
        if cmd == "add-sound": m.update(gain=round(10 ** (float(o("--db", 0)) / 20), 4), zero_cross=False, fade_in=0, fade_out=0); fades(m); put(tl, "A2", O.TrackKind.Audio, c)
        else:
            show, into = rect(o("--show") or "", "--show", 1920 if not file else 99999, 1080 if not file else 99999), rect(o("--put") or "", "--put", 1080, 1920)
            if abs(show[2] / show[3] / (into[2] / into[3]) - 1) > .02: notes.append(f"{name!r} is stretched by {abs(show[2] / show[3] / (into[2] / into[3]) - 1) * 100:.0f}%")
            p = {"show": show, "put": into}; lift = o("--lift"); pw = o("--put-wide")
            if pw: p["put_wide"] = rect(pw, "--put-wide", 1920, 1080)      # only these show in a 16:9 render
            if same: p["same"] = True
            if lift: p["lift"] = [float(v) for v in lift.split(",")]
            if o("--lighten", flag=True): p["lighten"] = True
            m["picture"] = p; put(tl, o("--track", "V2"), O.TrackKind.Video, c)
    elif cmd == "attach":
        t, c = find(tl, a[0]); old = plain(md(c)["attach"]); u, l = o("--until"), o("--for"); on = o("--on")
        if t.kind == CAPTIONS: sys.exit("captions follow their words: change them with captions")
        new = anchor(S, on or next(i for i, s in enumerate(S, 1) if s["id"] == old["on"]), o("--at", old["at"]), u, o("--until-at", 0), l or str(old.get("len", dur(c)))); new["src"] = old["src"]; md(c)["attach"] = new
    elif cmd == "detach": t, c = find(tl, a[0]); t[list(t).index(c)] = gap(dur(c))
    elif cmd == "sound":
        s = S[pick(S, a[0])]; B = blocks(tl); db, file = o("--db"), o("--file"); fi, fo = o("--fade-in"), o("--fade-out")
        cl = [c for c in B[block_of(B, s["id"])]["a"] if is_clip(c)]
        for c in cl:
            if db is not None: md(c)["gain"] = round(10 ** (float(db) / 20), 4)
            if file: c.media_reference = ref(path, file, None, 0, sec(c.source_range.end_time_exclusive()))
        if fi is not None: md(cl[0])["fade_in"] = float(fi)
        if fo is not None: md(cl[-1])["fade_out"] = float(fo)
    elif cmd == "grade":
        if len(a) != 2 or any(x in a[1] for x in ";[]"): sys.exit('grade <file.otio> <shot> "<one ffmpeg filter chain>", or "" to take it off')
        m = md(S[pick(S, a[0])]["c"]); m.pop("grade", None)
        if a[1]: m["grade"] = a[1]
    elif cmd == "captions": print(f"{captions_in(tl, open(a[0]).read().splitlines())} captions, attached to their words")
    elif cmd == "blur":
        if len(a) != 2 or any(len(e.split(",")) != n for v, n in zip(a, (3, 5)) for e in v.strip(";").split(";")): sys.exit('a blur is "t,x,y;..." then "t0,t1,w,h,r;...", as in plateblur.py')
        tl.metadata[NS]["blurs"] = plain(tl.metadata[NS].get("blurs", [])) + [[a[0], a[1]]]
    for _, c in listing(tl): md(c)["attach"].pop("new", None)
    notes += relayout(tl, before); S = shots(tl)
    shutil.copy(path, os.path.splitext(path)[0] + ".prev.otio"); otio.adapters.write_to_file(tl, path, indent=1)
    with open(os.path.join(os.path.dirname(os.path.abspath(path)), "edit.txt"), "a") as f: f.write(f"[timeline] {said}\n")
    print(f"{cmd}: {len(S)} shots, {S[-1]['end']:.3f} s ({S[-1]['end'] - was:+.3f}); {len(listing(tl))} attached things follow their shots. Undo: timeline.prev.otio")
    for n in notes: print("LOOK  " + n)
