#!/usr/bin/env python3
"""Build output/index.html: a phone-friendly page to play and download previews and edited songs.

Standard library only. Rebuild it after every new preview or export.

Usage: python build_index.py <project>

Lists output/previews/*.mp3 grouped by "<song-id> <set>" (the first two words of
the file name, newest set first) and output/* (edited).mp3. Each item has a
player and a Download link; only one player plays at a time. Links to
diff-viewer.html. Serve the output folder with serve.py.
"""
import html
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

root = Path(sys.argv[1]).resolve()
out = root / "output"


def items(folder: Path, pattern: str):
    return sorted(folder.glob(pattern), key=lambda p: p.name.lower())


def player(p: Path, label: str = None) -> str:
    rel = quote(p.relative_to(out).as_posix())
    name = html.escape(label or p.stem)
    return (f'<div class="item"><div class="name">{name} '
            f'<a class="dl" href="{rel}" download>Download</a></div>'
            f'<audio controls preload="none" src="{rel}"></audio></div>')


groups = []
prev = out / "previews"
# newest preview sets first: group by the word after "08 " (sustain / break / cut)
sets = {}
for p in items(prev, "*.mp3"):
    parts = p.stem.split(" ", 2)
    key = " ".join(parts[:2]) if len(parts) > 1 else p.stem
    sets.setdefault(key, []).append(p)
order = sorted(sets, key=lambda k: -max(f.stat().st_mtime for f in sets[k]))
for k in order:
    body = "".join(player(p, p.stem.split(" ", 2)[-1]) for p in sets[k])
    groups.append(f'<section><h2>Previews: {html.escape(k)}</h2><p class="hint">The join or fade is near 0:10 to 0:12.</p>{body}</section>')

edited = items(out, "* (edited).mp3")
if edited:
    groups.append("<section><h2>Edited songs</h2>" + "".join(player(p) for p in edited) + "</section>")

page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Song previews</title>
<style>
 body {{ margin:0; background:#0f1115; color:#d9dde5; font:16px/1.4 system-ui, sans-serif; }}
 header {{ padding:14px 16px; background:#171a21; border-bottom:1px solid #272c37; position:sticky; top:0; }}
 header h1 {{ margin:0; font-size:18px; }} header a {{ color:#5b8def; font-size:14px; }}
 main {{ padding:8px 12px 40px; max-width:720px; margin:0 auto; }}
 h2 {{ font-size:15px; margin:18px 4px 4px; color:#f5a623; }}
 .hint {{ margin:0 4px 8px; color:#8a93a6; font-size:13px; }}
 .item {{ background:#171a21; border:1px solid #272c37; border-radius:10px; padding:10px; margin:8px 0; }}
 .name {{ font-size:14px; margin-bottom:6px; word-break:break-word; }}
 audio {{ width:100%; }}
 .dl {{ float:right; color:#2ec4b6; font-size:13px; text-decoration:none; border:1px solid #2ec4b6; border-radius:6px; padding:1px 8px; }}
 .gen {{ color:#8a93a6; font-size:12px; }}
</style></head><body>
<header><h1>Song previews</h1>
<a href="diff-viewer.html">Open the before/after diff viewer</a> · <span class="gen">built {datetime.now():%Y-%m-%d %H:%M}</span></header>
<main>{''.join(groups)}</main>
<script>
 // play one at a time
 document.addEventListener('play', e => document.querySelectorAll('audio').forEach(a => {{ if (a !== e.target) a.pause(); }}), true);
</script>
</body></html>
"""
(out / "index.html").write_text(page, encoding="utf-8")
print("wrote", out / "index.html", "-", sum(len(v) for v in sets.values()), "previews,", len(edited), "edited songs")
