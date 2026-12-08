# Security: trust model and audit procedure

Third-party MCP servers and skills run with the user's rights. Treat them as
untrusted until read. This file is how the pinned versions in
`scripts/install_mcp_servers.py` were cleared, and how to clear a new version.

## Principles
- **Read before you run.** Audit the exact files that will execute. A new
  version is a new, unaudited program.
- **Pin exactly, install locally.** No `npx -y`, no unpinned `uvx`: they fetch
  the newest release at every start.
- **No install scripts.** `.npmrc` with `ignore-scripts=true`.
- **Lock with hashes.** Python: `uv pip compile --generate-hashes` then
  `uv pip sync --require-hashes`.
- **Least exposure.** Servers talk stdio to one local agent. The review server
  binds 127.0.0.1 unless the user asks for LAN access.
- **Data stays local.** Audio never leaves the machine. With a hosted model,
  prompts, file paths and tool results (not audio) go to the model provider.

## Audit an npm MCP package (example: @gizmos-quest/audacity-mcp)

```bash
npm view <pkg>@<ver> name version license repository.url maintainers time scripts dependencies dist.attestations --json
# check: scripts has no preinstall/install/postinstall; provenance attestation present;
#        repository matches the project you expect; few, known dependencies
mkdir audit && cd audit && npm pack <pkg>@<ver> && tar xzf *.tgz      # read files without installing
grep -rnE "https?://|fetch\(|node:(http|https|net|dns|tls|dgram)|WebSocket" package/dist      # network
grep -rnE "child_process|spawn|exec(File)?\(" package/dist                                     # processes
grep -rnE "\beval\(|new Function|vm\.|fromCharCode|atob\(" package/dist                       # dynamic code
grep -rnE "process\.env|homedir|\.ssh|\.aws|token|secret|password" package/dist               # secrets
awk 'length > 800 {print FILENAME": "length}' package/dist/*.js                              # minified/obfuscated
```
Then read every `spawn`/`exec` call and what builds its arguments, and every file write.

**Findings for audacity-mcp 0.1.0** (basis of the pin):
- No network code. No install scripts. Signed, with SLSA provenance.
- Spawns only: `powershell.exe` (Windows window/process helpers, fixed scripts,
  quoted paths), the Audacity executable, `ffmpeg`/`ffprobe`, and a node worker
  for the pipe.
- Writes: audacity.cfg (with a backup), a pipe-ownership lock in the temp
  folder, label files and exports (exports may overwrite an existing audio
  file of an allowed type; it refuses other types).
- A command allow-list blocks Nyquist prompt/installer, preferences, macros and
  similar "acts outside the project" commands.
- Dependency `zod` 4.6.5 had a high-severity advisory (memory exhaustion on
  oversized input, GHSA-mrhx-c7xc-m3w5): overridden to a fixed 4.6.x.
- After install: `npm audit` 0 vulnerabilities, `npm audit signatures` verified.

## Audit a PyPI MCP package (example: mcp_local_music_analysis)

```bash
curl -s https://pypi.org/pypi/<pkg>/json        # author, license, project URLs, releases, requires_dist
# download the wheel only (a wheel runs no code on download), verify its sha256 against PyPI, unzip, read
uv pip compile requirements.in --generate-hashes -o requirements.txt
uvx pip-audit -r requirements.txt --require-hashes --disable-pip   # known CVEs in the locked set
```

**Findings for mcp_local_music_analysis 0.1.0:** one 9.5 KB `server.py`; reads
the audio path it is given with librosa; logs to a file in the temp folder;
stdio by default (an HTTP mode binds 127.0.0.1 only when asked). Weak trust
signals (single release, no repository link), so it is pinned and
hash-locked; `pip-audit` found no known vulnerabilities in the locked set.

## Skills
A skill is instructions plus scripts. Read SKILL.md and every script before
installing someone else's skill. This skill's scripts: no network access
except `install_mcp_servers.py` (npm/uv registries) and `serve.py` (local
HTTP server); none deletes user files; originals are opened read-only.

## Review server on a LAN
`serve.py --lan` exposes the served folder (read-only) to the local network
while it runs. Serve `output/` only, confirm the network is private, and stop
the server after review. Do not add firewall rules without the user's consent.

## Machine hygiene noticed during setup
Check trusted root certificates for unexpected interception roots (for
example appliance default CAs with shared keys). Removing a trusted root is a
security-setting change: explain it and get the user's consent, back it up
first (`Export-Certificate` / keychain export), then remove it.
