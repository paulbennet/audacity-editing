#!/usr/bin/env python3
"""Install the two MCP servers as pinned, local, audited copies and print how to register them.

Why not `npx -y ...` / `uvx ...`? Those fetch whatever version is newest at every
launch, so a compromised future release would run with no review. This script
installs exact versions that were code-reviewed (see references/security.md),
turns off npm install scripts, locks Python dependencies with hashes, and points
the agent at the local files. Changing a version means re-auditing it first.

  audacity-mcp    @gizmos-quest/audacity-mcp (Node)   -> <dir>/audacity-mcp
  music-analysis  mcp_local_music_analysis (Python)   -> <dir>/music-analysis/.venv

Usage:
  python install_mcp_servers.py [--dir ~/mcp-servers] [--system-certs]
                                [--only audacity|analysis] [--register claude,codex]
                                [--audacity-exe PATH] [--ffmpeg PATH]

--system-certs : use the OS certificate store (needed when an antivirus or proxy
                 inspects HTTPS and uv reports "invalid peer certificate").
--register     : also run the registration commands for the named clients.
                 Without it the commands are only printed.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

# Audited versions. Do not change without repeating the audit in references/security.md.
AUDACITY_MCP = "0.1.0"
ZOD_OVERRIDE = "4.6.7"            # fixes GHSA-mrhx-c7xc-m3w5 in the zod 4.6.5 the package pins
ANALYZER = "0.1.0"
ANALYZER_EXTRA = ["mcp[cli]<2"]   # the analyzer imports mcp.server.fastmcp, removed in mcp 2.x
PYTHON = "3.11"                   # the analyzer requires Python >= 3.11


def sh(cmd, cwd=None, env=None, check=True):
    exe = shutil.which(cmd[0]) or cmd[0]
    print("  $", " ".join(str(c) for c in cmd), flush=True)
    p = subprocess.run([exe, *cmd[1:]], cwd=cwd, env=env, text=True, capture_output=True)
    out = (p.stdout or "") + (p.stderr or "")
    if out.strip():
        print("\n".join("    " + l for l in out.strip().splitlines()[-15:]))
    if check and p.returncode != 0:
        sys.exit(f"FAILED ({p.returncode}): {' '.join(map(str, cmd))}")
    return p.returncode, out


def need(tool, hint):
    if not shutil.which(tool):
        sys.exit(f"{tool} not found on PATH. {hint}")


def install_audacity_mcp(base: Path):
    need("npm", "Install Node.js >= 24.21 first.")
    d = base / "audacity-mcp"
    d.mkdir(parents=True, exist_ok=True)
    (d / "package.json").write_text(json.dumps({
        "name": "local-audacity-mcp", "private": True,
        "dependencies": {"@gizmos-quest/audacity-mcp": AUDACITY_MCP},
        "overrides": {"zod": ZOD_OVERRIDE},
    }, indent=2) + "\n", encoding="utf-8")
    (d / ".npmrc").write_text("ignore-scripts=true\nsave-exact=true\n", encoding="utf-8")
    print(f"\n== audacity-mcp {AUDACITY_MCP} -> {d}")
    sh(["npm", "install", "--no-fund"], cwd=d)
    sh(["npm", "ls", "--all"], cwd=d, check=False)
    code, out = sh(["npm", "audit"], cwd=d, check=False)
    if "found 0 vulnerabilities" not in out:
        print("  WARNING: npm audit reports issues; review before use.")
    sh(["npm", "audit", "signatures"], cwd=d, check=False)
    main_js = d / "node_modules" / "@gizmos-quest" / "audacity-mcp" / "dist" / "main.js"
    if not main_js.exists():
        sys.exit(f"install finished but {main_js} is missing")
    return main_js


def install_analyzer(base: Path, system_certs: bool):
    need("uv", "Install uv first (https://docs.astral.sh/uv/).")
    d = base / "music-analysis"
    d.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    if system_certs:
        env["UV_SYSTEM_CERTS"] = "1"
    (d / "requirements.in").write_text("\n".join([f"mcp_local_music_analysis=={ANALYZER}", *ANALYZER_EXTRA]) + "\n",
                                       encoding="utf-8")
    print(f"\n== music-analysis {ANALYZER} (Python {PYTHON}) -> {d}")
    sh(["uv", "python", "install", PYTHON], env=env, check=False)
    sh(["uv", "pip", "compile", "requirements.in", "--python", PYTHON, "--generate-hashes", "-q",
        "-o", "requirements.txt"], cwd=d, env=env)
    if not (d / ".venv").exists():
        sh(["uv", "venv", "--python", PYTHON, "-q", ".venv"], cwd=d, env=env)
    py = d / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    sh(["uv", "pip", "sync", "--python", str(py), "--require-hashes", "-q", "requirements.txt"], cwd=d, env=env)
    sh([str(py), "-I", "-c", "from mcp.server.fastmcp import FastMCP; import librosa; print('analyzer imports OK')"])
    exe = d / ".venv" / ("Scripts/mcp_local_music_analysis.exe" if os.name == "nt" else "bin/mcp_local_music_analysis")
    if not exe.exists():
        sys.exit(f"install finished but {exe} is missing")
    return exe, py


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", default=str(Path.home() / "mcp-servers"))
    ap.add_argument("--system-certs", action="store_true")
    ap.add_argument("--only", choices=["audacity", "analysis"])
    ap.add_argument("--register", default="", help="comma list: claude,codex")
    ap.add_argument("--audacity-exe", default=os.environ.get("AUDACITY_EXE", ""))
    ap.add_argument("--ffmpeg", default=shutil.which("ffmpeg") or "")
    a = ap.parse_args()
    base = Path(a.dir).expanduser().resolve()

    node = shutil.which("node") or "node"
    main_js = exe = None
    if a.only in (None, "audacity"):
        main_js = install_audacity_mcp(base)
    if a.only in (None, "analysis"):
        exe, analyzer_py = install_analyzer(base, a.system_certs)

    env_args = []
    if a.audacity_exe:
        env_args += [("AUDACITY_EXE", a.audacity_exe)]
    if a.ffmpeg:
        env_args += [("AUDACITY_FFMPEG", a.ffmpeg)]

    cmds = {"claude": [], "codex": []}
    if main_js:
        cmds["claude"].append(["claude", "mcp", "add", "--scope", "user", "--transport", "stdio", "audacity",
                               *sum((["-e", f"{k}={v}"] for k, v in env_args), []), "--", node, str(main_js)])
        cmds["codex"].append(["codex", "mcp", "add", "audacity",
                              *sum((["--env", f"{k}={v}"] for k, v in env_args), []), "--", node, str(main_js)])
    if exe:
        cmds["claude"].append(["claude", "mcp", "add", "--scope", "user", "--transport", "stdio",
                               "music-analysis", "--", str(exe)])
        cmds["codex"].append(["codex", "mcp", "add", "music-analysis", "--", str(exe)])

    def q(s):
        s = str(s)
        return f'"{s}"' if any(c in s for c in " ()&") else s

    print("\n== Register (run in bash/zsh; in PowerShell call claude/codex via `--%` or use the .cmd shims)")
    for client, lst in cmds.items():
        print(f"# {client}")
        for c in lst:
            print("  " + " ".join(q(x) for x in c))
    print("# Codex: also add under [mcp_servers.audacity] in ~/.codex/config.toml:\n"
          "  startup_timeout_sec = 90\n  tool_timeout_sec = 900")
    if main_js:
        print("# Other MCP clients (JSON):")
        print(json.dumps({"mcpServers": {"audacity": {"command": node, "args": [str(main_js)],
                                                      "env": dict(env_args)}}}, indent=2))

    for client in filter(None, (c.strip() for c in a.register.split(","))):
        if client not in cmds:
            sys.exit(f"unknown client {client}")
        need(client, f"{client} CLI not on PATH")
        for c in cmds[client]:
            name = "audacity" if "audacity" in c else "music-analysis"
            scope = ["--scope", "user"] if client == "claude" else []
            sh([client, "mcp", "remove", *scope, name], check=False)   # replace an older registration
            sh(c)
    print("\nDone. Start a NEW agent session so the MCP tools load, then run scripts/doctor.py.")


if __name__ == "__main__":
    main()
