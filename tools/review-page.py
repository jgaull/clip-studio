#!/usr/bin/env python3
"""Builds the review page for a clip or a batch: web copies of the videos, the page, and the line being spoken at every moment.

  tools/review-page.py <out_dir> --clip <date>/<slug> --title "..." --version "fine cut v2" [--version <id>="rough cut v3"] \\
      --video <id>=<file.mp4> --label <id>="09 - ..." [--captions <id>=<edit.txt or captions.txt>] \\
      [--mbps 4]

One --video per clip. Keep each id the same in every version, so notes line up. Publish everything in <out_dir>
(README, "Previews").

Versions start with "rough cut" or "fine cut": that sets the stage the page shows, what it asks, and what each answer leads to.
A plain --version is for every clip; <id>=... overrides it for one, so clips at different stages can share a page.

Lines: --captions uses the captions as proofread: from the clip's timeline.otio, or from the one beside the edit.txt it's given, because that's
what gets burned in. Only a clip whose timeline holds no captions uses edit.txt's last [subtitles] block, and it stops if newer captions follow that
block under another heading. Without --captions, the video is transcribed. Each note then records the line it's about, in the field "line".
"""
import argparse, json, os, re, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(HERE, "..", "templates", "review-template.html")
ROW = re.compile(r"^(\d+(?:\.\d+)?)\s+(\d+(?:\.\d+)?)\s+(\S.*)$")

def pairs(items, what):
    out = {}
    for x in items or []:
        if "=" not in x: sys.exit(f"--{what} needs id=value, got: {x}")
        k, v = x.split("=", 1); out[k] = v
    return out

def clip_versions(given, vids):
    """{id: version}, from a plain version for all and id=version for single clips"""
    plain = [v for v in given if "=" not in v]; own = pairs([v for v in given if "=" in v], "version")
    if len(plain) > 1: sys.exit("only one plain --version; use <id>=... for a single clip")
    for k in own:
        if k not in vids: sys.exit(f"no --video called {k}")
    out = {vid: own.get(vid, plain[0] if plain else "") for vid in vids}
    for vid, v in out.items():
        if not re.match(r"(rough|fine) cut\b", v): sys.exit(f'{vid}: the version must start with "rough cut" or "fine cut", got: {v or "nothing"}')
    return out

def read_lines(path):
    tl = path if path.endswith(".otio") else os.path.join(os.path.dirname(os.path.abspath(path)), "timeline.otio") if os.path.basename(path) == "edit.txt" else None
    rows = []
    if tl and os.path.exists(tl):
        r = subprocess.run([os.path.join(HERE, "timeline.py"), "captions", tl], capture_output=True, text=True)
        if r.returncode: sys.exit(f"couldn't read the captions in {tl}: {r.stderr.strip()[-500:]}")
        rows = r.stdout.splitlines()
    if not any(ROW.match(l.strip()) for l in rows):
        if path.endswith(".otio"): sys.exit(f"no captions in {path}")
        rows = open(path, encoding="utf-8").read().splitlines()
    starts = [i for i, l in enumerate(rows) if l.startswith("[subtitles]")]
    if starts:
        rows = rows[starts[-1] + 1:]
        end = next((i for i, l in enumerate(rows) if l.startswith("[")), len(rows))
        if sum(bool(ROW.match(l.strip())) for l in rows[end:]) > 1: sys.exit(f"{path} has newer captions after its last [subtitles] block, under another heading. Put them on the timeline (timeline.py captions).")
        rows = rows[:end]
    out = []
    for l in rows:
        m = ROW.match(l.strip())
        if not m: continue
        text = re.sub(r"\s+", " ", re.sub(r"\{[^}]*\}", "", m[3]).replace(r"\N", " ").replace(r"\n", " ")).strip()
        if text: out.append([float(m[1]), float(m[2]), text])
    return sorted(out)

def probe(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height:format=duration",
                        "-of", "json", path], capture_output=True, text=True, check=True)
    j = json.loads(r.stdout); s = j["streams"][0]
    return s["width"], s["height"], float(j["format"]["duration"])

def encode(src, dst, mbps):
    base = ["ffmpeg", "-v", "error", "-y", "-i", src, "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart"]
    fast = ["-c:v", "h264_videotoolbox", "-b:v", f"{mbps}M"]
    if subprocess.run(base + fast + [dst], stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode:
        subprocess.run(base + ["-c:v", "libx264", "-preset", "fast", "-b:v", f"{mbps}M", dst], stdin=subprocess.DEVNULL, check=True)

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out_dir")
    for k in ("clip", "title"): ap.add_argument("--" + k, required=True)
    ap.add_argument("--version", action="append", required=True)
    ap.add_argument("--video", action="append", required=True)
    for k in ("label", "captions"): ap.add_argument("--" + k, action="append")
    ap.add_argument("--mbps", type=float, default=4)
    a = ap.parse_args()
    vids, labels, caps = pairs(a.video, "video"), pairs(a.label, "label"), pairs(a.captions, "captions")
    for k in list(labels) + list(caps):
        if k not in vids: sys.exit(f"no --video called {k}")
    versions = clip_versions(a.version, vids)
    os.makedirs(a.out_dir, exist_ok=True)
    cfg = {"clip": a.clip, "title": a.title, "videos": []}
    total = 0
    for vid, src in vids.items():
        w, h, dur = probe(src); dst = os.path.join(a.out_dir, vid + ".mp4")
        encode(src, dst, a.mbps)
        if vid in caps and os.path.exists(t := os.path.join(os.path.dirname(os.path.abspath(caps[vid])), "timeline.otio")) and os.path.getmtime(t) > os.path.getmtime(src) + 1:
            print(f"{vid}: WARNING: the timeline was changed after this video was made. Is this the current version?")
        if vid in caps: lines, how = read_lines(caps[vid]), "captions"
        else:
            tmp = os.path.join(tempfile.mkdtemp(), "caps.txt")
            subprocess.run([sys.executable, os.path.join(HERE, "subtitles.py"), "draft", src, tmp], check=True, stdout=subprocess.DEVNULL)
            lines, how = read_lines(tmp), "transcribed"
        if lines and lines[-1][0] > dur: sys.exit(f"{vid}: the captions run past the end of the video ({lines[-1][0]} s of {dur:.1f} s). Wrong version?")
        mb = os.path.getsize(dst) / 1e6; total += mb
        cfg["videos"].append({"id": vid, "file": vid + ".mp4", "label": labels.get(vid, vid), "version": versions[vid],
                              "stage": versions[vid].split()[0], "aspect": f"{w}/{h}", "lines": lines})
        print(f"{vid}: {dur:.1f} s, {mb:.0f} MB, {len(lines)} lines ({how})" + ("" if lines else "  WARNING: no lines, so notes won't name one"))
        if mb > 32: print(f"  WARNING: over 32 MB, too big for one file. Lower --mbps.")
    page = open(TEMPLATE, encoding="utf-8").read()
    data = json.dumps(cfg, ensure_ascii=False, indent=1).replace("<", "\\u003c")
    page, n = re.subn(r'(<script id="cfg" type="application/json">\n).*?(\n</script>)', lambda m: m[1] + data + m[2], page, count=1, flags=re.S)
    if n != 1: sys.exit("the template has no cfg block")
    title = a.title.replace("&", "&amp;").replace("<", "&lt;")
    page = re.sub(r"<title>.*?</title>", lambda m: f"<title>{title}</title>", page, count=1)
    open(os.path.join(a.out_dir, "index.html"), "w", encoding="utf-8").write(page)
    print(f"{a.out_dir}/index.html, {total:.0f} MB of video" + (": publish in several calls of under 64 MB" if total > 60 else ""))

main()
