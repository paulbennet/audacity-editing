#!/usr/bin/env python3
"""Render short listening clips of edit OPTIONS before doing the real edit in Audacity.

ffmpeg only (no Python packages). Clips are for choosing by ear; the final edit is
still made in Audacity. Each clip has CONTEXT seconds before the event, so the
event is always near 0:CONTEXT in every clip, which makes A/B listening easy.

Name clips "<song-id> <set> <option> - <description>.mp3" (for example
"08 cut B - 16 bars 3.25.612-3.54.265.mp3"). build_index.py groups them by
"<song-id> <set>". Avoid ':' in file names (not allowed on Windows).

Commands
  cut    FILE --start A --end B [--context 12] [--xfade 0.03] [--lead 0.015]
         Remove A..B with an equal-power crossfade. --lead moves both points
         slightly BEFORE the beat so the drum attack after the join stays whole.
  fade   FILE --start A --end B [--curve exp] [--context 10]
         Fade out A..B, then silence. Curves: exp (matches Audacity ExponentialOut
         closely), tri (linear), qsin, log, ...
  break  FILE --fade-start A --fade-end B --pause SEC --resume C [--fadein SEC] [--context 10]
         Fade out A..B, insert SEC of silence, resume at C with a short fade-in.
         Keep (B - A) + pause a whole number of bars so the new part lands on the beat.

Common: -o/--out PATH (required), --ffmpeg PATH, --bitrate 256k
Times accept seconds or m:ss(.sss).
"""
import argparse
import shutil
import subprocess
import sys


def t(s):
    s = str(s)
    if ":" in s:
        m, sec = s.rsplit(":", 1)
        return int(m) * 60 + float(sec)
    return float(s)


def run(a, graph):
    cmd = [a.ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", a.file, "-filter_complex", graph,
           "-ar", "48000", "-c:a", "libmp3lame", "-b:a", a.bitrate, a.out]
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode:
        sys.exit(p.stderr)
    print(f"wrote {a.out}")


def cmd_cut(a):
    s, e = t(a.start) - a.lead, t(a.end) - a.lead
    graph = (f"[0]atrim={max(0, s - a.context)}:{s},asetpts=PTS-STARTPTS[a];"
             f"[0]atrim={e}:{e + a.context},asetpts=PTS-STARTPTS[b];"
             f"[a][b]acrossfade=d={a.xfade}:c1=qsin:c2=qsin")
    run(a, graph)
    print(f"join at 0:{min(a.context, s):.1f}; removed {e - s:.3f} s")


def cmd_fade(a):
    s, e = t(a.start), t(a.end)
    c0 = max(0, s - a.context)
    graph = f"[0]atrim={c0}:{e + 2},asetpts=PTS-STARTPTS,afade=t=out:st={s - c0}:d={e - s}:curve={a.curve}"
    run(a, graph)
    print(f"fade at 0:{s - c0:.1f} for {e - s:.2f} s")


def cmd_break(a):
    fs, fe, r = t(a.fade_start), t(a.fade_end), t(a.resume) - a.lead
    c0 = max(0, fs - a.context)
    graph = (f"[0]atrim={c0}:{fe},asetpts=PTS-STARTPTS,afade=t=out:st={fs - c0}:d={fe - fs}:curve={a.curve}[a];"
             f"aevalsrc=0|0:d={a.pause}:s=48000:c=stereo[p];"
             f"[0]atrim={r}:{r + a.context},asetpts=PTS-STARTPTS,aresample=48000,"
             f"afade=t=in:d={a.fadein}:curve=qsin[b];"
             f"[a]aresample=48000[a2];[a2][p][b]concat=n=3:v=0:a=1")
    run(a, graph)
    print(f"fade 0:{fs - c0:.1f}-0:{fe - c0:.1f}, new part at 0:{fe - c0 + a.pause:.1f}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ffmpeg", default=shutil.which("ffmpeg") or "ffmpeg")
    ap.add_argument("--bitrate", default="256k")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("cut", "fade", "break"):
        p = sub.add_parser(name)
        p.add_argument("file")
        p.add_argument("-o", "--out", required=True)
        p.add_argument("--context", type=float, default=12 if name == "cut" else 10)
    c = sub.choices
    c["cut"].add_argument("--start", required=True); c["cut"].add_argument("--end", required=True)
    c["cut"].add_argument("--xfade", type=float, default=0.03); c["cut"].add_argument("--lead", type=float, default=0.015)
    c["fade"].add_argument("--start", required=True); c["fade"].add_argument("--end", required=True)
    c["fade"].add_argument("--curve", default="exp")
    b = c["break"]
    b.add_argument("--fade-start", required=True); b.add_argument("--fade-end", required=True)
    b.add_argument("--pause", type=float, required=True); b.add_argument("--resume", required=True)
    b.add_argument("--fadein", type=float, default=0.44); b.add_argument("--curve", default="exp")
    b.add_argument("--lead", type=float, default=0.015)
    a = ap.parse_args()
    globals()[f"cmd_{a.cmd}"](a)


if __name__ == "__main__":
    main()
