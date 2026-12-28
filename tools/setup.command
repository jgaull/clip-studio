#!/bin/bash
# Install what the clip tools need on a Mac. Safe to run again: it only adds what's missing.
#   tools/setup.command --check    report only, change nothing
#   tools/setup.command            install (about 3.5 GB of downloads the first time)
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; T="$ROOT/tools"; CHECK=""; [ "${1:-}" = "--check" ] && CHECK=1
MISSING=0
have(){ echo "ok       $1"; }
need(){ echo "MISSING  $1"; MISSING=$((MISSING+1)); }
die(){ echo "!!! STOPPED: $*"; echo "STATUS: FAILED"; exit 1; }
for b in /opt/homebrew/bin/brew /usr/local/bin/brew; do [ -x "$b" ] && eval "$("$b" shellenv)" && break; done
py312(){ for p in python3.12 /usr/local/bin/python3.12 /opt/homebrew/bin/python3.12; do command -v "$p" && return; done; return 1; }
assctl(){ case "$(ffmpeg -hide_banner -filters 2>/dev/null)" in *' subtitles '*) return 0;; esac; return 1; }   # not a pipe to grep -q: pipefail would report a false failure

if command -v brew >/dev/null; then have "Homebrew"; else need "Homebrew (install it from https://brew.sh, then run this again)"; [ -n "$CHECK" ] || die "Homebrew is needed first"; fi
if command -v ffmpeg >/dev/null && assctl; then have "ffmpeg with captions support"; else need "ffmpeg-full"
  [ -n "$CHECK" ] || { brew install ffmpeg-full && brew link --force ffmpeg-full && assctl; } || die "ffmpeg"; fi
if command -v whisper-cli >/dev/null; then have "whisper.cpp"; else need "whisper-cpp"; [ -n "$CHECK" ] || brew install whisper-cpp || die "whisper-cpp"; fi
if py312 >/dev/null; then have "Python 3.12"; else need "python@3.12"; [ -n "$CHECK" ] || brew install python@3.12 || die "python"; fi
MODEL="$T/models/ggml-large-v3-turbo.bin"
if [ -s "$MODEL" ]; then have "whisper model"; else need "whisper model (1.6 GB, huggingface.co/ggerganov/whisper.cpp)"
  [ -n "$CHECK" ] || { curl -L --fail -o "$MODEL.part" "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-large-v3-turbo.bin" && mv "$MODEL.part" "$MODEL"; } || die "whisper model"; fi
venv(){ # name, import test
  if [ -x "$T/$1/bin/python" ] && "$T/$1/bin/python" -c "import importlib.util as u,sys; sys.exit(not all(u.find_spec(m) for m in '$2'.split()))" 2>/dev/null; then have "tools/$1 ($3)"
  else need "tools/$1 ($3)"
    [ -n "$CHECK" ] || { "$(py312)" -m venv "$T/$1" && "$T/$1/bin/python" -m pip install -q -r "$T/requirements${1#.venv}.txt"; } || die "tools/$1"; fi; }
venv .venv "numpy ai_edge_litert" "sound detection"
venv .venv-align "whisperx num2words opentimelineio" "word timing and timelines"
if command -v cloudflared >/dev/null; then have "cloudflared"; else echo "optional cloudflared (only for posting through Metricool): brew install cloudflared"; fi
if command -v yt-dlp >/dev/null; then have "yt-dlp"; else echo "optional yt-dlp (only for downloading VODs): brew install yt-dlp"; fi
echo; if [ -n "$CHECK" ]; then echo "$MISSING missing"; [ $MISSING -eq 0 ]; else echo "STATUS: DONE"; fi
