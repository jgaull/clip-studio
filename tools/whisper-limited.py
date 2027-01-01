#!/usr/bin/env python3
"""whisper-cli, but never more than 4 at once on this computer. Same arguments. Use this, never whisper-cli directly.
Each copy loads a model of about 1.6 GB, and a runaway loop once started 68 of them and froze the machine.
A run waits for a free slot; with 15 already waiting it refuses (exit 75), because that is a runaway, not a queue.
Locks are held by the process itself, so a crash or kill frees them. CLIP_WHISPER_MAX changes the 4.
The same sound with the same settings is answered from the saved results (_cache.py), at once and without loading the model."""
import fcntl, os, shutil, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import _cache
D = os.path.expanduser("~/Library/Caches/clip-studio"); os.makedirs(D, exist_ok=True)
def take(kind, n):
    for i in range(n):
        fd = os.open(os.path.join(D, f"whisper-{kind}-{i}.lock"), os.O_CREAT | os.O_RDWR)
        try: fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB); return fd
        except BlockingIOError: os.close(fd)
exe = shutil.which("whisper-cli") or shutil.which("whisper-cpp")
if not exe: sys.exit("whisper-cli not found (brew install whisper-cpp)")
OUT = {"-oj": ".json", "-ojf": ".json", "-osrt": ".srt", "-otxt": ".txt", "-ovtt": ".vtt", "-olrc": ".lrc", "-ocsv": ".csv"}
def plan(args):
    """(fingerprint, where output files go, their endings), or None for arguments this doesn't know: those just run."""
    sound = base = model = None; rest, ends, i = [], [], 0
    while i < len(args):
        a = args[i]
        if a in ("-f", "-of", "-m"):
            if i + 1 >= len(args): return None
            v = args[i + 1]; i += 2
            if a == "-f":
                if sound: return None
                sound = v
            elif a == "-of": base = v
            else: model = v
            continue
        if a in OUT: ends.append(OUT[a])
        elif a.startswith(("-o", "--output")) or a == "--file": return None
        rest.append(a); i += 1
    if not (sound and model and os.path.isfile(sound) and os.path.isfile(model)): return None
    return _cache.key("whisper 1", _cache.file_hash(sound), _cache.file_id(model), _cache.file_id(exe), rest), base or sound, sorted(set(ends))
job = plan(sys.argv[1:])
if job and (old := _cache.get("whisper", job[0])):
    for end, text in old["files"].items():
        with open(job[1] + end, "w") as f: f.write(text)
    sys.stdout.write(old["out"]); sys.exit(0)
n = int(os.environ.get("CLIP_WHISPER_MAX", "4"))
wait = take("wait", 15)
if wait is None:
    print("whisper-limited: 15 runs already waiting. Something is starting too many: stop and fix it, don't retry.", file=sys.stderr); sys.exit(75)
while (slot := take("run", n)) is None: time.sleep(0.2)
os.close(wait); os.set_inheritable(slot, True)   # the lock lives as long as whisper does
if not job: os.execv(exe, [exe, *sys.argv[1:]])
r = subprocess.run([exe, *sys.argv[1:]], stdout=subprocess.PIPE, pass_fds=[slot])      # whisper holds the lock too, if this script is killed
sys.stdout.buffer.write(r.stdout); sys.stdout.flush()
if r.returncode == 0:
    try: _cache.put("whisper", job[0], {"out": r.stdout.decode(), "files": {e: open(job[1] + e).read() for e in job[2]}})
    except (OSError, UnicodeDecodeError): pass
sys.exit(r.returncode if r.returncode >= 0 else 1)
