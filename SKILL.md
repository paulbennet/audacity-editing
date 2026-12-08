---
name: audacity-editing
description: Set up and run AI-driven song and audio editing in Audacity 3.7 through the Audacity MCP server - install/verify the editor, pinned local MCP servers and tools on a new machine or agent, prepare a song folder, measure (silence, levels, beats, vocal pitch), plan fades, trims and beat-matched cuts, apply them in Audacity, export, verify, and review before/after in a browser or on a phone. Use this skill whenever the user wants to edit, trim, fade, cut, shorten, clean up, compare or merge songs or audio with Audacity, mentions Audacity MCP / mod-script-pipe, gives timestamps like "fade out from 6:18" or "cut 3:27 to 3:54", asks to set up Audacity + Claude/Codex, or wants to preview/compare edits - even if they do not say "skill" or "MCP".
license: MIT (see LICENSE.txt)
compatibility: Audacity 3.7.8 or 3.7.9 (not 4.x), Node.js 24.21+, uv, ffmpeg, Python 3.10+. Agent must run on the same machine and OS user as Audacity. Windows tested; macOS/Linux supported with manual Audacity start.
metadata:
  version: "2.0"
  mcp-server: "@gizmos-quest/audacity-mcp 0.1.0 (pinned, audited)"
  analyzer: "mcp_local_music_analysis 0.1.0 (pinned, hash-locked)"
---

# Audacity editing

Edit songs in Audacity through its scripting pipe, safely and by ear. The agent
measures, proposes, edits and verifies; the listener decides.

Paths below are relative to this skill's folder (`scripts/...`,
`references/...`). Run scripts with `python <skill>/scripts/<name>.py`;
analysis scripts need numpy + librosa: use the analyzer venv python
(`<servers-dir>/music-analysis/.venv/{Scripts|bin}/python -I`).

## Non-negotiables (and why)
1. **Originals are read-only.** Edit only work copies; check checksums after
   every export (`init_project.py check`). A lost original cannot be recovered.
2. **Times come from the original file.** Apply several edits from the **end of
   the song toward the start** so every time stays valid without arithmetic.
3. **Cuts land on the beat and remove whole bars.** Otherwise the groove
   stumbles, even with a clean splice. Prefer phrase boundaries.
4. **Preview musical choices, let the listener pick.** Render 2-4 short options
   instead of guessing; build the chosen one exactly.
5. **One Audacity call at a time; no undo for scripted effects.** Redo from the
   work copy or the last saved project, never by blind retry.
6. **Never overwrite results.** New project per version; old exports go to
   `output/_superseded/`.
7. **Pinned, audited tools only.** No `npx -y`, no unpinned `uvx`. Re-audit
   before any version change (references/security.md).
8. **No personal data in tool calls to outside services.** Audio stays local.

## Phase 0 - Is the machine ready?
```bash
python scripts/doctor.py [--servers-dir ~/mcp-servers]
```
READY plus MCP tools present in this session (`audacity_status` callable) ->
go to Phase 2. Otherwise do Phase 1. If the MCP tools are missing but doctor is
READY, the servers are not registered or the session started before
registration: register, then ask the user to start a new session.

## Phase 1 - Setup (new machine, new agent)
Follow references/setup.md; in short:
1. Prerequisites: Node.js >= 24.21, uv, ffmpeg (+ffprobe), Python 3.10+.
2. Audacity **3.7.9**, pinned (package managers default to 4.x, which has no
   pipe). Preferences: English UI, mod-script-pipe Enabled, update check off;
   restart Audacity.
3. `python scripts/install_mcp_servers.py --dir ~/mcp-servers [--system-certs]`
   (pinned local installs; `--system-certs` behind HTTPS-inspecting antivirus/proxy).
4. Register with the printed commands (Claude Code: user scope; Codex: plus
   timeouts in config.toml). One agent on the pipe at a time.
5. Install this skill folder for each agent (setup.md section 5).
6. New session -> `audacity_status` (read-only smoke test) -> `doctor.py` READY.
Ask before: installing or upgrading software, changing firewall/certificates,
editing agent config files. Report what changed.

## Phase 2 - Initialise the song project
```bash
python scripts/init_project.py init "<folder with the songs>"
```
Creates `output/{lossless,projects,previews,_superseded,viewer}`, copies the
originals to a work folder (import these, never the originals), records
SHA-256 checksums, writes `edits.json` and `output/diff-viewer.html`.
Collect the edit list from the user (or a notes file in the folder), with song
ids/titles and times.

## Phase 3 - Measure before deciding
```bash
python scripts/verify.py info <file>                       # real length, rate
python scripts/analyze.py silence <file>                   # lead-in, music end, tail
python scripts/analyze.py levels <file> --start A --end B  # loudness over time
python scripts/analyze.py beats <file> --near A B          # tempo, beat grid
python scripts/analyze.py cutsearch <file> --cut-start A --cut-end B
python scripts/analyze.py beatmap <file> --start A --end B # drums/fills/breaks/vocal per beat
python scripts/analyze.py pitch <file> --start A --end B   # octave jumps, phrase ends
```
Check each requested time against the length. Raise problems as questions
with numbers and options (time past the end; "fade from X" far before the
music end; a cut that removes a fraction of a beat).

## Phase 4 - Plan; preview the musical choices
Use references/editing-recipes.md:
- Fade-out: exponential, ending where the music ends; end it before any event
  that would still be heard (octave jump, new phrase).
- Silence: trim digital lead-in silence (keep ~50 ms), last.
- Cut: whole bars on the beat grid, 15 ms before the beat, 5 ms splice fades;
  if still felt, offer break or sustain transitions.
- For each musical choice render options:
  `python scripts/preview.py cut|fade|break <work copy> ... -o "output/previews/<id> <set> <option> - <desc>.mp3"`,
  then `build_index.py` and share (Phase 7). Mark one option as recommended.

## Phase 5 - Edit in Audacity (MCP)
Details and the tool sequence: references/audacity-mcp.md. Per song:
1. `audacity_fresh` (new `backupTo` path) -> handle the crash-recovery dialog
   (`audacity_dialogs` close, `audacity_launch`) -> `audacity_status` empty.
2. `audacity_import` the work copy; `SetProject Rate=<source rate>`; note the end time.
3. Apply edits **end -> start**: fade (`audacity_select` + `AdjustableFade
   PRESET=ExponentialOut`), tail silence/delete, cuts (splice fades + delete),
   leading-silence delete last. Check `audacity_status` length after each cut.
4. `audacity_project save` -> `output/projects/<id> - <title> (edited vN).aup3`.
5. Move old exports to `output/_superseded/<id>-v<N-1>/`;
   `audacity_export` -> `output/lossless/<id> - <title> (edited).flac`.
6. `ffmpeg -i <flac> -c:a libmp3lame -b:a 320k "output/<id> - <title> (edited).mp3"`.

## Phase 6 - Verify
```bash
python scripts/verify.py info <flac> <mp3>                 # expected length, source rate
python scripts/verify.py levels <flac> --at <fade points>  # fade reaches silence
python scripts/verify.py splice <flac> --at <join>         # no click
python scripts/verify.py beats <original> <flac> --at <join> [--shift S]   # groove intact
python scripts/init_project.py check <project>             # originals unchanged
```
Fix and re-verify before showing anything. Say plainly what was checked.

## Phase 7 - Review with the listener
references/review.md. Update `edits.json` (original timeline, current project
path), then:
```bash
python scripts/build_viewer.py <project>
python scripts/build_index.py <project>
python scripts/serve.py <project>/output            # or --lan for a phone (ask first)
```
Give the link, one line per change (original time -> edited time), and one
concrete question per song. Send the MP3s directly too when the session can
send files. Iterate on feedback with the recipes; keep every version.

## Phase 8 - Merge (when asked)
The listener picks and orders the songs. Join the FLAC masters with matched
loudness and chosen gaps/crossfades (editing-recipes.md section 8); preview
the joins; export FLAC + MP3.

## Reference files
- references/setup.md - install, pin, configure, register, troubleshoot
- references/security.md - audit procedure and findings for the pinned servers
- references/audacity-mcp.md - tool sequences, dialogs, rates, offsets, recovery
- references/editing-recipes.md - fades, trims, beat-matched cuts, transitions, merge
- references/review.md - edits.json, viewer, phone page, serving, review loop

## Scripts
| Script | Needs | Purpose |
|---|---|---|
| doctor.py | stdlib | readiness check (Audacity, cfg, tools, installs, pipe) |
| install_mcp_servers.py | npm, uv | pinned local MCP installs + registration commands |
| init_project.py | stdlib | layout, work copies, checksums, edits.json |
| analyze.py | numpy, librosa, ffmpeg | silence, levels, beats, beatmap, pitch, cutsearch |
| preview.py | ffmpeg | option clips: cut, fade, break |
| verify.py | ffmpeg (+numpy/librosa) | info, levels, splice, beats |
| build_viewer.py | numpy, ffmpeg | before/after viewer data |
| build_index.py | stdlib | phone page with players and downloads |
| serve.py | stdlib | Range-capable static server, local or private LAN |
