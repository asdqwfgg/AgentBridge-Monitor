"""Tiny development harness: serve ../src and proxy /api to a running backend.

Not part of the shipped app; used to inspect layout in a normal browser.
"""
from __future__ import annotations

import json
import sys
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
import os

CACHE = Path(os.environ.get("MONITOR_SERVER_JSON") or (Path.home() / "AppData" / "Roaming" / "AgentBridgeMonitor" / "cache" / "server.json"))
info = json.loads(CACHE.read_text(encoding="utf-8"))
BACKEND = info["url"].rstrip("/")
TOKEN = info["token"]
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8910


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        if path.startswith("/api/"):
            req = urllib.request.Request(BACKEND + self.path, headers={"X-Monitor-Token": TOKEN})
            try:
                with urllib.request.urlopen(req, timeout=120) as resp:
                    body = resp.read()
                    status = resp.status
            except Exception as exc:
                body = json.dumps({"error": str(exc)}).encode()
                status = 502
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        name = "index.html" if path in ("/", "") else path.lstrip("/")
        file = SRC / name
        if not file.exists():
            self.send_response(404)
            self.end_headers()
            return
        body = file.read_bytes()
        if name == "index.html":
            stub = (
                "<script>window.__TAURI__={core:{invoke:async(cmd)=>({"
                f"ready:true,url:'http://127.0.0.1:{PORT}/',token:'{TOKEN}',mode:'dev',app_version:'dev'"
                "})},event:{listen:async()=>{}}};</script>"
            ).encode()
            body = body.replace(b"<script src=\"app.js\"></script>", stub + b"<script src=\"app.js\"></script>")
        ctype = {".html": "text/html; charset=utf-8", ".js": "text/javascript", ".css": "text/css", ".png": "image/png"}.get(file.suffix, "application/octet-stream")
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


print(f"dev ui on http://127.0.0.1:{PORT}/ (backend {BACKEND})", flush=True)
ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
