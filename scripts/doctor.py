#!/usr/bin/env python3
"""Check that a machine is ready for AI-driven Audacity editing.

Standard library only. Reports each check as OK / WARN / FAIL and exits 1 if
any required check fails. It changes nothing.

Usage:
  python doctor.py [--servers-dir DIR] [--audacity-exe PATH] [--json]

Checks: Audacity executable and version (3.7.8 or 3.7.9), audacity.cfg
(mod-script-pipe enabled, English UI, update check off), Node.js >= 24.21,
npm, uv/uvx, ffmpeg, ffprobe, the pinned local MCP installs, and the
Audacity MCP server's own doctor (pipe, English command IDs) when available.
"""
import argparse
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path

SUPPORTED = ("3.7.8", "3.7.9")
results = []


def add(name, status, detail, required=True):
    results.append({"check": name, "status": status, "detail": detail, "required": required})


def run(cmd, timeout=60):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except (OSError, subprocess.TimeoutExpired) as e:
        return -1, str(e)


def find_audacity(explicit):
    if explicit:
        return Path(explicit)
    if os.environ.get("AUDACITY_EXE"):
        return Path(os.environ["AUDACITY_EXE"])
    system = platform.system()
    cands = []
    if system == "Windows":
        for root in filter(None, [os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"),
                                  r"D:\Program Files", r"C:\Program Files"]):
            cands.append(Path(root) / "Audacity" / "Audacity.exe")
    elif system == "Darwin":
        cands.append(Path("/Applications/Audacity.app/Contents/MacOS/Audacity"))
    w = shutil.which("audacity")
    if w:
        cands.append(Path(w))
    return next((c for c in cands if c.exists()), None)


def audacity_version(exe):
    if platform.system() == "Windows":
        code, out = run(["powershell", "-NoProfile", "-Command",
                         f"(Get-Item -LiteralPath '{exe}').VersionInfo.ProductVersion"])
        m = re.search(r"(\d+)[.,](\d+)[.,](\d+)", out)
    elif platform.system() == "Darwin":
        plist = exe.parents[1] / "Info.plist"
        out = plist.read_text(errors="ignore") if plist.exists() else ""
        m = re.search(r"CFBundleShortVersionString</key>\s*<string>(\d+)\.(\d+)\.(\d+)", out)
    else:
        code, out = run([str(exe), "--version"], timeout=20)
        m = re.search(r"(\d+)\.(\d+)\.(\d+)", out)
    return ".".join(m.groups()) if m else None


def cfg_path(exe):
    if exe:
        portable = exe.parent / "Portable Settings" / "audacity.cfg"
        if portable.exists():
            return portable
    system = platform.system()
    if system == "Windows":
        return Path(os.environ.get("APPDATA", Path.home())) / "audacity" / "audacity.cfg"
    if system == "Darwin":
        return Path.home() / "Library" / "Application Support" / "audacity" / "audacity.cfg"
    xdg = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    for p in (xdg / "audacity" / "audacity.cfg", Path.home() / ".audacity-data" / "audacity.cfg"):
        if p.exists():
            return p
    return xdg / "audacity" / "audacity.cfg"


def cfg_values(path):
    """Flat parse of wxFileConfig: returns {'Section/key': value} plus top-level keys."""
    vals, section = {}, ""
    for line in path.read_text(encoding="utf-8-sig", errors="ignore").splitlines():
        line = line.strip()
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1]
        elif "=" in line:
            k, v = line.split("=", 1)
            vals[f"{section}/{k}" if section else k] = v
    return vals


def version_tuple(text):
    m = re.search(r"(\d+)\.(\d+)\.(\d+)", text or "")
    return tuple(int(x) for x in m.groups()) if m else None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--servers-dir", default=str(Path.home() / "mcp-servers"),
                    help="where install_mcp_servers.py put the pinned installs (default: ~/mcp-servers)")
    ap.add_argument("--audacity-exe", help="path to the Audacity executable")
    ap.add_argument("--json", action="store_true", help="print JSON only")
    a = ap.parse_args()

    # --- Audacity -----------------------------------------------------------
    exe = find_audacity(a.audacity_exe)
    if not exe:
        add("audacity", "FAIL", "Audacity not found. Install 3.7.9 (see references/setup.md) or pass --audacity-exe.")
    else:
        v = audacity_version(exe)
        if v in SUPPORTED:
            add("audacity", "OK", f"{v} at {exe}")
        elif v and v.startswith("4."):
            add("audacity", "FAIL", f"{v}: Audacity 4 has no scripting pipe. Install 3.7.9 and pin it.")
        else:
            add("audacity", "FAIL", f"version {v or 'unknown'} at {exe}; the MCP server supports {', '.join(SUPPORTED)}.")

    cfg = cfg_path(exe)
    if cfg.exists():
        vals = cfg_values(cfg)

        def get(key, section=None):
            if section:
                return vals.get(f"{section}/{key}")
            return next((v for k, v in vals.items() if k == key or k.endswith("/" + key)), None)

        pipe = get("mod-script-pipe", "Module")
        add("mod-script-pipe", "OK" if pipe == "1" else "FAIL",
            f"Module/mod-script-pipe={pipe} in {cfg}" + ("" if pipe == "1" else
            " (1 = enabled; 4 = 'new' after an upgrade). Enable it in Preferences > Modules, or run the MCP doctor with --fix while Audacity is closed, then restart Audacity."))
        lang = get("Language")
        add("language", "OK" if (lang or "").startswith("en") else "FAIL",
            f"Language={lang}; the MCP server needs English command IDs (Preferences > Interface).")
        upd = get("DefaultUpdatesChecking")
        add("update-check", "OK" if upd == "0" else "WARN",
            f"DefaultUpdatesChecking={upd}; turn it off (Preferences > Application) so update notices cannot block the pipe.",
            required=False)
    else:
        add("audacity.cfg", "WARN", f"{cfg} not found yet: start Audacity once, then rerun.", required=False)

    # --- Runtimes and tools -------------------------------------------------
    node = shutil.which("node")
    if node:
        nv = version_tuple(run([node, "--version"])[1])
        add("node", "OK" if nv and nv >= (24, 21, 0) else "FAIL", f"{'.'.join(map(str, nv or ()))} at {node} (need >= 24.21)")
    else:
        add("node", "FAIL", "Node.js not on PATH (need >= 24.21).")
    add("npm", "OK" if shutil.which("npm") else "FAIL", shutil.which("npm") or "npm not on PATH")
    for tool in ("uv", "uvx"):
        add(tool, "OK" if shutil.which(tool) else "FAIL", shutil.which(tool) or f"{tool} not on PATH (install uv)")
    for tool, req in (("ffmpeg", True), ("ffprobe", False)):
        w = shutil.which(tool) or (os.environ.get("AUDACITY_FFMPEG") if tool == "ffmpeg" else None)
        add(tool, "OK" if w else ("FAIL" if req else "WARN"),
            w or f"{tool} not on PATH" + ("" if req else " (needed only for LUFS / true peak)"), required=req)

    # --- Pinned MCP installs ------------------------------------------------
    sd = Path(a.servers_dir).expanduser()
    main_js = sd / "audacity-mcp" / "node_modules" / "@gizmos-quest" / "audacity-mcp" / "dist" / "main.js"
    add("audacity-mcp install", "OK" if main_js.exists() else "FAIL",
        str(main_js) if main_js.exists() else f"missing; run install_mcp_servers.py --dir {sd}")
    venv_bin = sd / "music-analysis" / ".venv" / ("Scripts" if os.name == "nt" else "bin")
    analyzer = venv_bin / ("mcp_local_music_analysis.exe" if os.name == "nt" else "mcp_local_music_analysis")
    add("music-analysis install", "OK" if analyzer.exists() else "WARN",
        str(analyzer) if analyzer.exists() else "missing (optional: beats/key over MCP); run install_mcp_servers.py",
        required=False)

    # --- The MCP server's own doctor (pipe + English IDs; needs Audacity running)
    if main_js.exists() and node:
        env = dict(os.environ)
        if exe:
            env["AUDACITY_EXE"] = str(exe)
        try:
            p = subprocess.run([node, str(main_js), "doctor"], capture_output=True, text=True, timeout=120, env=env)
            data = json.loads(p.stdout[p.stdout.find("{"):]) if "{" in p.stdout else {}
            for c in data.get("checks", []):
                if c["name"] in ("pipe", "English command IDs", "same-user"):
                    add(f"mcp-doctor: {c['name']}", "OK" if c["ok"] else "WARN", c["detail"], required=False)
        except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError) as e:
            add("mcp-doctor", "WARN", f"could not run: {e}", required=False)

    failed = [r for r in results if r["required"] and r["status"] == "FAIL"]
    if a.json:
        print(json.dumps({"ok": not failed, "checks": results}, indent=2))
    else:
        for r in results:
            print(f"[{r['status']:4}] {r['check']:28} {r['detail']}")
        print("\nREADY" if not failed else f"\nNOT READY: {len(failed)} required check(s) failed")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
