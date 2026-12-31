"""Shared helpers for the clip tools."""
import os, sys, glob, subprocess
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import brand as _brand
brand_config = _brand.config
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL = os.path.join(ROOT, "tools", "models", "ggml-large-v3-turbo.bin")
def stream_dir(date):
    """<projects>/<date> <title>/ : found by its date prefix (a full folder name works too). <projects> is the
    current brand's projects_dir (tools/brand.py)."""
    projects = _brand.config()["projects_dir"]
    exact = os.path.join(projects, date)
    if os.path.isdir(exact): return exact
    m = sorted(glob.glob(os.path.join(glob.escape(projects), glob.escape(date) + " *")))
    if len(m) == 1: return m[0]
    raise SystemExit(f"project folder for {date!r} in {projects}: {'none' if not m else 'ambiguous: ' + ', '.join(m)}")
def work_dir(date):
    """<project>/work/ : everything but the approved clips (raw/, audio.wav, transcripts, clip folders).
    The project folder itself holds only approved finals (<slug>.mp4) and their captions (<slug>.txt)."""
    return os.path.join(stream_dir(date), "work")
def clip_dir(date, slug):
    """Every clip's working folder, approved or not, is work/<slug>. A clip is approved when
    <project>/<slug>.mp4 exists (its final, moved up out of work/<slug>/final.mp4)."""
    return os.path.join(work_dir(date), slug)
def source(date):
    fs = sorted(f for f in glob.glob(os.path.join(work_dir(date), "raw", "*"))
                if f.lower().endswith((".ts", ".mp4", ".mov", ".mkv")) and not os.path.basename(f).startswith("."))
    if not fs: raise SystemExit(f"no recording in {work_dir(date)}/raw")
    return fs[0]
def secs(x):
    x = str(x); p = [float(v) for v in x.split(":")]
    return p[0]*3600 + p[1]*60 + p[2] if len(p) == 3 else (p[0]*60 + p[1] if len(p) == 2 else p[0])
def hms(t): return f"{int(t//3600)}:{int(t%3600//60):02d}:{t%60:05.2f}"
def whisper():
    """The command to run whisper with: the wrapper that allows only 4 at once (README, "Don't overload the computer")."""
    for w in ("whisper-cli", "whisper-cpp"):
        if subprocess.run(["which", w], capture_output=True).returncode == 0: return os.path.join(ROOT, "tools", "whisper-limited.py")
    raise SystemExit("whisper-cli not found (brew install whisper-cpp)")
