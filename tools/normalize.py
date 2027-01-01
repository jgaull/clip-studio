#!/usr/bin/env python3
"""Make any recording fit the cutting tools: 1920x1080, H.264, about 30 fps, a plain .mp4 that seeks to the exact frame.
Usage: tools/normalize.py <recording> [--check]     --check only says what it would do

Reads every frame's timestamp (never the header's frame rate), then does the least that works:
  nothing  the file is already fine. Re-encoding would only lose quality.
  rewrap   good picture in an awkward container (.ts, .mkv, a fragmented download): copied losslessly.
  convert  wrong frame rate, size, codec, or uneven frame timing: re-encoded once, at high quality.
The result takes the recording's place as <name>.mp4; what it replaced moves to work/original/ (beside raw/), and the
ingest scripts then put it in the Trash. Before that, the result is checked: frame timing, length, sync, and the picture at 24 moments. Run it BEFORE
audio.wav and the transcript are made: they must come from the file the cuts come from.
Stops, changing nothing, for: a clock that jumps backwards (joined recordings), vertical video, odd shapes."""
import json, os, shutil, subprocess, sys
from concurrent.futures import ThreadPoolExecutor

SEAM, KEYS = 1.0, 6.0   # s: a backwards jump bigger than this is a seam; keyframes further apart than this make seeking crawl
def run(*a): return subprocess.run(a, capture_output=True, text=True)
def probe(f):
    r = run("ffprobe", "-v", "error", "-show_entries", "format=format_name,duration,start_time:stream=index,codec_type,codec_name,pix_fmt,"
            "width,height,field_order,color_transfer,start_time:stream_side_data=rotation", "-of", "json", f)
    try: j = json.loads(r.stdout); v = next(s for s in j["streams"] if s["codec_type"] == "video")
    except (ValueError, KeyError, StopIteration): sys.exit(f"can't read a video stream in {f}: {r.stderr.strip()}")
    return j["format"], v, next((s for s in j["streams"] if s["codec_type"] == "audio"), None)
def frames(f):
    """(sorted frame times, seams, longest gap between keyframes), from every video packet"""
    p = subprocess.Popen(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts_time,dts_time,flags",
                          "-of", "csv=p=0", f], stdout=subprocess.PIPE, text=True)
    T, K, seams, last = [], [], [], None
    for line in p.stdout:
        c = line.strip().split(",")
        if len(c) < 3: continue
        if c[1] != "N/A":
            d = float(c[1])
            if last is not None and d < last - SEAM: seams.append((last, d))
            last = d
        if c[0] == "N/A": continue
        T.append(float(c[0]))
        if "K" in c[2]: K.append(T[-1])
    if p.wait() or len(T) < 2: sys.exit(f"can't read the frames of {f}")
    T.sort(); K.sort()
    return T, seams, max([b - a for a, b in zip(K, K[1:])] + [T[-1] - K[-1]]) if K else 1e9
def fragmented(f):
    """a fragmented mp4 has 'moof' boxes instead of one index"""
    size, pos = os.path.getsize(f), 0
    with open(f, "rb") as h:
        for _ in range(64):
            h.seek(pos); b = h.read(16)
            if len(b) < 8: return False
            n, kind = int.from_bytes(b[:4], "big"), b[4:8]
            if kind == b"moof": return True
            if n == 1: n = int.from_bytes(b[8:16], "big")
            if n < 8 or pos + n >= size: return False
            pos += n
    return False
def plan(f):
    fmt, v, a = probe(f); T, seams, key = frames(f)
    if seams: sys.exit(f"STOP: the clock jumps backwards {len(seams)} time(s), first {seams[0][0]:.1f} -> {seams[0][1]:.1f} s: several encoder runs in one file. Use the .ts ingest scripts, or tools/runs.py (clips-media step 2a).")
    w, h = v["width"], v["height"]
    rot = next((abs(int(x["rotation"])) % 180 for x in v.get("side_data_list", []) if "rotation" in x), 0)
    if rot: w, h = h, w
    if h > w: sys.exit(f"STOP: vertical video ({w}x{h}). The cutting tools need landscape; a path for vertical footage isn't built (README, Source format).")
    if abs(w / h - 16 / 9) > 0.02: sys.exit(f"STOP: {w}x{h} isn't 16:9. Decide with the creator whether to crop or add bars, and convert it by hand.")
    steps = sorted(y - x for x, y in zip(T, T[1:])); mid = steps[len(steps) // 2]
    usual = [s for s in steps if s <= mid * 1.5]   # leaves out dropped-frame gaps; averaged, because downloads often alternate two step sizes
    fps = len(usual) / sum(usual) if sum(usual) > 0 else 0
    odd = sum(1 for s in steps if not 0.025 < s < 0.042) / len(steps)
    hdr = v.get("color_transfer") in ("smpte2084", "arib-std-b67")
    enc, wrap = [], []
    if v["codec_name"] != "h264": enc.append(f"{v['codec_name']}, not H.264")
    if (w, h) != (1920, 1080) or rot: enc.append(f"{w}x{h}{', stored rotated' if rot else ''}")
    if hdr: enc.append("HDR colour")
    elif v.get("pix_fmt") not in ("yuv420p", "yuvj420p"): enc.append(f"pixel format {v.get('pix_fmt')}")
    if v.get("field_order", "progressive") not in ("progressive", "unknown"): enc.append("interlaced")
    if not 28.5 <= fps <= 31: enc.append(f"{fps:.2f} fps, not about 30")
    elif odd > 0.02: enc.append(f"uneven frame timing ({odd:.0%} of frames)")
    if key > KEYS: enc.append(f"keyframes up to {key:.0f} s apart (slow, inexact seeking)")
    if not f.lower().endswith(".mp4") or "mp4" not in fmt["format_name"]: wrap.append(f"{os.path.splitext(f)[1]} container")
    elif fragmented(f): wrap.append("fragmented file (slow seeking)")
    if float(fmt.get("start_time") or 0) > 1: wrap.append(f"clock starts at {float(fmt['start_time']):.0f} s")
    if a and abs(float(a.get("start_time") or 0) - T[0]) > 1:
        print(f"note: sound starts at {float(a['start_time']):.2f} s and picture at {T[0]:.2f} s. Check lip sync on the first render.")
    info = dict(v=v, a=a, hdr=hdr, T=T, dur=float(fmt["duration"]))
    return ("convert" if enc else "rewrap" if wrap else "nothing"), enc + wrap, info, f"{w}x{h} {v['codec_name']}, {fps:.2f} fps measured, {T[-1] - T[0]:.0f} s"
def still(f, t):
    """the picture at clock time t, as 32x18 greys"""
    r = subprocess.run(["ffmpeg", "-v", "error", "-seek_timestamp", "1", "-noaccurate_seek", "-ss", f"{max(0, t - KEYS - 1):.3f}", "-copyts", "-i", f, "-map", "0:v:0",
                        "-vf", f"select='gte(t,{t - .002:.3f})',scale=32:18:flags=area,format=gray", "-frames:v", "1", "-f", "rawvideo", "-"], capture_output=True, stdin=subprocess.DEVNULL)
    return r.stdout if len(r.stdout) == 576 else None
def alike(p, q):
    if not p or not q: return False
    if sum(abs(x - y) for x, y in zip(p, q)) / 576 < 6: return True
    mp, mq = sum(p) / 576, sum(q) / 576; vp, vq = sum((x - mp) ** 2 for x in p), sum((y - mq) ** 2 for y in q)
    return vp > 0 and vq > 0 and sum((x - mp) * (y - mq) for x, y in zip(p, q)) / (vp * vq) ** .5 > .9     # brightness may change (HDR)
def differ(f, g, t0, u0, dur, n=24):
    """times, from the start, where copy g doesn't show what f shows. A cut can land a frame apart, so a miss is tried again just after"""
    def look(k):
        t = dur * (k + .5) / n
        return None if any(alike(still(f, t0 + s), still(g, u0 + s)) for s in (t, min(t + .4, dur - .1))) else t
    with ThreadPoolExecutor(4) as ex: return [t for t in ex.map(look, range(n)) if t is not None]
def main():
    args = [a for a in sys.argv[1:] if a != "--check"]
    if len(args) != 1 or not os.path.isfile(args[0]): sys.exit(__doc__)
    f = os.path.abspath(args[0]); what, why, i, desc = plan(f)
    print(f"{desc}\n{what}" + (": " + "; ".join(why) if why else ": already fits"), flush=True)
    if "--check" in sys.argv or what == "nothing": return
    raw = os.path.dirname(f); keep = os.path.join(os.path.dirname(raw), "original"); out = os.path.splitext(f)[0] + ".mp4"
    part = os.path.join(os.path.dirname(raw), ".normalize.part.mp4")   # not in raw/: the tools take the first video there
    orig = os.path.join(keep, os.path.basename(f))
    if os.path.basename(raw) != "raw": sys.exit("run this on the recording in a project's work/raw/")
    if os.path.exists(orig): sys.exit(f"{orig} already exists: an earlier run's original. Look before going on.")
    if out != f and os.path.exists(out): sys.exit(f"{out} already exists")
    dur = i["T"][-1] - i["T"][0]; need = os.path.getsize(f) * 1.05 if what == "rewrap" else dur * 30e6 / 8
    if shutil.disk_usage(raw).free < need + 10e9: sys.exit(f"not enough free disk: may need {need / 1e9:.0f} GB plus 10 GB to spare")
    vf = []
    if i["v"].get("field_order", "progressive") not in ("progressive", "unknown"): vf.append("bwdif=mode=send_frame")
    vf.append("fps=30")   # first, so frames that will be dropped aren't scaled
    if i["hdr"]: vf.append("zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=hable:desat=0,zscale=t=bt709:m=bt709:r=tv")
    vf += ["scale=1920:1080:flags=lanczos", "setsar=1", "format=yuv420p"]
    video = ["-c:v", "copy"] if what == "rewrap" else ["-vf", ",".join(vf), "-c:v", "h264_videotoolbox", "-profile:v", "high", "-q:v", "70",
             "-g", "30", "-bf", "0"] + (["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"] if i["hdr"] else [])
    audio = ["-c:a", "copy"] if (i["a"] or {}).get("codec_name") == "aac" else ["-c:a", "aac", "-b:a", "256k"]
    dec = ["-hwaccel", "videotoolbox"] if what == "convert" and i["v"]["codec_name"] == "hevc" else []   # H.264 decodes twice as fast in software
    if what == "convert": print(f"converting, about {max(1, round(dur / 12 / 60))} min", flush=True)
    r = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-stats", "-stats_period", "60", "-y", *dec, "-i", f, "-map", "0:v:0", "-map", "0:a:0?", "-dn",
                        "-map_chapters", "-1", *video, *audio, "-movflags", "+faststart", part])
    if r.returncode: sys.exit("conversion failed; the recording is untouched")
    # check the result before it replaces anything
    what2, why2, j, desc2 = plan(part)
    d2 = j["T"][-1] - j["T"][0]
    gap = lambda k: k["T"][0] - (float(k["a"].get("start_time") or 0) if k["a"] else 0)   # picture start minus sound start
    bad = []
    if what2 != "nothing": bad.append(f"still needs {what2}: {'; '.join(why2)}")
    if abs(d2 - dur) > 0.1: bad.append(f"length changed {dur:.2f} -> {d2:.2f} s")
    if i["a"] and (not j["a"] or abs(gap(j) - gap(i)) > 0.04): bad.append(f"picture moved against the sound: {gap(i):.3f} -> {gap(j) if j['a'] else 'no sound'}")
    if run("ffmpeg", "-v", "error", "-xerror", "-sseof", "-10", "-i", part, "-f", "null", "-").returncode: bad.append("the end doesn't decode")
    if not bad and (off := differ(f, part, i["T"][0], j["T"][0], dur)): bad.append("the picture doesn't match the original at " + ", ".join(f"{t:.0f} s" for t in off))
    if bad: sys.exit(f"the result failed its check ({'; '.join(bad)}). It's in {part}; the recording is untouched")
    os.makedirs(keep, exist_ok=True); os.rename(f, orig); os.rename(part, out)
    print(f"done: {desc2}, {os.path.getsize(out) / 1e9:.2f} GB (was {os.path.getsize(orig) / 1e9:.2f} GB)\noriginal: {orig}")
if __name__ == "__main__": main()
