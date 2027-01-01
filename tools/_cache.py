"""Saved results, so the same work is never done twice (README, "Saved results"). Standard library only.

They live in ~/Library/Caches/clip-studio/ and are safe to delete at any time. A result is filed under a fingerprint of
everything that went into it (the sound or picture, the settings, the tool's own code), so a changed input never gets an old answer.
CLIP_NO_CACHE=1 ignores what's saved."""
import hashlib, json, os, tempfile
HOME = os.path.expanduser("~/Library/Caches/clip-studio")
OFF = bool(os.environ.get("CLIP_NO_CACHE"))

def key(*parts):
    return hashlib.sha256(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()[:40]
def file_hash(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while b := f.read(1 << 20): h.update(b)
    return h.hexdigest()
def file_id(path):
    """Which file this is, without reading it (recordings are many GB)."""
    s = os.stat(path); return [os.path.realpath(path), s.st_size, s.st_mtime_ns]
def code(*names):
    d = os.path.dirname(os.path.abspath(__file__)); return [file_hash(os.path.join(d, n)) for n in names]

def where(kind, k, ext=".json"): return os.path.join(HOME, kind, k + ext)
def get(kind, k):
    if OFF: return None
    try:
        with open(where(kind, k)) as f: return json.load(f)
    except (OSError, ValueError): return None
def put(kind, k, value):
    """Written whole or not at all. A full disk or a locked folder only means it isn't saved."""
    try:
        p = where(kind, k); os.makedirs(os.path.dirname(p), exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(p))
        with os.fdopen(fd, "w") as f: json.dump(value, f)
        os.replace(tmp, p)
    except OSError: pass
def trim(kind, most):
    """Keep a folder of big files under `most` bytes: the least recently used go first."""
    d = os.path.join(HOME, kind)
    try: fs = sorted(((os.stat(p).st_mtime, os.stat(p).st_size, p) for p in (os.path.join(d, f) for f in os.listdir(d))), reverse=True)
    except OSError: return
    n = 0
    for _, size, p in fs:
        n += size
        if n > most:
            try: os.remove(p)
            except OSError: pass
