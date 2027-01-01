#!/usr/bin/env python3
"""Copy a finished project to the backup drive, so its clips can be re-edited years from now.
Usage: tools/archive.py <date> [--dry-run]
Goes to <projects_backup_dir>/<brand>/<date> <title>/ ("projects_backup_dir" in brands/machine.json). On a network drive, run it in the app's Terminal panel.

Copies the whole project folder (finals, captions, every clip's timeline, edit log and render, transcripts, pitches), plus the brand's folder
(caption style, fonts, notes) in _brand/ and a REBUILD.txt that says how to work on it again. The recording itself:
  brand has a recordings_dir    left out when it's already in there (REBUILD.txt names it), copied too when it isn't
  brand has none                never copied: that brand's recordings aren't kept. REBUILD.txt says what to look for
Every copied file is read back and compared. Safe to run again: unchanged files are skipped, nothing is ever deleted there, and a file that
changed keeps its old version in _replaced/<time>/."""
import fcntl, glob, hashlib, json, os, shutil, subprocess, sys, time
from _common import ROOT, brand_config, stream_dir
import brand
VIDEO = (".ts", ".mp4", ".mov", ".mkv", ".flv"); JUNK = (".DS_Store", "archived.txt")
gb = lambda n: f"{n / 1e9:.2f} GB" if n >= 1e8 else f"{n / 1e6:.1f} MB"
def digest(f, fresh=False):
    h = hashlib.sha256()
    with open(f, "rb", buffering=0) as x:
        if fresh: fcntl.fcntl(x, fcntl.F_NOCACHE, 1)   # read what's on the drive, not what this Mac remembers writing
        while b := x.read(8 << 20): h.update(b)
    return h.hexdigest()
def tree(top, skip=()):
    for d, ds, fs in os.walk(top):
        ds[:] = sorted(x for x in ds if x not in (".git", "__pycache__") and os.path.relpath(os.path.join(d, x), top) not in skip)
        for f in sorted(fs):
            p = os.path.join(d, f)
            if f in JUNK or f.startswith("._") or f.endswith(".part") or ".part." in f or os.path.islink(p): continue
            yield p, os.path.relpath(p, top)
def same(a, b):
    try: x, y = os.stat(a), os.stat(b)
    except FileNotFoundError: return False
    return x.st_size == y.st_size and abs(x.st_mtime - y.st_mtime) < 3
def main():
    a = [x for x in sys.argv[1:] if x != "--dry-run"]; dry = "--dry-run" in sys.argv
    if len(a) != 1: sys.exit(__doc__)
    c = brand_config(); base = os.path.expanduser(brand.machine().get("projects_backup_dir") or "")
    if not base: sys.exit("no projects_backup_dir in brands/machine.json: ask the creator where finished projects should be kept")
    if not os.path.isdir(os.path.dirname(base)): sys.exit(f"not reachable: {os.path.dirname(base)}. Is the drive connected?")
    src = stream_dir(a[0]); name = os.path.basename(src); date = name[:10]; dst = os.path.join(base, c["brand"], name); W = os.path.join(src, "work")
    raws = [f for d in ("original", "raw") for f in sorted(glob.glob(os.path.join(glob.escape(W), d, "*"))) if f.lower().endswith(VIDEO)]
    rec = c["recordings_dir"]; found = []
    if rec:
        if not os.path.isdir(rec): sys.exit(f"recordings folder not reachable: {rec}. It has to be, to see whether the recording is safe there")
        found = [f for f in sorted(os.listdir(rec)) if date in f and not f.startswith(".")]
    keep = [] if found or not raws or not rec else raws if len(raws) == 1 else [f for f in raws if "/original/" in f] or raws
    J = [(p, r) for p, r in tree(src, ("work/raw", "work/original", "work/visual"))] + [(p, os.path.relpath(p, src)) for p in keep]
    J += [(p, os.path.join("_brand", r)) for p, r in tree(c["home"])]
    finals = [f for f in os.listdir(src) if f.lower().endswith(".mp4")]
    todo = [(p, r) for p, r in J if not same(p, os.path.join(dst, r))]; size = sum(os.path.getsize(p) for p, _ in todo)
    print(f"{name}\n  {len(finals)} finished clips; {len(J)} files, {len(todo)} to copy ({gb(size)})\n  to {dst}")
    if found: print("  recording: already in the recordings folder: " + ", ".join(found))
    elif not rec: print("  recording: not copied, this brand's recordings aren't kept (no recordings_dir)")
    elif keep: print("  recording: NOT in a recordings folder, so it's copied too: " + ", ".join(os.path.basename(f) for f in keep))
    else: print("  recording: WARNING, not on this Mac and not in a recordings folder. The clips can be kept but not re-cut")
    if not finals: print("  note: no approved clips in this project yet")
    if dry: return
    os.makedirs(dst, exist_ok=True)
    if shutil.disk_usage(dst).free < size + 5e9: sys.exit("not enough room on the drive")
    stamp = time.strftime("%Y-%m-%d %H%M%S"); bad = []; done = 0; t0 = last = time.time()
    for p, r in todo:
        q = os.path.join(dst, r); os.makedirs(os.path.dirname(q), exist_ok=True); part = q + ".part"
        for attempt in (1, 2):
            try:
                shutil.copyfile(p, part)
                if digest(part, True) == digest(p): break
            except OSError as e: print(f"  {r}: {e}")
        else: bad.append(r); continue
        if os.path.exists(q):
            if digest(q) != digest(p):
                o = os.path.join(dst, "_replaced", stamp, r); os.makedirs(os.path.dirname(o), exist_ok=True); os.rename(q, o)
            else: os.remove(q)
        os.rename(part, q); st = os.stat(p); os.utime(q, (st.st_atime, st.st_mtime)); done += os.path.getsize(p)
        if time.time() - last > 30: last = time.time(); print(f"  {gb(done)} of {gb(size)}, {done / 1e6 / (last - t0):.0f} MB/s", flush=True)
    ver = subprocess.run(["git", "-C", ROOT, "log", "-1", "--format=%h %cs"], capture_output=True, text=True).stdout.strip()
    url = subprocess.run(["git", "-C", ROOT, "remote", "get-url", "origin"], capture_output=True, text=True).stdout.strip()
    runs = os.path.join(W, "runs.txt"); joined = ""
    if os.path.exists(os.path.join(W, "runs.json")) and os.path.exists(runs): joined = "\nThe recording held several encoder runs. How they were joined is in work/runs.txt and work/process.log; use the same choice again."
    where = (f"In {rec}:\n" + "\n".join("    " + f for f in found)) if found else ("In this folder: " + ", ".join(os.path.relpath(f, src) for f in keep)) if keep else \
            "Not kept here. Get it again from the creator or the stream's page, if it's still up: look for the date and title above."
    last = 0.0   # the end of the transcript tells the right download from a trimmed or re-uploaded one
    try: last = max(s["offsets"]["to"] for s in json.load(open(os.path.join(W, "transcript.json")))["transcription"]) / 1000
    except (OSError, ValueError, KeyError): pass
    size1 = [f"{os.path.basename(f)}, {os.path.getsize(f):,} bytes" for f in raws]
    if not found and not keep and size1: where += "\nThe file we worked from: " + "; ".join(size1)
    if not found and not keep and last: where += f"\nIts last words are at {int(last // 3600)}:{int(last % 3600 // 60):02d}:{int(last % 60):02d}. If a new copy's times differ, shift every time in the edits by the difference."
    note = os.path.join(dst, "REBUILD.txt")     # written beside the old one, then swapped in: a network drive can refuse to reopen it, which left it empty
    with open(note + ".part", "w") as h: h.write(f"""{name}
Brand: {c['brand']}. Archived {time.strftime('%Y-%m-%d')} with clip tools version {ver} ({url or 'local copy'}).

FINISHED CLIPS: the videos in this folder. Everything used to make them is in work/<clip>/:
    timeline.otio   the edit itself (cuts, crops, sound). Opens in editors that read OpenTimelineIO, too.
    edit.txt        every command, caption and approval, in order
    script.md etc.  whatever else was kept

THE RECORDING
{where}{joined}

TO WORK ON IT AGAIN
1. Copy this folder back into the brand's projects folder, under the same name. _brand/ holds the brand's settings, fonts and notes as they were.
2. Put the recording back in work/raw/ under the project's name: run the ingest script it came in with (clips-media skill; the exact file must be
   made the same way, or times won't match). A file kept in this folder is already in place, unless it's in work/original/: then normalize it again.
3. Change work/<clip>/timeline.otio and render it: tools/timeline.py render <timeline.otio> final --why "..."
   Then redo blur, sound and captions from edit.txt. A clip without a timeline.otio is rebuilt from the ranges in edit.txt.
""")
    os.replace(note + ".part", note)
    if bad: print("FAILED to copy: " + ", ".join(bad) + "\nSTATUS: FAILED (run it again: finished files are skipped)"); sys.exit(1)
    missing = [r for p, r in J if not same(p, os.path.join(dst, r))]
    if missing: sys.exit(f"STATUS: FAILED, missing or different on the drive: {missing[:5]}")
    with open(os.path.join(W, "archived.txt"), "a") as h: h.write(f"{time.strftime('%Y-%m-%d %H:%M')} {len(J)} files, {len(todo)} new or changed -> {dst}\n")
    print(f"all {len(J)} files are there and match; {gb(size)} copied in {time.time() - t0:.0f} s\nSTATUS: DONE")
if __name__ == "__main__": main()
