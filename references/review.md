# Review: before/after viewer, phone page, listening loop

The listener decides by ear. Make every version and every option easy to hear,
next to the original, on whatever device they use.

## Contents
1. edits.json
2. Diff viewer
3. Phone / tablet page
4. Serving (this computer or the local network)
5. The review loop

## 1. edits.json
`<project>/edits.json` is the single record of what was done, on the ORIGINAL
timeline. Schema and an example are in the docstring of
`scripts/build_viewer.py`. Edit types: `cut` (removed range), `fadeout`, `fadein`.
Update it with every new version (the current project path too).

## 2. Diff viewer
```bash
python scripts/build_viewer.py <project>      # writes output/viewer/data.js (needs numpy + ffmpeg)
```
`output/diff-viewer.html` shows, per song: Before (original), After (edited,
aligned to the original timeline; cut parts hatched red), Overlay, and Level
change (after - before, dB). A song tab per entry; a chip per edit.
- Space play/pause; **1/2 or S switch original/edited at the same musical point**;
  arrows +/-5 s; wheel zoom, drag pan, click seek; F fit; click a chip to zoom
  to that edit; "Loop selected edit" for repeated A/B listening.
- It must be served over HTTP with Range support (scripts/serve.py); opening the
  file directly may block audio or seeking in some browsers.

## 3. Phone / tablet page
```bash
python scripts/build_index.py <project>       # writes output/index.html (standard library only)
```
Lists preview sets (newest first, grouped by "<song-id> <set>") and the edited
songs, each with a player and a **Download** link; one plays at a time; links to
the viewer. Rebuild after every new preview or export.

## 4. Serving
```bash
python scripts/serve.py <project>/output                 # http://127.0.0.1:8765/ (this computer)
python scripts/serve.py <project>/output --lan           # http://<private-ip>:8766/ (same Wi-Fi)
```
- Run it in the background and tell the user the URL.
- `--lan` refuses public addresses. Ask before exposing files on a network,
  mention that anyone on that network can read `output/` while it runs, and
  stop it when review ends. If the phone cannot connect, the OS or antivirus
  firewall blocks inbound connections to Python: ask before changing firewall rules.
- When the agent session also offers a file-sending tool, send the finished
  MP3s directly too (useful on mobile).
- If the agent's built-in browser shows a stale or empty page, reload; check
  `window.VIEWER_DATA` and the network log before changing code.

## 5. The review loop
1. After each edit or option set: rebuild the viewer/page, then give the user
   the link plus one line per item: what changed, where (original time and
   edited time), and how to compare (which chip, which preview names).
2. Ask one concrete question per song ("Does the Song 08 join sound seamless?
   yes / describe"). Accept terse answers by option letter.
3. Feedback such as "few beats skipped", "still hearable", "too soft" maps to
   the recipes: beat-matched cut, end the fade before the event, stronger curve.
   Re-measure, render new options, repeat.
4. Keep superseded versions; the user may want to go back.
