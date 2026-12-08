#!/usr/bin/env python3
"""Static file server with HTTP Range support (browsers need it to seek in audio).

Standard library only. Read-only: serves files, never writes.

Usage:
  python serve.py <directory> [--port 8765]            this computer only (127.0.0.1)
  python serve.py <directory> --lan [--port 8766]      also phones/tablets on the same private network
  python serve.py <directory> --host 192.168.x.y       bind one explicit address

--lan binds only the machine's private (RFC 1918) IPv4 address and refuses a
public one. Anyone on that network can then read the served directory while it
runs, so serve the project's output/ folder only and stop it when review ends.
A firewall (OS or antivirus) may ask to allow Python the first time.
"""
import argparse
import ipaddress
import os
import socket
import re
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer


class RangeHandler(SimpleHTTPRequestHandler):
    def send_head(self):
        rng = self.headers.get("Range")
        path = self.translate_path(self.path)
        if not rng or not os.path.isfile(path):
            return super().send_head()
        m = re.match(r"bytes=(\d*)-(\d*)$", rng.strip())
        size = os.path.getsize(path)
        if not m or (not m.group(1) and not m.group(2)):
            self.send_error(416)
            return None
        if m.group(1):
            start = int(m.group(1))
            end = int(m.group(2)) if m.group(2) else size - 1
        else:
            start, end = max(0, size - int(m.group(2))), size - 1
        end = min(end, size - 1)
        if start > end:
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{size}")
            self.end_headers()
            return None
        f = open(path, "rb")
        f.seek(start)
        self.send_response(206)
        self.send_header("Content-Type", self.guess_type(path))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.send_header("Content-Length", str(end - start + 1))
        self.end_headers()
        self._remaining = end - start + 1
        return f

    def copyfile(self, source, outputfile):
        remaining = getattr(self, "_remaining", None)
        if remaining is None:
            return super().copyfile(source, outputfile)
        while remaining > 0:
            chunk = source.read(min(65536, remaining))
            if not chunk:
                break
            outputfile.write(chunk)
            remaining -= len(chunk)
        self._remaining = None

    def handle(self):
        try:
            super().handle()
        except (ConnectionResetError, ConnectionAbortedError, BrokenPipeError):
            pass  # browser aborted an audio range request (normal when seeking)

    def end_headers(self):
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


def lan_ip() -> str:
    """The IPv4 address of the interface that holds the default route (no packet is sent)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    finally:
        s.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("directory")
    ap.add_argument("--port", type=int)
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--lan", action="store_true")
    g.add_argument("--host", default="127.0.0.1")
    a = ap.parse_args()
    host = a.host
    if a.lan:
        host = lan_ip()
        if not ipaddress.ip_address(host).is_private:
            sys.exit(f"{host} is not a private address; refusing to serve outside a local network")
    port = a.port or (8766 if a.lan else 8765)
    handler = partial(RangeHandler, directory=a.directory)
    page = "index.html" if os.path.exists(os.path.join(a.directory, "index.html")) else "diff-viewer.html"
    print(f"Serving {os.path.abspath(a.directory)} at http://{host}:{port}/{page}  (Ctrl+C to stop)", flush=True)
    ThreadingHTTPServer((host, port), handler).serve_forever()
