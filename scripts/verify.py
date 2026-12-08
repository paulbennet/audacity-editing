#!/usr/bin/env python3
"""Verify an exported song before showing it to the user.

Needs ffmpeg; `splice` and `beats` also need numpy (beats needs librosa too:
use the music-analysis venv python or `uv run --with librosa`).

Commands
  info   FILE...                         duration, sample rate, channels, codec
  levels FILE --at T [T ...] [--window 0.5]   mean dBFS at points (check fades reach silence)
  splice FILE --at T [--span 0.002]      click check: largest sample step at T vs the song's normal
                                          (a splice is clean when it is not above the 99.9th percentile)
  beats  BEFORE AFTER --at T [--shift S] beat spacing around a cut at T in the AFTER file,
         next to the same musical point (T + S) in the BEFORE file. S is the total
         time removed earlier than T (for example a trimmed lead-in), default 0.
         Across a good cut the AFTER spacing matches the BEFORE spacing.
Times accept seconds or m:ss(.sss).
"""
import argparse
import json
import re
import shutil
import subprocess
import sys


def t(s):
    s = str(s)
    if ":" in s:
        m, sec = s.rsplit(":", 1)
        return int(m) * 60 + float(sec)
    return float(s)


def ff(a):
    return a.ffmpeg


def probe(a, path):
    p = subprocess.run([ff(a), "-hide_banner", "-i", path], capture_output=True, text=True)
    txt = p.stderr
    dur = re.search(r"Duration: (\d+):(\d+):([\d.]+)", txt)
    st = re.search(r"Audio: (\w+).*?(\d+) Hz, (\w+)", txt)
    secs = int(dur[1]) * 3600 + int(dur[2]) * 60 + float(dur[3]) if dur else None
    return {"file": path, "duration_s": round(secs, 3) if secs else None,
            "codec": st[1] if st else None, "rate": int(st[2]) if st else None, "channels": st[3] if st else None}


def pcm(a, path, start, dur, sr=48000):
    import numpy as np
    raw = subprocess.run([ff(a), "-v", "error", "-ss", str(start), "-t", str(dur), "-i", path,
                          "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"], check=True, capture_output=True).stdout
    return np.frombuffer(raw, "<f4")


def cmd_info(a):
    for f in a.files:
        print(json.dumps(probe(a, f)))


def cmd_levels(a):
    for x in a.at:
        p = subprocess.run([ff(a), "-hide_banner", "-nostats", "-ss", str(t(x)), "-t", str(a.window), "-i", a.file,
                            "-af", "volumedetect", "-f", "null", "-"], capture_output=True, text=True)
        m = re.search(r"mean_volume: ([-\d.]+)", p.stderr)
        print(f"{x:>10}  {m[1] if m else '?':>7} dB")


def cmd_splice(a):
    import numpy as np
    at = t(a.at)
    y = pcm(a, a.file, max(0, at - 0.1), 0.2)
    d = np.abs(np.diff(y))
    i = int(min(0.1, at) * 48000)
    w = int(a.span * 48000)
    near, normal = d[max(0, i - w): i + w].max(), np.percentile(d, 99.9)
    print(f"splice @{at:.3f}s: largest step {near:.4f}, normal (99.9th pct) {normal:.4f} -> "
          f"{'clean' if near <= normal else 'POSSIBLE CLICK: listen, or use longer splice fades'}")


def cmd_beats(a):
    import numpy as np
    try:
        import librosa
    except ImportError:
        sys.exit("librosa missing: use the music-analysis venv python")
    out = []
    for label, f, c in (("before", a.before, t(a.at) + t(a.shift)), ("after", a.after, t(a.at))):
        s0 = max(0, c - 20)
        y = pcm(a, f, s0, 40, 22050)
        o = librosa.onset.onset_strength(y=y, sr=22050, hop_length=512)
        _, b = librosa.beat.beat_track(onset_envelope=o, sr=22050, hop_length=512, tightness=200)
        bt = librosa.frames_to_time(b, sr=22050, hop_length=512) + s0
        ibi = np.diff(bt)
        k = int(np.argmin(abs(bt - c)))
        out.append((label, ibi[max(0, k - 5): k + 5], ibi.std()))
    for label, gaps, sd in out:
        print(f"{label:7s} gaps around the cut: {' '.join(f'{g:.3f}' for g in gaps)} | sd {sd * 1000:.0f} ms")
    print("The AFTER gaps should look like BEFORE (same values; 23 ms steps are analysis rounding).")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ffmpeg", default=shutil.which("ffmpeg") or "ffmpeg")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("info"); p.add_argument("files", nargs="+")
    p = sub.add_parser("levels"); p.add_argument("file"); p.add_argument("--at", nargs="+", required=True)
    p.add_argument("--window", type=float, default=0.5)
    p = sub.add_parser("splice"); p.add_argument("file"); p.add_argument("--at", required=True)
    p.add_argument("--span", type=float, default=0.002)
    p = sub.add_parser("beats"); p.add_argument("before"); p.add_argument("after")
    p.add_argument("--at", required=True, help="cut time in the AFTER file")
    p.add_argument("--shift", default="0", help="seconds removed before the cut point (0 when the cut is the first edit)")
    a = ap.parse_args()
    globals()[f"cmd_{a.cmd}"](a)


if __name__ == "__main__":
    main()
