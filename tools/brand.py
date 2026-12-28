#!/usr/bin/env python3
"""Which brand is this, and what are its settings?

  tools/brand.py list            every brand set up here, with the default marked
  tools/brand.py show [brand]    the settings in use, with paths resolved
  tools/brand.py check [brand]   problems with a brand's setup (missing files, paths, unfilled blanks)
  tools/brand.py sh              the settings as shell variables, for the .command scripts

A brand is a folder brands/<brand>/ with a config.json. The brand in use is, in order: the CLIP_BRAND
environment variable, "default_brand" in brands/machine.json, or the only brand there is. With several
brands and no default, tools stop and ask, so nothing lands in the wrong brand:
    CLIP_BRAND=my-brand tools/words.py 2026-01-31 0:10 0:20
"""
import json, os, shlex, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BRANDS = os.path.join(ROOT, "brands")
CAPTIONS = {"font": "Helvetica Neue", "size": 80, "color": "#FFFFFF", "shadow_color": "#000000", "shadow": 4,
            "outline": 0, "outline_color": "#000000", "x": 540, "y": 1250, "margin": 180, "max_chars": 60}
FILES = ("brand.md", "social.md", "handles.md", "posting-log.md")

def _json(path):
    try:
        with open(path) as f: return json.load(f)
    except FileNotFoundError: return {}
    except json.JSONDecodeError as e: raise SystemExit(f"{path} isn't valid JSON: {e}")

def machine(): return _json(os.path.join(BRANDS, "machine.json"))

def brands():
    if not os.path.isdir(BRANDS): return []
    return sorted(d for d in os.listdir(BRANDS) if os.path.isfile(os.path.join(BRANDS, d, "config.json")))

def current():
    have = brands(); b = os.environ.get("CLIP_BRAND") or machine().get("default_brand")
    if b:
        if b not in have: raise SystemExit(f"no brand {b!r} in brands/ (have: {', '.join(have) or 'none'})")
        return b
    if len(have) == 1: return have[0]
    if not have: raise SystemExit("no brand set up yet: run the clips-setup skill (it creates brands/<brand>/)")
    raise SystemExit(f"which brand? Set CLIP_BRAND to one of: {', '.join(have)}")

def config(brand=None):
    b = brand or current(); home = os.path.realpath(os.path.join(BRANDS, b))
    c = _json(os.path.join(home, "config.json"))
    # a relative path is relative to the brand's own folder; ~ works
    path = lambda p: os.path.normpath(os.path.join(home, os.path.expanduser(p))) if p else ""
    return {**c, "brand": b, "home": home, "projects_dir": path(c.get("projects_dir") or "projects"),
            "recordings_dir": path(c.get("recordings_dir")), "captions": {**CAPTIONS, **c.get("captions", {})}}

def check(b):
    out = []
    if b not in brands(): return [f"no brands/{b}/config.json"]
    c = config(b)
    for f in FILES:
        p = os.path.join(c["home"], f)
        if not os.path.isfile(p): out.append(f"missing {f}")
        elif "[FILL IN" in open(p).read(): out.append(f"{f} still has [FILL IN] blanks")
    if not c.get("creator") or "[FILL IN" in json.dumps(c): out.append("config.json has blanks")
    if not os.path.isdir(c["projects_dir"]): out.append(f"projects folder doesn't exist yet: {c['projects_dir']}")
    if not c["recordings_dir"]: out.append("no backup folder set (recordings_dir): recordings won't be backed up")
    elif not os.path.isdir(c["recordings_dir"]): out.append(f"backup folder not reachable now: {c['recordings_dir']}")
    return out

if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "list":
        d = machine().get("default_brand")
        for b in brands(): print(b + ("  (default)" if b == d else ""))
    elif cmd == "show": print(json.dumps(config(*sys.argv[2:3]), indent=2, ensure_ascii=False))
    elif cmd == "check":
        bad = check(sys.argv[2] if len(sys.argv) > 2 else current())
        print("\n".join("- " + x for x in bad) or "OK"); sys.exit(bool(bad))
    elif cmd == "sh":
        c, m = config(), machine()
        for k, v in {"BRAND": c["brand"], "PROJECTS": c["projects_dir"], "RECORDINGS": c["recordings_dir"],
                     "SD_RECORDING": m.get("sd_recording", ""), "RELABEL": "1" if m.get("relabel_ts_2997") else ""}.items():
            print(f"{k}={shlex.quote(v)}")
    else: sys.exit(__doc__)
