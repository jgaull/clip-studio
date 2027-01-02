"""Forced alignment for words.py: known words -> each word's start and end, via WhisperX's wav2vec2 aligner.

Run with tools/.venv-align/bin/python (Python 3.12 + whisperx + num2words; see README "Word timing").
Usage: align.py <wav16k> <text>   ->  JSON [[word, start, end], ...] on stdout (times in s from the wav's start)
Numbers are spelled out first ("$7.20" -> "seven dollars and twenty cents"): the aligner only knows letters,
and left as digits it misplaced a whole line by seconds. If the speaker said it differently ("seven twenty"), those
words align loosely; the words around them are still right.
"""
import json, re, sys, os, warnings, logging
warnings.filterwarnings("ignore"); logging.disable(logging.WARNING)
from num2words import num2words

def say(n):
    return num2words(int(n)).replace("-", " ").replace(",", "")

def spell(text):
    t = text.replace("%", " percent").replace("&", " and ")
    t = re.sub(r"\$(\d[\d,]*)\.(\d\d)\b", lambda m: f"{say(m[1].replace(',', ''))} dollars and {say(m[2])} cents", t)
    t = re.sub(r"\$(\d[\d,]*)", lambda m: f"{say(m[1].replace(',', ''))} dollars", t)
    t = re.sub(r"(\d+)x\b", lambda m: f"{say(m[1])} times", t)
    t = re.sub(r"\b(\d+)(st|nd|rd|th)\b", lambda m: num2words(int(m[1]), to="ordinal").replace("-", " "), t)
    t = re.sub(r"\d+\.\d+", lambda m: num2words(float(m[0])).replace("-", " "), t)
    t = re.sub(r"\d[\d,]*", lambda m: say(m[0].replace(",", "")), t)
    t = re.sub(r"[^A-Za-z' ]+", " ", t.replace("-", " "))
    return " ".join(t.split()).lower()

def batch(path):
    """align.py --batch <jobs.json>: [[wav, [word, ...]], ...] -> per job, each written word's start (None where not placed).
    A word that's spelled out as several ("65-plus") starts where its first part does. One model load for them all."""
    import whisperx
    model, meta = whisperx.load_align_model("en", "cpu"); out = []
    for wav, words in json.load(open(path)):
        parts = [spell(w).split() for w in words]; audio = whisperx.load_audio(wav)
        r = whisperx.align([{"text": " ".join(x for p in parts for x in p), "start": 0.0, "end": len(audio) / 16000}], model, meta, audio, "cpu")
        got = [w.get("start") for s in r["segments"] for w in s["words"]]; i = 0; row = []
        ok = len(got) == sum(map(len, parts))
        for p in parts: row.append(got[i] if ok and p else None); i += len(p)
        out.append(row)
    print(json.dumps(out))

def spans(path):
    """align.py --spans <jobs.json>: [[wav, text], ...] -> per job {words: [[word, start, end], ...], said: [[as written, how many of those words], ...]}.
    One model load for them all. said is empty where the two can't be matched up."""
    import whisperx
    model, meta = whisperx.load_align_model("en", "cpu"); out = []
    for wav, text in json.load(open(path)):
        said = [[w, len(spell(w).split())] for w in text.split()]; t = spell(text); audio = whisperx.load_audio(wav)
        r = whisperx.align([{"text": t, "start": 0.0, "end": len(audio) / 16000}], model, meta, audio, "cpu") if t else {"segments": []}
        got = [[w["word"], w.get("start"), w.get("end")] for s in r["segments"] for w in s["words"]]
        out.append({"words": got, "said": said if sum(n for _, n in said) == len(got) else []})
    print(json.dumps(out))

if __name__ == "__main__":
    if sys.argv[1] == "--spans": spans(sys.argv[2]); sys.exit()
    if sys.argv[1] == "--batch": batch(sys.argv[2]); sys.exit()
    wav, text = sys.argv[1], spell(sys.argv[2])
    if not text: print("[]"); sys.exit()
    import whisperx
    audio = whisperx.load_audio(wav)
    model, meta = whisperx.load_align_model("en", "cpu")
    r = whisperx.align([{"text": text, "start": 0.0, "end": len(audio) / 16000}], model, meta, audio, "cpu")
    print(json.dumps([[w["word"], w.get("start"), w.get("end")] for s in r["segments"] for w in s["words"]]))
