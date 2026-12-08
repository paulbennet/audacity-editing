#!/usr/bin/env python3
"""Measure a song before deciding where and how to edit it.

Needs ffmpeg on PATH (or --ffmpeg) and Python packages numpy + librosa. The
music-analysis MCP venv already has both, so you can run:
  <servers-dir>/music-analysis/.venv/Scripts/python -I analyze.py ...   (Windows)
  <servers-dir>/music-analysis/.venv/bin/python   -I analyze.py ...     (macOS/Linux)
or: uv run --with librosa python analyze.py ...

Times accept seconds (207.4) or m:ss(.sss) (3:27.4). All reported times are on
the file's own timeline (ffmpeg); Audacity's timeline for MP3 can be ~20-50 ms
earlier because it removes the encoder delay. Beat-level choices are safe;
for sample-exact work measure the exported file.

Commands
  silence  FILE                         lead-in silence, music end, trailing silence
  levels   FILE --start A --end B [--step 1] [--window 1]   mean/peak dBFS per window
  beats    FILE [--start A --end B] [--near T ...]          tempo, beat grid, beats near T
  beatmap  FILE --start A --end B       per beat: drums, attack, vocal note, harmony
  pitch    FILE --start A --end B       vocal pitch per 0.5 s (find octave jumps, phrase ends)
  cutsearch FILE --cut-start A --cut-end B [--range 3.5]    beat-matched cut candidates
"""
import argparse
import shutil
import subprocess
import sys

import numpy as np

try:
    sys.stdout.reconfigure(encoding="utf-8")
except AttributeError:
    pass


def t(s: str) -> float:
    if ":" in str(s):
        m, sec = str(s).rsplit(":", 1)
        return int(m) * 60 + float(sec)
    return float(s)


def fmt(x: float) -> str:
    return f"{int(x // 60)}:{x % 60:06.3f}"


def decode(ffmpeg, path, start=0.0, dur=None, sr=22050):
    cmd = [ffmpeg, "-v", "error", "-ss", str(start)]
    if dur:
        cmd += ["-t", str(dur)]
    cmd += ["-i", path, "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"]
    raw = subprocess.run(cmd, check=True, capture_output=True).stdout
    return np.frombuffer(raw, dtype="<f4").copy()


def db(x):
    return 20 * np.log10(np.maximum(x, 1e-9))


def lib():
    try:
        import librosa
        return librosa
    except ImportError:
        sys.exit("librosa is missing: run with the music-analysis venv python, or `uv run --with librosa python ...`")


def cmd_silence(a):
    sr = 16000
    y = decode(a.ffmpeg, a.file, sr=sr)
    win = int(sr * 0.05)
    n = len(y) // win
    rms = db(np.sqrt(np.mean(y[: n * win].reshape(n, win) ** 2, axis=1)))
    loud = np.where(rms > a.threshold)[0]
    if not len(loud):
        print("file is silent at this threshold")
        return
    first, last = loud[0] * 0.05, (loud[-1] + 1) * 0.05
    dur = len(y) / sr
    print(f"duration        {fmt(dur)} ({dur:.3f} s)")
    print(f"music starts    {fmt(first)}  -> lead-in silence {first:.2f} s")
    print(f"music ends      {fmt(last)}  -> trailing silence {dur - last:.2f} s")
    print(f"(threshold {a.threshold} dBFS RMS over 50 ms; times on the file timeline)")


def cmd_levels(a):
    sr = 16000
    s0, s1 = t(a.start), t(a.end)
    y = decode(a.ffmpeg, a.file, s0, s1 - s0 + a.window, sr)
    print(f"{'time':>10}  {'mean dB':>8}  {'peak dB':>8}")
    x = s0
    while x <= s1 + 1e-6:
        seg = y[int((x - s0) * sr): int((x - s0 + a.window) * sr)]
        if len(seg):
            print(f"{fmt(x):>10}  {db(np.sqrt(np.mean(seg ** 2))):8.1f}  {db(np.max(np.abs(seg))):8.1f}")
        x += a.step


def beat_grid(librosa, y, sr, off, hop=512):
    oenv = librosa.onset.onset_strength(y=y, sr=sr, hop_length=hop)
    tempo, beats = librosa.beat.beat_track(onset_envelope=oenv, sr=sr, hop_length=hop, tightness=200)
    bt = librosa.frames_to_time(beats, sr=sr, hop_length=hop) + off
    return float(np.atleast_1d(tempo)[0]), beats, bt, oenv


def window(a, pad=0.0):
    s0 = max(0.0, t(a.start) - pad) if a.start else 0.0
    dur = (t(a.end) + pad - s0) if a.end else None
    return s0, dur


def cmd_beats(a):
    librosa = lib()
    s0, dur = window(a)
    y = decode(a.ffmpeg, a.file, s0, dur)
    tempo, _, bt, _ = beat_grid(librosa, y, 22050, s0)
    ibi = np.diff(bt)
    print(f"tempo {tempo:.1f} BPM | beat {np.median(ibi):.4f} s | bar(4) {4 * np.median(ibi):.3f} s | "
          f"beat spacing sd {ibi.std() * 1000:.0f} ms ({'steady' if ibi.std() < 0.02 else 'variable'})")
    for n in a.near or []:
        c = t(n)
        print(f"beats near {fmt(c)}: " + " ".join(fmt(b) for b in bt[np.abs(bt - c) < 3]))


def cmd_beatmap(a):
    librosa = lib()
    sr, hop = 22050, 512
    s0, dur = window(a, pad=10)
    y = decode(a.ffmpeg, a.file, s0, dur, sr)
    _, _, bt, _ = beat_grid(librosa, y, sr, s0, hop)
    H, P = librosa.effects.hpss(y, margin=2.0)
    perc = librosa.feature.rms(y=P, hop_length=hop)[0]
    harm = librosa.feature.rms(y=H, hop_length=hop)[0]
    pon = librosa.onset.onset_strength(y=P, sr=sr, hop_length=hop)
    f0, vf, _ = librosa.pyin(H, fmin=160, fmax=1100, sr=sr, frame_length=2048, hop_length=hop)
    ft = librosa.frames_to_time(np.arange(len(perc)), sr=sr, hop_length=hop) + s0
    print(f"{'beat':>10}  {'drums':>8}  {'attack':>6}  {'vocal':>9}  {'harmony':>8}")
    for k in np.where((bt >= t(a.start)) & (bt < t(a.end)))[0]:
        if k + 1 >= len(bt):
            break
        m = (ft >= bt[k]) & (ft < bt[k + 1])
        mv = m[: len(vf)]
        v = vf[mv]
        notes = f0[mv][v] if v.any() else []
        note = librosa.midi_to_note(int(round(np.median(librosa.hz_to_midi(notes)))), unicode=False) if len(notes) > 2 else "-"
        print(f"{fmt(bt[k]):>10}  {db(perc[m].mean()):6.1f}dB  {pon[m][:3].max():6.1f}  "
              f"{np.mean(v) if len(v) else 0:4.2f} {note:>4}  {db(harm[m].mean()):6.1f}dB")
    print("drums: percussive level (a drop = break, a rise with many hits = fill); attack: hit at the beat start;\n"
          "vocal: voiced fraction + median note; use it to find phrase ends, held notes and breaks.")


def cmd_pitch(a):
    librosa = lib()
    sr, hop = 22050, 256
    s0, s1 = t(a.start), t(a.end)
    y = decode(a.ffmpeg, a.file, s0, s1 - s0, sr)
    H, _ = librosa.effects.hpss(y, margin=2.0)
    f0, vf, _ = librosa.pyin(H, fmin=a.fmin, fmax=a.fmax, sr=sr, frame_length=2048, hop_length=hop)
    ft = librosa.frames_to_time(np.arange(len(f0)), sr=sr, hop_length=hop) + s0
    x = s0
    while x < s1:
        m = (ft >= x) & (ft < x + 0.5)
        v = f0[m][vf[m]]
        note = librosa.midi_to_note(int(round(np.median(librosa.hz_to_midi(v)))), unicode=False) if len(v) > 2 else "-"
        print(f"{fmt(x):>10}  {note:>4}  {np.median(v) if len(v) > 2 else 0:6.0f} Hz  voiced {np.mean(vf[m]):.2f}")
        x += 0.5


def cmd_cutsearch(a):
    librosa = lib()
    sr, hop, W = 22050, 512, 8
    S0, E0 = t(a.cut_start), t(a.cut_end)
    s0 = max(0.0, S0 - a.range - 30)
    y = decode(a.ffmpeg, a.file, s0, (E0 + a.range + 30) - s0, sr)
    _, beats, bt, oenv = beat_grid(librosa, y, sr, s0, hop)
    chroma = librosa.feature.chroma_cqt(y=y, sr=sr, hop_length=hop)
    mfcc = librosa.feature.mfcc(y=y, sr=sr, hop_length=hop, n_mfcc=20)
    feat = np.vstack([librosa.util.normalize(chroma, axis=0, norm=2),
                      librosa.util.normalize(mfcc[1:], axis=0, norm=2) * 0.7,
                      librosa.util.normalize(oenv[None, :], axis=1)])
    bs = librosa.util.normalize(librosa.util.sync(feat, beats, aggregate=np.mean), axis=0, norm=2)

    def sim(i, j):
        ia, jb = np.r_[i - W:i + W], np.r_[j - W:j + W]
        if ia.min() < 0 or jb.max() >= bs.shape[1]:
            return None
        return float(np.mean(np.sum(bs[:, ia] * bs[:, jb], axis=0)))

    rows = []
    for i in np.where(np.abs(bt - S0) <= a.range)[0]:
        for j in np.where(np.abs(bt - E0) <= a.range)[0]:
            s = sim(i, j)
            if s is None:
                continue
            n = j - i
            bonus = 0.04 * (n % 4 == 0) + 0.02 * (n % 8 == 0) + 0.01 * (n % 16 == 0)
            rows.append((s + bonus - 0.01 * (abs(bt[i] - S0) + abs(bt[j] - E0)), s, n, bt[i], bt[j]))
    rows.sort(reverse=True)
    beat = np.median(np.diff(bt))
    print(f"beat {beat:.4f} s; requested cut removes {(E0 - S0) / beat:.2f} beats "
          f"({'whole' if abs((E0 - S0) / beat - round((E0 - S0) / beat)) < 0.1 else 'NOT whole: the groove will stumble'})")
    print(" rank  score  match  beats   bars    cut start    cut end   removed")
    for k, (sc, s, n, b0, b1) in enumerate(rows[: a.top], 1):
        print(f"{k:5d}  {sc:.3f}  {s:.3f}  {n:5d}  {n / 4:5.2f}   {fmt(b0)}   {fmt(b1)}  {b1 - b0:7.3f}s")
    print("match = cosine similarity of 8 beats before and after each point (1.0 = identical).\n"
          "Prefer whole bars (beats % 4 == 0), ideally 16-bar phrases; then render previews and let the listener choose.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ffmpeg", default=shutil.which("ffmpeg") or "ffmpeg")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("silence"); p.add_argument("file"); p.add_argument("--threshold", type=float, default=-50)
    p = sub.add_parser("levels"); p.add_argument("file"); p.add_argument("--start", required=True)
    p.add_argument("--end", required=True); p.add_argument("--step", type=float, default=1.0)
    p.add_argument("--window", type=float, default=1.0)
    p = sub.add_parser("beats"); p.add_argument("file"); p.add_argument("--start"); p.add_argument("--end")
    p.add_argument("--near", nargs="*")
    p = sub.add_parser("beatmap"); p.add_argument("file"); p.add_argument("--start", required=True)
    p.add_argument("--end", required=True)
    p = sub.add_parser("pitch"); p.add_argument("file"); p.add_argument("--start", required=True)
    p.add_argument("--end", required=True); p.add_argument("--fmin", type=float, default=160)
    p.add_argument("--fmax", type=float, default=1100)
    p = sub.add_parser("cutsearch"); p.add_argument("file"); p.add_argument("--cut-start", required=True)
    p.add_argument("--cut-end", required=True); p.add_argument("--range", type=float, default=3.5)
    p.add_argument("--top", type=int, default=12)
    a = ap.parse_args()
    globals()[f"cmd_{a.cmd}"](a)


if __name__ == "__main__":
    main()
