#!/usr/bin/env python3
"""Where the time went on a batch of clips, as a page of charts.

  tools/time-report.py draft <date> [--session <id>]   finds the rounds and who worked on them -> work/time-rounds.json. Read it and correct it.
  tools/time-report.py build <date> <out_dir>          -> <out_dir>/index.html to publish, and the numbers in work/time.json

It reads Claude Code's own record of the session (~/.claude/projects/<folder>/<session>.jsonl and its sub-agents'), so nothing has to be logged
while you work. draft uses the session it's run from; for a batch made in several, repeat --session. Only make one when the creator asks. Claude
Code deletes old records, so a very old batch may not be possible.

How it counts: a round runs from the creator's message to the last page update that answers it. Going back from that update, it follows whoever was
being waited on, so when people worked in parallel only the one holding things up counts. Each person's time is then split into commands running and
AI thinking. Time when nobody was working (an import, a wait for the creator, or over 15 minutes of silence because
the computer slept or a permission was waiting) is left out and printed.
"""
import argparse, collections, datetime as D, functools, glob, json, os, re, statistics, sys
from _common import ROOT, brand_config, work_dir
import brand
TEMPLATE = os.path.join(ROOT, "templates", "time-template.html")
ROLES = ("Editor", "Writer", "Producer", "Pitching")
STALL = 15 * 60  # seconds without a sign of life: a command can't run this long, so the computer was asleep or a permission was waiting
SHORT = 8  # minutes; rounds under this are left out of the comparison between batches
stamp = lambda s: D.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
show = lambda t: D.datetime.fromtimestamp(t).strftime("%Y-%m-%d %H:%M:%S")
def when(s):
    try: return D.datetime.strptime(s, "%Y-%m-%d %H:%M:%S").timestamp()
    except (TypeError, ValueError): sys.exit(f"not a time like 2026-01-31 14:05:00: {s!r}")

def read(path):
    """events [(time, kind, text, entry)], and finished tool calls [(start, end, name, input)]"""
    events, calls, began, seen = [], [], {}, set()
    with open(path, encoding="utf-8") as f:
        for line in f:
            try: x = json.loads(line)
            except ValueError: continue
            if x.get("type") not in ("assistant", "user") or not x.get("timestamp") or x.get("uuid") in seen: continue
            seen.add(x.get("uuid")); t = stamp(x["timestamp"]); c = x["message"].get("content")
            for b in [{"type": "text", "text": c}] if isinstance(c, str) else c or []:
                k = b.get("type")
                if k == "text": events.append((t, x["type"], b["text"], x))
                elif k == "thinking": events.append((t, "think", "", x))
                elif k == "tool_use": began[b["id"]] = (t, b["name"], b["input"]); events.append((t, "use", b["name"], x))
                elif k == "tool_result":
                    events.append((t, "result", "", x))
                    if b["tool_use_id"] in began: s, n, i = began[b["tool_use_id"]]; calls.append((s, t, n, i))
    return sorted(events, key=lambda e: e[0]), sorted(calls, key=lambda c: c[0])

def turns(events):
    """the stretches someone was at work: from being given something to do, to handing it back"""
    out, start, last, idle = [], events[0][0], events[0][0], False
    for t, kind, text, x in events:
        if idle and kind == "user": out.append((start, last)); start = t; idle = False
        if not idle: last = t
        if x["type"] == "assistant" and x["message"].get("stop_reason") == "end_turn" or kind == "use" and text == "SubagentHandback": idle = True
    return out + [(start, last)]

def union(spans):
    out = []
    for s, e in sorted(spans):
        if out and s <= out[-1][1]: out[-1][1] = max(out[-1][1], e)
        else: out.append([s, e])
    return out

class Session:
    def __init__(self, sid):
        m = glob.glob(os.path.expanduser(f"~/.claude/projects/*/{glob.escape(sid)}.jsonl"))
        if len(m) != 1: sys.exit(f"no record of session {sid} (Claude Code deletes old ones)" if not m else f"several records of session {sid}")
        self.who, self.about = {}, {}
        for path in m + sorted(glob.glob(m[0][:-6] + "/subagents/agent-*.jsonl")):
            k = "main" if path == m[0] else os.path.basename(path)[6:-6]
            events, calls = read(path)
            if not events: continue
            ts = sorted({e[0] for e in events}); helper = [c for c in calls if c[2] in ("Agent", "Task")]
            self.who[k] = dict(calls=calls, events=events, turns=turns(events), stalls=[(s, e) for s, e in zip(ts, ts[1:]) if e - s > STALL and not any(c[0] <= s and c[1] >= e for c in helper)], busy=union([c[:2] for c in calls if c[2] not in ("Agent", "Task", "SendMessage")]))
            meta = path[:-6] + ".meta.json"
            if k != "main": self.about[k] = (json.load(open(meta)).get("description", "") if os.path.exists(meta) else "", next((e[2] for e in events if e[1] == "user"), ""))
        if "main" not in self.who: sys.exit(f"the record of session {sid} is empty")

    def trace(self, t0, t1):
        """from t0 to t1, who was being waited on: [(who, start, end)], who None when nobody was working"""
        out = []
        for k, s, e in self.chain(t0, t1):
            for a, b in self.who[k]["stalls"] if k else ():
                a, b = max(a, s), min(b, e)
                if b > a: out += [(k, s, a), (None, a, b)]; s = b
            out.append((k, s, e))
        return [x for x in out if x[2] > x[1]]

    def chain(self, t0, t1):
        out, k, t = [], "main", t1
        while t > t0 + 1:
            turn = next((x for x in reversed(self.who[k]["turns"]) if x[0] <= t), None)
            if not turn: out.append((None, t0, t)); break
            if turn[1] < t - 1: out.append((None, max(turn[1], t0), t)); t = max(turn[1], t0); continue
            s = max(turn[0], t0); out.append((k, s, t)); t = s
            if k != "main": k = "main"; t -= .5; continue
            ended = [(e, a) for a in self.who if a != "main" for s, e in self.who[a]["turns"] if t - 240 < e <= t + 3 and e - s > 5]
            if ended: e, k = max(ended); t = min(t, e)
            else: t -= 1.01
        return out[::-1]

    def split(self, k, s, e):
        """(seconds of commands, seconds of thinking)"""
        c = sum(max(0, min(e, b) - max(s, a)) for a, b in self.who[k]["busy"]); return c, e - s - c

# first match wins; the order matters ("story-check the rough cuts" is a writer's job)
JOBS = (("Pitching", r"clips-selects", r"\bpitch|\bideas?\b|selects"), ("Writer", r"clips-writer", r"\bwrit|script|\bstory|tighten"),
        ("Editor", r"clips-(rough-cut|fine-cut|vertical|subtitles|audio)", r"\bcuts?\b|edit|render|vertical|crop|caption|audio|blur"))
def guess(about, brief):
    """the role in a sub-agent's title, else the first clips-* skill its brief names"""
    for role, _, words in JOBS:
        if re.search(words, about, re.I): return role
    found = [(m.start(), role) for role, skill, _ in JOBS for m in [re.search(skill, brief)] if m]
    return min(found)[1] if found else None

def is_creator(e):
    x = e[3]
    if e[1] != "user" or x.get("isMeta") or x.get("isCompactSummary") or x.get("isSidechain"): return False
    if x.get("origin"): return x["origin"].get("kind") == "human"
    return not e[2].startswith(("<", "[Image", "[Request", "This session is being continued"))

def is_page(c): return bool(re.search(r"publish|edit_version", c[2]) or c[2] == "Artifact") and ".mp4" in json.dumps(c[3])

def draft(a):
    W = work_dir(a.date); out = os.path.join(W, "time-rounds.json")
    if os.path.exists(out) and not a.force: sys.exit(f"{out} exists, maybe with corrections in it. --force writes a new one.")
    sids = a.session or [os.environ.get("CLAUDE_CODE_SESSION_ID")]
    if not sids[0]: sys.exit("which session? Give --session <id>: the name of a .jsonl in ~/.claude/projects/<this folder>/")
    roles, rounds, pitching, count = {}, [], None, collections.Counter()
    for sid in sids:
        S = Session(sid); main = S.who["main"]
        mine = {k: {"about": about, "role": guess(about, brief)} for k, (about, brief) in S.about.items()}; roles.update(mine)
        talk = [e for e in main["events"] if is_creator(e)]; pages = [c for c in main["calls"] if is_page(c)]
        ideas = [t for k in mine if mine[k]["role"] == "Pitching" for t in S.who[k]["turns"] if t[1] - t[0] > 60]
        if ideas and not pitching: pitching = {"session": sid, "start": show(ideas[0][0]), "end": show(ideas[0][1])}
        end = 0
        while True:
            said = next((e for e in talk if e[0] > end), None); first = said and next((c for c in pages if c[1] > said[0]), None)
            if not first: break
            after = next((e[0] for e in talk if e[0] > first[1]), float("inf"))
            start = said[0]; end = [c for c in pages if c[1] < after][-1][1]; words = said[2]
            # the first round starts when the ideas are in, not with "make me some clips"
            if not rounds and ideas and start < ideas[0][1] < end: start = ideas[0][1]; words = "(the ideas were ready)"
            cmds = " ".join(str(c[3].get("command", "")) for c in main["calls"] if c[2] == "Bash" and start < c[0] < end and "review-page" in str(c[3].get("command", "")))
            st = re.findall(r"(rough|fine) cut", cmds); stage = st[-1].capitalize() + " cut" if st else "Round"; count[stage] += 1
            rounds.append({"name": f"{stage} {count[stage]}", "session": sid, "start": show(start), "end": show(end), "said": re.sub(r"\s+", " ", words)[:160]})
    if not rounds: sys.exit("no rounds found: no page with videos was published in this session. Wrong --session?")
    with open(out, "w") as f: json.dump({"title": f"the {a.date[:10]} clips", "pitching": pitching, "roles": roles, "rounds": rounds}, f, indent=1, ensure_ascii=False)
    print(f"-> {out}\n")
    for r in rounds: print(f"{r['name']:14}{r['start'][5:16]} - {r['end'][11:16]} {(when(r['end'])-when(r['start']))/60:4.0f} min  {r['said'][:80]}")
    print(); [print(f"{v['role'] or 'NO ROLE':10}{v['about']}") for v in roles.values()]
    print("\nNow correct the file: give each round a name the creator knows, say what the title should be, delete what isn't a round (the finals page), fix a start that was only a question, and fill in any missing role.")

KINDS = ((r"sleep \d|pgrep", "Waiting for a background job"), (r"render-check|timeline\.py\S* render|make-select|(fine|build|all|check|render)\w*\.sh", "Renders with their checks"),
         (r"(join|hitch|picture|frame|sync)-(check|segments)", "Single checks"), (r"asr|whisper|words\.py|beats\.py|phrases\.py|mumble", "Speech recognition"),
         (r"ffmpeg|contact-sheet", "Stills and sound tests"), (r"", "Everything else"))
def kind(c):
    cmd = str(c[3].get("command", "")) if c[2] == "Bash" else ""
    return next(i for i, (rx, _) in enumerate(KINDS) if re.search(rx, cmd))

def by_kind(S, k, s, e, total):
    """adds the seconds each kind of command ran; when two overlap, the one higher in KINDS counts"""
    calls = [c for c in S.who[k]["calls"] if c[1] > s and c[0] < e and c[2] not in ("Agent", "Task", "SendMessage")]
    cuts = sorted({min(max(x, s), e) for c in calls for x in c[:2]})
    for p, q in zip(cuts, cuts[1:]):
        on = [kind(c) for c in calls if c[0] <= p and c[1] >= q]
        if on: total[KINDS[min(on)][1]] += q - p

def earlier(mine):
    """[(name, minutes)]: a typical round in every other batch that has a report, oldest first"""
    out = []
    for b in brand.brands():
        for p in glob.glob(os.path.join(glob.escape(brand.config(b)["projects_dir"]), "*", "work", "time.json")):
            if os.path.realpath(p) == os.path.realpath(mine): continue
            d = json.load(open(p))
            if d.get("typical"): out.append((d["first"], f"{d['first'][:10]}, {d['creator']}", d["typical"]))
    return [list(x[1:]) for x in sorted(out)][-8:]

def build(a):
    W = work_dir(a.date); src = os.path.join(W, "time-rounds.json")
    if not os.path.exists(src): sys.exit("run `draft` first")
    d = json.load(open(src)); role = {k: v["role"] for k, v in d["roles"].items()}; role["main"] = "Producer"
    bad = [d["roles"][k]["about"] or k for k, r in role.items() if r not in ROLES]
    if bad: sys.exit(f"give these a role in {src} ({', '.join(ROLES)}): " + "; ".join(bad))
    if not d["rounds"]: sys.exit(f"no rounds in {src}")
    S = functools.lru_cache(None)(Session)
    rows, kinds, idle = [], collections.Counter(), 0
    for r in sorted(d["rounds"], key=lambda r: r["start"]):
        s, t0, t1 = S(r["session"]), when(r["start"]), when(r["end"])
        if t1 <= t0: sys.exit(f"{r['name']} ends before it starts")
        v = collections.Counter(); again = gap = 0; cut = checked = False
        for k, b, e in s.trace(t0, t1):
            if k is None: gap += e - b; continue
            if k not in role: sys.exit(f"{r['name']}: sub-agent {k} isn't in {src}. Run `draft --force` and correct it again.")
            who = role[k]; c, ai = s.split(k, b, e); v[who, "cmd"] += c; v[who, "ai"] += ai
            # editing after a writer has read the cut is work being redone
            if who == "Editor":
                if checked: again += e - b
                cut = True; by_kind(s, k, b, e, kinds)
            elif who == "Writer" and cut: checked = True
        m = lambda *ks: round(sum(v[k] for k in ks) / 60, 1)
        # pitching that overlaps a round counts as the producer's: it has its own pie
        rows.append({"name": r["name"], "parts": [m(("Editor", "cmd")), m(("Editor", "ai")), m(("Writer", "cmd"), ("Writer", "ai")), m(*[(p, x) for p in ("Producer", "Pitching") for x in ("cmd", "ai")])],
                     "cmd": round(sum(x for k, x in v.items() if k[1] == "cmd") / 60, 1), "redone": round(again / 60, 1), "idle": round(gap / 60, 1)})
        idle += gap
    pitch = None
    if d.get("pitching"):
        p = d["pitching"]; s = S(p["session"]); c = collections.Counter(); t0, t1 = when(p["start"]), when(p["end"]) + 1
        for k in s.who:
            for b, e in s.who[k]["turns"] if role.get(k) == "Pitching" else ():
                b, e = max(b, t0), min(e, t1)
                if e > b: x, y = s.split(k, b, e); c["cmd"] += x; c["ai"] += y
        if c: pitch = [round(c["cmd"] / 60, 1), round(c["ai"] / 60, 1)]
    long = [sum(r["parts"]) for r in rows[1:] if sum(r["parts"]) >= SHORT]
    out = os.path.join(W, "time.json")
    data = {"title": d["title"], "creator": brand_config().get("creator") or brand_config()["brand"], "first": d["rounds"][0]["start"], "rounds": rows, "pitching": pitch,
            "kinds": [[n, round(kinds[n] / 60, 1)] for _, n in KINDS if kinds[n] >= 30], "typical": round(statistics.median(long), 1) if long else None, "short": SHORT}
    with open(out, "w") as f: json.dump(data, f, indent=1, ensure_ascii=False)
    html = open(TEMPLATE, encoding="utf-8").read(); assert html.count("/*DATA*/null") == 1
    os.makedirs(a.out, exist_ok=True); page = os.path.join(a.out, "index.html")
    blob = json.dumps({**data, "earlier": earlier(out)}, ensure_ascii=False).replace("<", "\\u003c")
    with open(page, "w", encoding="utf-8") as f: f.write(html.replace("/*DATA*/null", blob))
    print(f"{'':28}editor  editor  writer  producer  total  redone  nobody\n{'':28}cmds    thinks                            working")
    for r in rows: print(f"{r['name'][:27]:28}" + "".join(f"{x:<8}" for x in r["parts"]) + f"  {sum(r['parts']):<7.1f}{r['redone']:<8}{r['idle']}")
    print(f"\nLeft out because nobody was working: {idle/60:.0f} min\n-> {page}\n-> {out}")

p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); q = p.add_subparsers(dest="do", required=True)
x = q.add_parser("draft"); x.add_argument("date"); x.add_argument("--session", action="append"); x.add_argument("--force", action="store_true"); x.set_defaults(run=draft)
x = q.add_parser("build"); x.add_argument("date"); x.add_argument("out"); x.set_defaults(run=build)
if __name__ == "__main__": a = p.parse_args(); a.run(a)
