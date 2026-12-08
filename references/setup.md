# Setup: a new machine, agent or project

Do these in order. Each step says how to check it. `scripts/doctor.py` checks
most of them in one run, so run it first: it shows what is already done.

## Contents
1. Prerequisites
2. Audacity 3.7.x (install, pin, preferences)
3. Pinned local MCP servers
4. Register the servers in the agent
5. Install this skill for each agent
6. First connection test
7. Per-project initialisation
8. Troubleshooting

## 1. Prerequisites

| Tool | Version | Why | Windows | macOS | Linux |
|---|---|---|---|---|---|
| Node.js + npm | >= 24.21 | runs the Audacity MCP server | `winget install OpenJS.NodeJS` | `brew install node` | distro / nvm |
| uv (+ uvx) | current | Python 3.11 + locked venv for the analyzer | `winget install astral-sh.uv` | `brew install uv` | `curl -LsSf https://astral.sh/uv/install.sh \| sh` |
| ffmpeg (+ ffprobe) | any recent | decode, measure, previews, MP3 encode | `winget install Gyan.FFmpeg` | `brew install ffmpeg` | distro package |
| Python | >= 3.10 | runs the skill's scripts | python.org / winget | brew | distro |

Analysis scripts also need numpy + librosa. Do not install them globally: use
the analyzer venv from step 3 (it has both), or `uv run --with librosa`.

**HTTPS inspection.** Some antivirus products (web/mail shields) and company
proxies re-sign HTTPS. Symptoms: uv `invalid peer certificate: UnknownIssuer`,
curl error 60, pip `CERTIFICATE_VERIFY_FAILED`. Fixes: for uv set
`UV_SYSTEM_CERTS=1` (or `--system-certs`); for Python requests-based tools set
`REQUESTS_CA_BUNDLE` to a bundle of certifi plus the inspecting root
certificate; or exclude the package hosts (pypi.org, files.pythonhosted.org,
registry.npmjs.org, github.com, release-assets.githubusercontent.com) from
HTTPS scanning in the antivirus. Never turn verification off.

## 2. Audacity 3.7.x

Audacity **4.x has no scripting pipe**, so MCP control is impossible there.
The server supports 3.7.8 (reference) and 3.7.9 (verified). Package managers
now default to 4.x, so always name the version and pin it.

```bash
# Windows (winget). If winget's msstore source fails, add: --source winget
winget install --id Audacity.Audacity -e --version 3.7.9
winget pin add --id Audacity.Audacity -e --version 3.7.9
# macOS: download the 3.7.9 .dmg from the Audacity GitHub releases; do not `brew upgrade` it.
# Linux: use the 3.7.9 AppImage from the releases page; check that the build ships mod-script-pipe.
```

An existing older 3.7.x upgrades in place. Bundled third-party modules (for
example AI plug-in packs) usually keep working inside 3.7.x; recheck them.

**Preferences** (close every dialog first; restart Audacity after changing them):
- Interface > Language: **English** (the server uses English command IDs).
- Modules > **mod-script-pipe: Enabled**. After an upgrade the value can read
  "New" (`mod-script-pipe=4` in audacity.cfg) and the pipe stays closed.
- Application > **Check for updates: off**. An update notice is a modal dialog
  that blocks the pipe.

Config file: Windows `%APPDATA%\audacity\audacity.cfg`, macOS
`~/Library/Application Support/audacity/audacity.cfg`, Linux
`~/.config/audacity/audacity.cfg` (or `~/.audacity-data/`). Edit it only while
Audacity is closed; write UTF-8 **without BOM**; back it up first.

Check: `python scripts/doctor.py` shows audacity, mod-script-pipe, language and
update-check as OK. With Audacity running, the MCP doctor lines (pipe, English
command IDs) turn OK too.

## 3. Pinned local MCP servers

```bash
python scripts/install_mcp_servers.py --dir ~/mcp-servers [--system-certs]
```

It installs:
- `~/mcp-servers/audacity-mcp`: `@gizmos-quest/audacity-mcp` at the audited
  version, `zod` overridden to a fixed version, `ignore-scripts=true`, then runs
  `npm audit` and `npm audit signatures` (registry signatures + provenance).
- `~/mcp-servers/music-analysis/.venv`: `mcp_local_music_analysis` on
  Python 3.11 with `mcp<2` (the package breaks on mcp 2.x), every dependency
  locked by hash (`requirements.txt`).

Why local and pinned: `npx -y pkg` and `uvx pkg` resolve the newest release at
every start, so one bad release would run unreviewed. See references/security.md
before changing any version.

## 4. Register the servers

The installer prints exact commands with absolute paths. Shapes:

```bash
# Claude Code (user scope = every project). Put the server NAME before -e (-e takes several values).
claude mcp add --scope user --transport stdio audacity \
  -e AUDACITY_EXE="<path to Audacity executable>" -e AUDACITY_FFMPEG="<path to ffmpeg>" \
  -- "<node>" "<servers>/audacity-mcp/node_modules/@gizmos-quest/audacity-mcp/dist/main.js"
claude mcp add --scope user --transport stdio music-analysis -- "<servers>/music-analysis/.venv/<bin>/mcp_local_music_analysis"

# Codex
codex mcp add audacity --env AUDACITY_EXE="..." --env AUDACITY_FFMPEG="..." -- "<node>" "<.../dist/main.js>"
codex mcp add music-analysis -- "<.../mcp_local_music_analysis>"
# then in ~/.codex/config.toml under [mcp_servers.audacity]:
#   startup_timeout_sec = 90
#   tool_timeout_sec = 900
```

Other MCP clients take the same command/args/env as JSON (the installer prints it).

Notes:
- In PowerShell, `claude`/`codex` are `.ps1` shims that swallow `--`; run the
  commands from bash/zsh, cmd, or `--register claude,codex` on the installer.
- `claude mcp list` health checks can time out on a cold first start; run it again.
- Connect **one** agent at a time to the pipe.
- MCP tools load at session start: **start a new agent session** after registering.

## 5. Install this skill for each agent

| Agent | Personal (all projects) | Project-only |
|---|---|---|
| Claude Code | `~/.claude/skills/audacity-editing/` | `.claude/skills/audacity-editing/` |
| Codex / other Agent Skills clients | `~/.agents/skills/audacity-editing/` | `.agents/skills/audacity-editing/` |

Copy the whole folder (SKILL.md, scripts/, references/, assets/). Keep the
copies identical; edit one place and copy it to the others.

## 6. First connection test (read-only)

1. Open Audacity 3.7.x, close any dialog.
2. In a new agent session: "Check Audacity status and list tracks. Make no edits."
   Expected: `audacity_status` returns `running: true` and a track list.
3. `python scripts/doctor.py` reports READY.

## 7. Per-project initialisation

```bash
python scripts/init_project.py init "<folder with the original songs>"
```

Creates the output layout, copies originals to a work folder, records
checksums and adds `edits.json` + the review viewer. See SKILL.md, phase 2.

## 8. Troubleshooting

| Symptom | Cause / fix |
|---|---|
| doctor: version unsupported | Running 4.x or an old 3.x. Install 3.7.9 and pin it. |
| pipe not reachable (ENOENT) | Audacity not running, module not enabled (`=4` after upgrade), or a dialog is open. |
| every tool call times out | A modal dialog (update notice, crash recovery, error). `audacity_dialogs` lists/closes it. |
| "Automatic Crash Recovery" after each `audacity_fresh` | A leftover empty session. Close it (Skip) with `audacity_dialogs close=true`, then `audacity_launch`. `audacity_recover discardRecovery=true` clears stale entries while Audacity is stopped (it keeps the files). |
| exports at 44.1 kHz from 48 kHz sources | Project rate defaults to 44100. Run `SetProject Rate=48000` (or the source rate) before export. |
| uv: invalid peer certificate | HTTPS inspection: `UV_SYSTEM_CERTS=1` / `--system-certs`. |
| uv: "Missing expected target directory for Python minor version link" (Windows) | Harmless; the venv still works. `uv python install <ver> --reinstall` if not. |
| analyzer: `No module named mcp.server.fastmcp` | mcp 2.x got installed; lock `mcp[cli]<2` (the installer does). |
| browser cannot seek audio | The server lacks HTTP Range support; use scripts/serve.py, not `python -m http.server`. |
