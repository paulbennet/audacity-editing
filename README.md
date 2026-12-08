# audacity-editing

An [Agent Skill](https://agentskills.io/specification) for AI-driven song and audio
editing in **Audacity 3.7** through the Audacity MCP server.

The agent measures, proposes, edits and verifies. The listener decides by ear.

## What it covers
- **Setup:** Audacity 3.7.9 (pinned, scripting pipe on), pinned and audited local
  MCP servers, registration for Claude Code and Codex, and a readiness check (`doctor.py`).
- **Project start:** read-only originals, work copies, SHA-256 checksums, `edits.json`.
- **Measure:** silence, levels, beat grid, per-beat map, vocal pitch, cut-point search.
- **Edit:** fades, silence trims, beat-matched cuts, break/sustain transitions,
  applied in Audacity from the end of the song toward the start.
- **Verify:** length, sample rate, fade levels, splice clicks, beat spacing, originals unchanged.
- **Review:** before/after diff viewer, phone page with downloads, local or LAN server.
- **Merge:** join chosen songs into one nonstop file.

## Install
Clone it into the skills folder of your agent:

```bash
# Claude Code
git clone https://github.com/paulbennet/audacity-editing ~/.claude/skills/audacity-editing
# Codex and other agents that read ~/.agents/skills
git clone https://github.com/paulbennet/audacity-editing ~/.agents/skills/audacity-editing
```

Then ask the agent to set up Audacity editing. It runs `scripts/doctor.py` and
follows `references/setup.md`.

## Requirements
Audacity 3.7.8 or 3.7.9 (not 4.x), Node.js 24.21+, uv, ffmpeg, Python 3.10+.
The agent must run on the same computer and OS user as Audacity.
Tested on Windows; macOS and Linux are supported with a manual Audacity start.

## Layout
| Path | Content |
|---|---|
| `SKILL.md` | rules and the phase-by-phase workflow |
| `scripts/` | doctor, installer, project init, analysis, previews, verify, viewer, phone page, server |
| `references/` | setup, security audit, MCP tool use, editing recipes, review |
| `assets/` | before/after diff viewer |
| `evals/` | test cases for `claude plugin eval` |

## Security
Third-party MCP servers run with your user rights. This skill installs them
pinned to audited versions, with install scripts off and hash-locked Python
dependencies. Read `references/security.md` before you change a version.

## License
MIT. See [LICENSE.txt](LICENSE.txt).
