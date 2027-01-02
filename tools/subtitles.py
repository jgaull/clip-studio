#!/usr/bin/env python3
"""Burned-in subtitles in the brand's style.

  tools/subtitles.py draft <clip.mp4> <captions.txt>
      Transcribes the clip with word timings and writes a first draft: one caption per line,
      "start end text" (seconds in the clip). Proofread and edit it by hand (spelling, names,
      line breaks, timing) before burning. Whisper gets names and slang wrong ("free 99" ->
      "free-99", "market street" -> "Market Street").
  tools/subtitles.py burn <clean.mp4> <captions.txt> <out.mp4>
      Burns the captions into the clean (unsubtitled) render.

A caption whose text starts with {\\pos(x,y)} goes there instead of the brand's usual place.

Style: "captions" in brands/<brand>/config.json, or the default in brand.py if there is none. Sizes and positions are pixels on a 1080x1920 frame; x, y is
the centre of the caption block (y=1250, about 65% down, stays clear of Instagram's caption area and the
buttons on the right). shadow is a hard drop shadow down-right in shadow_color, outline a border. margin is
the space left on each side.
Two optional keys: highlight "#RRGGBB" puts a box behind each word as it's spoken, and words_per_caption shows
that many words at a time (split at burn, so the captions file stays in whole phrases). Either one times the
words with the aligner (tools/.venv-align).
highlight_text "#RRGGBB" colours the word being spoken instead of boxing it, timed the same way. uppercase true burns
everything in capitals; the captions file keeps its normal spelling.
Three more optional keys: glow "#RRGGBB" puts a soft glow behind the letters, glow_size is how far it reaches (default 24),
and thicken makes thin letters bolder by that many pixels a side.
A font file in brands/<brand>/fonts/ is used without installing it. burn stops if the font can't be found.
Needs an ffmpeg built with libass: the default one (Homebrew ffmpeg-full) has it.
"""
import sys, os, json, subprocess, tempfile, re, shutil
sys.path.insert(0, os.path.dirname(__file__)); from _common import *; import _cache

FFMPEG_ASS = "ffmpeg"
def ass_color(h):   # "#RRGGBB" -> ASS &H00BBGGRR
    h = h.lstrip("#"); return f"&H00{h[4:6]}{h[2:4]}{h[0:2]}".upper()
CAP = brand_config()["captions"]
STYLE = (f"Style: BC,{CAP['font']},{CAP['size']},{ass_color(CAP['color'])},{ass_color(CAP['color'])},"
         f"{ass_color(CAP['color'] if CAP.get('thicken') else CAP['outline_color'])},{ass_color(CAP['shadow_color'])},"
         f"0,0,0,0,100,100,0,0,1,{CAP.get('thicken') or CAP['outline']},{CAP['shadow']},5,{CAP['margin']},{CAP['margin']},0,1")
def glow_layers(event):
    """The layers behind a caption line for a brand with a glow: a wide one, a tight one, and a dark edge that keeps it readable."""
    if not CAP.get("glow"): return []
    g, n, k = ass_color(CAP["glow"])[4:], CAP.get("glow_size", 24), CAP.get("thicken", 0)
    _, start, end, *_, text = event.split(",", 9)
    look = lambda c, bord, blur: r"{\1c&H%s&\3c&H%s&\bord%g\blur%g\shad0}" % (c, c, bord + k, blur)
    return [f"Dialogue: 0,{start},{end},BC,,0,0,0,,{t}{text}" for t in
            (look(g, n * .4, n * .6), look(g, n * .12, n * .22), look(ass_color(CAP["outline_color"])[4:], 2, 1.5))]
POS = r"{\pos(%d,%d)}" % (CAP["x"], CAP["y"])
POS_TAG = r"\{\\pos\([^)]*\)\}"     # one caption can sit elsewhere: start its text with {\pos(540,270)}, to keep a sign in the picture readable
def place(text): return "" if re.search(POS_TAG, text) else POS
MAX_CHARS = CAP["max_chars"]   # 60 is about 2-3 lines at size 80 (~26 chars a line). Prefer a longer caption
                               # over splitting into one that flashes by.
MIN_DUR = 1.2       # don't split off a caption shorter than this
GAP_SPLIT = 0.6     # a pause this long starts a new caption
HOLD = 0.4          # how long a caption stays after its last word if nothing follows

def ts(t):
    t = max(0, t); return f"{int(t//3600)}:{int(t%3600//60):02d}:{t%60:05.2f}"

def draft(clip, out):
    tmp = tempfile.mkdtemp(); wav = os.path.join(tmp, "a.wav")
    subprocess.run(["ffmpeg","-v","error","-y","-i",clip,"-ac","1","-ar","16000",wav], check=True)
    subprocess.run([whisper(),"-m",MODEL,"-f",wav,"-l","en","-ml","1","-sow","-oj","-of",wav[:-4],"-np"], capture_output=True)
    j = json.load(open(wav[:-4] + ".json"))
    words = [(x["offsets"]["from"]/1000, x["offsets"]["to"]/1000, x["text"].strip())
             for x in j["transcription"] if x["text"].strip() and x["text"].strip() not in ("-",)]
    # 1) sentences (or stretches broken by a long pause)
    sents, cur = [], []
    for w in words:
        if cur and w[0] - cur[-1][1] > GAP_SPLIT: sents.append(cur); cur = []
        cur.append(w)
        if re.search(r"[.?!]$", w[2]): sents.append(cur); cur = []
    if cur: sents.append(cur)
    # 2) split long sentences at the most natural point: a comma, a pause, or before a
    #    conjunction, keeping the halves balanced; repeat until every caption fits
    CONJ = {"and","but","so","or","that","which","where","when","while","because","if","with","from","to"}
    def text(c): return " ".join(x[2] for x in c)
    def split(c):
        if len(text(c)) <= MAX_CHARS or len(c) < 4: return [c]
        best, bi = None, None
        for i in range(2, len(c) - 1):
            L, R = text(c[:i]), text(c[i:])
            if len(L) < 12 or len(R) < 12: continue
            if c[i][0] - c[0][0] < MIN_DUR or c[-1][1] - c[i][0] < MIN_DUR: continue
            s = 10 * max(0, c[i][0] - c[i-1][1]) + (3 if c[i-1][2].endswith(",") else 0) \
                + (1.5 if c[i][2].lower().strip(",.?!") in CONJ else 0) - 3 * abs(len(L) - len(R)) / len(text(c))
            if best is None or s > best: best, bi = s, i
        return [c] if bi is None else split(c[:bi]) + split(c[bi:])
    caps = [p for s in sents for p in split(s)]
    with open(out, "w") as f:
        for k, c in enumerate(caps):
            start = c[0][0]
            nxt = caps[k+1][0][0] if k + 1 < len(caps) else None
            end = nxt if nxt is not None and nxt - c[-1][1] < 1.0 else c[-1][1] + HOLD
            t = text(c)
            f.write(f"{start:.2f} {end:.2f} {t}\n")
    print(open(out).read())

def word_times(clip, caps):
    """[(start, end, text)] -> per caption, [(word, start, end)] in clip seconds, from the aligner."""
    tools = os.path.dirname(os.path.abspath(__file__)); vpy = os.path.join(tools, ".venv-align", "bin", "python")
    if not os.path.exists(vpy): sys.exit("highlight / words_per_caption need tools/.venv-align: see README, Word timing")
    env = dict(os.environ)
    env.setdefault("SSL_CERT_FILE", subprocess.run([vpy,"-m","certifi"], capture_output=True, text=True).stdout.strip())
    jobs, tmp = [], tempfile.mkdtemp()
    for k, (a, b, text) in enumerate(caps):
        wav = os.path.join(tmp, f"{k}.wav"); lead = min(a, 0.15)
        subprocess.run(["ffmpeg","-v","error","-y","-ss",f"{a-lead:.3f}","-i",clip,"-t",f"{b-a+lead+0.1:.3f}","-vn","-ac","1","-ar","16000",wav], check=True)
        jobs.append([wav, re.sub(r"\{.*?\}", "", text).replace("\\N", " ").split()])
    keys = [_cache.key("caption 1", _cache.file_hash(wav), words, _cache.code("align.py")) for wav, words in jobs]; found = [_cache.get("captions", k) for k in keys]
    new = [i for i, f in enumerate(found) if f is None]       # only captions whose sound or words changed are timed again
    if new:
        json.dump([jobs[i] for i in new], open(os.path.join(tmp, "jobs.json"), "w"))
        r = subprocess.run([vpy, os.path.join(tools, "align.py"), "--batch", os.path.join(tmp, "jobs.json")], capture_output=True, text=True, env=env)
        if r.returncode: sys.exit("align.py failed:\n" + r.stderr[-2000:])
        for i, got in zip(new, json.loads(r.stdout)): found[i] = got; _cache.put("captions", keys[i], got)
    out = []
    for (a, b, text), (_, words), got in zip(caps, jobs, found):
        lead = min(a, 0.15)
        if all(g is None for g in got[1:]) and len(got) > 1: print(f"note: words spaced evenly, not placed: {text}")
        ts_ = [None if g is None else min(max(g + a - lead, a), b) for g in got]
        ts_[0] = a
        for i in range(1, len(ts_)):          # a word the aligner couldn't place (a number, say) shares its neighbours' gap
            if ts_[i] is None:
                j = next((k for k in range(i, len(ts_)) if ts_[k] is not None), None)
                hi, n = (ts_[j], j - i + 1) if j is not None else (b, len(ts_) - i + 1)
                ts_[i] = ts_[i-1] + (hi - ts_[i-1]) / n
            ts_[i] = max(ts_[i], ts_[i-1])
        out.append([(w, ts_[i], ts_[i+1] if i + 1 < len(words) else b) for i, w in enumerate(words)])
    return out

def chunks(words, n):
    """Up to n words at a time, breaking after punctuation, with no single word left over if it can be helped."""
    phrases, cur = [], []
    for w in words:
        cur.append(w)
        if re.search(r"[,.?!]$", w[0]): phrases.append(cur); cur = []
    if cur: phrases.append(cur)
    merged = []                               # "you know what," + "right?": a lone word joins the phrase before it if it fits
    for p in phrases:
        if merged and len(p) == 1 and len(merged[-1]) < n: merged[-1] = merged[-1] + p
        else: merged.append(p)
    out = []
    for p in merged:
        k = -(-len(p) // n); q, r = divmod(len(p), k); i = 0
        for x in range(k): m = q + (x < r); out.append(p[i:i+m]); i += m
    i = 0                                     # a word or two that would only flash by joins its shorter neighbour, one word over n at most
    while i < len(out):
        c = out[i]; near = [j for j in (i-1, i+1) if 0 <= j < len(out) and len(out[j]) + len(c) <= n + 1]
        if c[-1][2] - c[0][1] < 0.35 and near:
            j = min(near, key=lambda j: len(out[j])); lo = min(i, j)
            out[lo:lo+2] = [out[lo] + out[lo+1]]; i = 0
        else: i += 1
    return out

def spoken_events(clean, caps):
    """Dialogue lines for a brand with highlight and/or words_per_caption."""
    hl, n, ev, lit = CAP.get("highlight"), CAP.get("words_per_caption"), [], CAP.get("highlight_text")
    up = str.upper if CAP.get("uppercase") else str
    for (a, b, text), words in zip(caps, word_times(clean, caps)):
        tags = "".join(re.findall(r"\{.*?\}", text)); at = place(text)
        pos = at or "".join(re.findall(POS_TAG, text))   # outside the f-string: nested quotes need Python 3.12
        for c in (chunks(words, n) if n else [words]):
            c = [(up(w), s, e) for w, s, e in c]; show = " ".join(w[0] for w in c)
            if lit:                           # the whole caption once per word; every word gets a colour tag, so nothing shifts as the colour moves
                for i, (_, s, e) in enumerate(c):
                    if ts(s) == ts(e): continue
                    t = " ".join(r"{\1c%s&}%s" % (ass_color(lit if j == i else CAP["color"]), x[0]) for j, x in enumerate(c))
                    ev.append(f"Dialogue: 1,{ts(s)},{ts(e)},BC,,0,0,0,,{at}{tags}{t}")
            else: ev.append(f"Dialogue: 1,{ts(c[0][1])},{ts(c[-1][2])},BC,,0,0,0,,{at}{tags}{show}")
            if hl:
                for i, (w, s, e) in enumerate(c):
                    if e - s < 0.01: continue
                    t = " ".join((r"{\3a&H00&}%s{\3a&HFF&}" % x[0]) if j == i else x[0] for j, x in enumerate(c))
                    ev.append(f"Dialogue: 0,{ts(s)},{ts(e)},HL,,0,0,0,,{pos}{{\\1a&HFF&\\3a&HFF&\\4a&HFF&}}{t}")
    return ev

def burn(clean, captions, out):
    lines = [l.rstrip("\n") for l in open(captions) if l.strip() and not l.startswith("#")]
    ass = os.path.join(tempfile.mkdtemp(), "subs.ass")
    with open(ass, "w") as f:
        f.write("[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\nWrapStyle: 0\nScaledBorderAndShadow: yes\n\n")
        f.write("[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n")
        if CAP.get("highlight"):              # same text and size, so its boxes land exactly behind the words
            f.write(f"Style: HL,{CAP['font']},{CAP['size']},&H00FFFFFF,&H00FFFFFF,{ass_color(CAP['highlight'])},&H00000000,"
                    f"0,0,0,0,100,100,0,0,3,{CAP.get('highlight_pad', 6)},0,5,{CAP['margin']},{CAP['margin']},0,1\n")
        f.write(STYLE + "\n\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
        spoken = CAP.get("highlight") or CAP.get("highlight_text") or CAP.get("words_per_caption")
        if spoken:
            f.write("\n".join(spoken_events(clean, [(float(a), float(b), t) for a, b, t in (l.split(" ", 2) for l in lines)])) + "\n")
        for l in ([] if spoken else lines):
            a, b, text = l.split(" ", 2)
            if CAP.get("uppercase"): text = re.sub(r"(\{.*?\}|\\N)|([^{\\]+)", lambda m: m[1] or m[2].upper(), text)
            event = f"Dialogue: 1,{ts(float(a))},{ts(float(b))},BC,,0,0,0,,{place(text)}{text}"
            f.write("\n".join(glow_layers(event) + [event]) + "\n")
    # a brand can carry its own font files in brands/<brand>/fonts/, so nobody has to install them; copied next to
    # subs.ass because a path with spaces or quotes breaks ffmpeg's filter syntax
    vf = f"subtitles={ass}"; fonts = os.path.join(brand_config()["home"], "fonts")
    if os.path.isdir(fonts):
        own = os.path.join(os.path.dirname(ass), "fonts"); os.mkdir(own); vf += f":fontsdir={own}"
        for x in os.listdir(fonts):
            if x.lower().endswith((".ttf", ".otf", ".ttc")): shutil.copy(os.path.join(fonts, x), own)
    # libass swaps in another font without an error when it can't find the one asked for, so check first
    log = subprocess.run([FFMPEG_ASS,"-hide_banner","-v","verbose","-f","lavfi","-i","color=s=108x192:d=600:r=1","-vf",vf,
                          "-f","null","-"], capture_output=True, text=True).stderr
    m = re.search(r"fontselect: \(.*?\) -> .*, ([^,\n]+)", log); plain = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())
    if not m or not plain(m[1]).startswith(plain(CAP["font"])):
        sys.exit(f"caption font {CAP['font']!r} not found (would use {m[1] if m else 'nothing'}): install it, or put the file in {fonts}/")
    subprocess.run([FFMPEG_ASS,"-v","error","-y","-i",clean,"-vf",vf,
                    "-c:v","libx264","-preset","medium","-crf","19","-pix_fmt","yuv420p","-profile:v","high",
                    "-c:a","copy","-movflags","+faststart",out], check=True)
    print("wrote", out)

if __name__ == "__main__":
    {"draft": draft, "burn": burn}[sys.argv[1]](*sys.argv[2:])
