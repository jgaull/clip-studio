#!/usr/bin/env python3
"""Can the cutting tools use this recording? They assume 1920x1080 landscape at about 30 fps.
Anything else would come out at the wrong speed or badly cropped, so stop with a reason instead. normalize.py makes a file fit.
Usage: tools/source-check.py <video>   (exit 0 = fine)"""
import json, subprocess, sys
r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                    "stream=width,height,avg_frame_rate:stream_side_data=rotation", "-of", "json", sys.argv[1]],
                   capture_output=True, text=True)
try: s = json.loads(r.stdout)["streams"][0]
except (ValueError, LookupError): sys.exit(f"can't read a video stream in {sys.argv[1]}: {r.stderr.strip()}")
n, d = (int(x) for x in s["avg_frame_rate"].split("/")); fps = n / d if d else 0
rot = next((abs(int(x["rotation"])) % 180 for x in s.get("side_data_list", []) if "rotation" in x), 0)
bad = []
if (s["width"], s["height"]) != (1920, 1080) or rot: bad.append(f"{s['width']}x{s['height']}{' rotated' if rot else ''}, not 1920x1080 landscape")
if not 28.5 <= fps <= 31: bad.append(f"{fps:.2f} fps, not about 30")
if bad: sys.exit("source format not supported: " + "; ".join(bad) + " (tools/normalize.py fixes most of these)")
