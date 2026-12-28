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

if __name__ == "__main__":
    wav, text = sys.argv[1], spell(sys.argv[2])
    if not text: print("[]"); sys.exit()
    import whisperx
    audio = whisperx.load_audio(wav)
    model, meta = whisperx.load_align_model("en", "cpu")
    r = whisperx.align([{"text": text, "start": 0.0, "end": len(audio) / 16000}], model, meta, audio, "cpu")
    print(json.dumps([[w["word"], w.get("start"), w.get("end")] for s in r["segments"] for w in s["words"]]))
