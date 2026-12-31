#!/usr/bin/env python3
"""whisper-cli, but never more than 4 at once on this computer. Same arguments. Use this, never whisper-cli directly.
Each copy loads a model of about 1.6 GB, and a runaway loop once started 68 of them and froze the machine.
A run waits for a free slot; with 15 already waiting it refuses (exit 75), because that is a runaway, not a queue.
Locks are held by the process itself, so a crash or kill frees them. CLIP_WHISPER_MAX changes the 4."""
import fcntl, os, shutil, sys, time
D = os.path.expanduser("~/Library/Caches/clip-studio"); os.makedirs(D, exist_ok=True)
def take(kind, n):
    for i in range(n):
        fd = os.open(os.path.join(D, f"whisper-{kind}-{i}.lock"), os.O_CREAT | os.O_RDWR)
        try: fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB); return fd
        except BlockingIOError: os.close(fd)
exe = shutil.which("whisper-cli") or shutil.which("whisper-cpp")
if not exe: sys.exit("whisper-cli not found (brew install whisper-cpp)")
n = int(os.environ.get("CLIP_WHISPER_MAX", "4"))
wait = take("wait", 15)
if wait is None:
    print("whisper-limited: 15 runs already waiting. Something is starting too many: stop and fix it, don't retry.", file=sys.stderr); sys.exit(75)
while (slot := take("run", n)) is None: time.sleep(0.2)
os.close(wait); os.set_inheritable(slot, True)   # the lock lives as long as whisper does
os.execv(exe, [exe, *sys.argv[1:]])
