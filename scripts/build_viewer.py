#!/usr/bin/env python3
"""Build waveform data for output/diff-viewer.html (the before/after review page).

Reads <project>/edits.json, decodes each before/after file with ffmpeg (read
only) and writes output/viewer/data.js. Originals are copied (never modified)
to output/viewer/media/ in a browser-playable form. Needs numpy + ffmpeg.

Usage:  python build_viewer.py <project> [--edits FILE] [--ffmpeg PATH]

edits.json (times in seconds on the ORIGINAL timeline, paths relative to <project>):
{
  "songs": [{
    "id": "08", "title": "08 - Song title",
    "before": "Song title.mp3",
    "after": "output/08 - Song title (edited).mp3",
    "project": "output/projects/08 - Song title (edited v3).aup3",
    "edits": [
      {"type": "cut", "start": 0.0, "end": 5.1, "label": "Removed silence at the start"},
      {"type": "cut", "start": 207.385, "end": 234.25, "label": "Cut 3:27.4-3:54.25 (15 bars)"},
      {"type": "fadeout", "start": 315.0, "end": 352.7, "label": "Exponential fade out 5:15-5:52.7"}
    ]}]
}
types: cut (removed), fadeout, fadein. The viewer maps cut time ranges between timelines.
"""
import argparse
import base64
import json
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import numpy as np

RATE = 16000          # decode rate for peaks only (playback uses the real files)
BIN_SEC = 0.01        # 10 ms per peak bin
BIN = int(RATE * BIN_SEC)


def decode(ffmpeg: str, path: Path) -> np.ndarray:
    out = subprocess.run(
        [ffmpeg, "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(RATE), "-f", "f32le", "-"],
        check=True, capture_output=True,
    ).stdout
    return np.frombuffer(out, dtype="<f4")


def peaks(samples: np.ndarray) -> dict:
    n = len(samples) // BIN
    if len(samples) % BIN:
        samples = np.pad(samples, (0, BIN - len(samples) % BIN))
        n += 1
    frames = samples.reshape(n, BIN)
    def enc(a):
        q = np.clip(np.round(a * 127), -127, 127).astype(np.int8)
        return base64.b64encode(q.tobytes()).decode("ascii")
    rms = np.sqrt(np.mean(frames.astype(np.float64) ** 2, axis=1))
    # RMS as dBFS (-80..0) in one unsigned byte, so quiet fade tails keep resolution
    db = 20 * np.log10(np.maximum(rms, 1e-4))
    rms_q = np.clip(np.round((db + 80) / 80 * 255), 0, 255).astype(np.uint8)
    return {
        "duration": round(len(samples) / RATE, 3),
        "bins": int(n),
        "min": enc(frames.min(axis=1)),
        "max": enc(frames.max(axis=1)),
        "rmsDb": base64.b64encode(rms_q.tobytes()).decode("ascii"),
    }


PLAYABLE = {".mp3", ".wav", ".flac", ".ogg", ".opus", ".m4a"}


def browser_copy(ffmpeg: str, src: Path, media: Path) -> Path:
    """Copy (or, for odd formats, transcode) an original so a browser can play it."""
    suffix = src.suffix.lower()
    if suffix in PLAYABLE:
        dst = media / f"{src.stem} (original){suffix}"
    elif suffix in (".mpeg", ".mpg", ".mp2"):
        dst = media / f"{src.stem} (original).mp3"       # MPEG audio: only the extension is unusual
    else:
        dst = media / f"{src.stem} (original).mp3"
        if not dst.exists():
            subprocess.run([ffmpeg, "-v", "error", "-y", "-i", str(src), "-c:a", "libmp3lame", "-b:a", "320k", str(dst)],
                           check=True)
        return dst
    if not dst.exists() or dst.stat().st_size != src.stat().st_size:
        shutil.copyfile(src, dst)              # read original, write copy
    return dst


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project")
    ap.add_argument("--edits", help="default: <project>/edits.json")
    ap.add_argument("--ffmpeg", default=shutil.which("ffmpeg") or "ffmpeg")
    args = ap.parse_args()
    root = Path(args.project).resolve()
    ffmpeg = args.ffmpeg
    edits = Path(args.edits).resolve() if args.edits else root / "edits.json"
    if not edits.exists():
        sys.exit(f"{edits} not found (init_project.py creates it)")
    cfg = json.loads(edits.read_text(encoding="utf-8"))
    viewer = root / "output" / "diff-viewer.html"
    if not viewer.exists():
        asset = Path(__file__).resolve().parent.parent / "assets" / "diff-viewer.html"
        if asset.exists():
            shutil.copyfile(asset, viewer)
    out_dir = root / "output" / "viewer"
    media = out_dir / "media"
    media.mkdir(parents=True, exist_ok=True)

    songs = []
    for s in cfg["songs"]:
        before = root / s["before"]
        after = root / s["after"]
        copy = browser_copy(ffmpeg, before, media)
        b, a = decode(ffmpeg, before), decode(ffmpeg, after)
        songs.append({
            "id": s["id"],
            "title": s["title"],
            "project": s.get("project"),
            "edits": s["edits"],
            "before": {"src": "viewer/media/" + copy.name, "file": s["before"], **peaks(b)},
            "after": {"src": Path(s["after"]).relative_to("output").as_posix(), "file": s["after"], **peaks(a)},
        })
        print(f"{s['id']}: before {songs[-1]['before']['duration']}s, after {songs[-1]['after']['duration']}s")

    data = {"generated": datetime.now().isoformat(timespec="seconds"), "binSec": BIN_SEC, "songs": songs}
    (out_dir / "data.js").write_text("window.VIEWER_DATA = " + json.dumps(data) + ";\n", encoding="utf-8")
    print("wrote", out_dir / "data.js")


if __name__ == "__main__":
    main()
