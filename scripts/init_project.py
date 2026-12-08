#!/usr/bin/env python3
"""Prepare a folder of songs for safe editing, and guard the originals.

Standard library only.

  init      Create the output layout, copy every original audio file to a work
            folder (edits only ever touch these copies), record SHA-256
            checksums of the originals, write an empty edits.json and copy the
            review viewer into output/.
  check     Verify that no original changed since init (exit 1 if one did).
  status    Show the layout, work copies and edit entries.

Usage:
  python init_project.py init   <project> [--work-dir DIR]
  python init_project.py check  <project>
  python init_project.py status <project>

Layout created inside <project>:
  edits.json                 edit log on the ORIGINAL timeline (drives the viewer)
  .audacity-editing/         originals.sha256, work-dir pointer
  output/                    edited MP3s (what the user listens to)
  output/lossless/           FLAC exports from Audacity (masters for merging)
  output/projects/           Audacity .aup3 projects, one per song version
  output/previews/           short option clips for listening tests
  output/_superseded/<id>-vN/ older exports, never deleted
  output/viewer/             viewer data + browser-playable copies of originals
  output/diff-viewer.html    before/after review page
"""
import argparse
import hashlib
import json
import shutil
import sys
import tempfile
from pathlib import Path

AUDIO = {".mp3", ".mpeg", ".mpg", ".wav", ".flac", ".m4a", ".aac", ".ogg", ".opus", ".wma", ".aif", ".aiff"}
STATE = ".audacity-editing"


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def originals(project: Path):
    return sorted(p for p in project.iterdir() if p.is_file() and p.suffix.lower() in AUDIO)


def init(project: Path, work_dir: str | None):
    songs = originals(project)
    if not songs:
        sys.exit(f"no audio files found directly in {project}")
    state = project / STATE
    state.mkdir(exist_ok=True)
    for sub in ("lossless", "projects", "previews", "_superseded", "viewer/media"):
        (project / "output" / sub).mkdir(parents=True, exist_ok=True)

    work = Path(work_dir) if work_dir else Path(tempfile.gettempdir()) / f"audacity-editing-{sha256_text(str(project))[:10]}"
    work.mkdir(parents=True, exist_ok=True)
    (state / "work-dir.txt").write_text(str(work.resolve()) + "\n", encoding="utf-8")

    sums = []
    for s in songs:
        digest = sha256(s)
        sums.append(f"{digest} *{s.name}")
        dst = work / s.name
        if not dst.exists() or sha256(dst) != digest:
            shutil.copy2(s, dst)          # read original, write copy
    (state / "originals.sha256").write_text("\n".join(sums) + "\n", encoding="utf-8")

    edits = project / "edits.json"
    if not edits.exists():
        edits.write_text(json.dumps({
            "_comment": "Times are seconds on the ORIGINAL timeline. Apply edits in Audacity from the end of the song "
                        "to the start. Paths are relative to this folder. Types: fadeout, fadein, cut.",
            "songs": []}, indent=2) + "\n", encoding="utf-8")

    viewer = Path(__file__).resolve().parent.parent / "assets" / "diff-viewer.html"
    if viewer.exists():
        shutil.copyfile(viewer, project / "output" / "diff-viewer.html")

    print(f"originals ({len(songs)}), checksummed in {state / 'originals.sha256'}:")
    for s in songs:
        print(f"  {s.name}")
    print(f"work copies: {work}")
    print("Import the WORK copies into Audacity, never the originals.")


def sha256_text(t: str) -> str:
    return hashlib.sha256(t.encode()).hexdigest()


def check(project: Path) -> bool:
    f = project / STATE / "originals.sha256"
    if not f.exists():
        sys.exit("not initialised: run init first")
    ok = True
    for line in f.read_text(encoding="utf-8").splitlines():
        digest, name = line.split(" *", 1)
        p = project / name
        good = p.exists() and sha256(p) == digest
        ok &= good
        print(f"{'OK     ' if good else 'CHANGED'} {name}")
    print("originals unchanged" if ok else "WARNING: an original file changed or is missing")
    return ok


def status(project: Path):
    state = project / STATE
    work = (state / "work-dir.txt").read_text(encoding="utf-8").strip() if (state / "work-dir.txt").exists() else "-"
    print(f"project: {project}\nwork dir: {work}")
    if Path(work).exists():
        for p in sorted(Path(work).iterdir()):
            print(f"  work copy: {p.name}")
    e = project / "edits.json"
    if e.exists():
        for s in json.loads(e.read_text(encoding="utf-8")).get("songs", []):
            print(f"  [{s['id']}] {s['title']}: {len(s['edits'])} edit(s) -> {s['after']}")
    for sub in ("output", "output/lossless", "output/projects", "output/previews"):
        d = project / sub
        if d.exists():
            files = [p.name for p in d.iterdir() if p.is_file()]
            print(f"  {sub}/: {len(files)} file(s)")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["init", "check", "status"])
    ap.add_argument("project")
    ap.add_argument("--work-dir")
    a = ap.parse_args()
    project = Path(a.project).expanduser().resolve()
    if a.command == "init":
        init(project, a.work_dir)
    elif a.command == "check":
        sys.exit(0 if check(project) else 1)
    else:
        status(project)


if __name__ == "__main__":
    main()
