#!/usr/bin/env python3
"""Burned-in subtitles in the brand's style.

  tools/subtitles.py draft <clip.mp4> <captions.txt>
      Transcribes the clip with word timings and writes a first draft: one caption per line,
      "start end text" (seconds in the clip). Proofread and edit it by hand (spelling, names,
      line breaks, timing) before burning. Whisper gets names and slang wrong ("free 99" ->
      "free-99", "market street" -> "Market Street").
  tools/subtitles.py burn <clean.mp4> <captions.txt> <out.mp4>
      Burns the captions into the clean (unsubtitled) render.

Style: "captions" in brands/<brand>/config.json, or the default in brand.py if there is none. Sizes and positions are pixels on a 1080x1920 frame; x, y is
the centre of the caption block (y=1250, about 65% down, stays clear of Instagram's caption area and the
buttons on the right). shadow is a hard drop shadow down-right in shadow_color, outline a border. margin is
the space left on each side.
A font file in brands/<brand>/fonts/ is used without installing it. burn stops if the font can't be found.
Needs an ffmpeg built with libass: the default one (Homebrew ffmpeg-full) has it.
"""
import sys, os, json, subprocess, tempfile, re, shutil
sys.path.insert(0, os.path.dirname(__file__)); from _common import *

FFMPEG_ASS = "ffmpeg"
def ass_color(h):   # "#RRGGBB" -> ASS &H00BBGGRR
    h = h.lstrip("#"); return f"&H00{h[4:6]}{h[2:4]}{h[0:2]}".upper()
CAP = brand_config()["captions"]
STYLE = (f"Style: BC,{CAP['font']},{CAP['size']},{ass_color(CAP['color'])},{ass_color(CAP['color'])},"
         f"{ass_color(CAP['outline_color'])},{ass_color(CAP['shadow_color'])},"
         f"0,0,0,0,100,100,0,0,1,{CAP['outline']},{CAP['shadow']},5,{CAP['margin']},{CAP['margin']},0,1")
POS = r"{\pos(%d,%d)}" % (CAP["x"], CAP["y"])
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

def burn(clean, captions, out):
    lines = [l.rstrip("\n") for l in open(captions) if l.strip() and not l.startswith("#")]
    ass = os.path.join(tempfile.mkdtemp(), "subs.ass")
    with open(ass, "w") as f:
        f.write("[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\nWrapStyle: 0\nScaledBorderAndShadow: yes\n\n")
        f.write("[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n")
        f.write(STYLE + "\n\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
        for l in lines:
            a, b, text = l.split(" ", 2)
            f.write(f"Dialogue: 0,{ts(float(a))},{ts(float(b))},BC,,0,0,0,,{POS}{text}\n")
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
