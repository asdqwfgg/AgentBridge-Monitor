"""Read-only local data service for AgentBridge Monitor.

Security model:
* binds loopback only,
* every API request must carry the per-instance token (``X-Monitor-Token``),
  printed nowhere and stored only in the discovery file used by the desktop
  shell,
* Host and Origin are pinned to loopback / the Tauri webview origin,
* only fixed routes exist: no path parameter reaches the filesystem,
* the only write is the app's *own* config file (``POST /api/desktop/config``).
"""
from __future__ import annotations

import argparse
import json
import os
import secrets
import socket
import sys
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

from agentbridge_monitor import __version__, api, config, system
from agentbridge_monitor.util import iso_utc_now, now_ms

TAURI_ORIGINS = {"http://tauri.localhost", "https://tauri.localhost", "tauri://localhost"}
MAX_BODY = 256 * 1024

_SERVER_STATE = {"url": None, "requests": 0, "errors": 0, "token": None}


def _headers_ok(handler) -> tuple[bool, str]:
    port = handler.server.server_address[1]
    host = (handler.headers.get("Host") or "").lower()
    if host not in (f"127.0.0.1:{port}", f"localhost:{port}", f"[::1]:{port}"):
        return False, "Host 不在允许列表（仅回环地址）"
    origin = handler.headers.get("Origin")
    if origin and origin not in (
        f"http://127.0.0.1:{port}",
        f"http://localhost:{port}",
        *TAURI_ORIGINS,
    ):
        return False, "跨域来源被拒绝"
    return True, ""


class Handler(BaseHTTPRequestHandler):
    server_version = f"AgentBridgeMonitor/{__version__}"
    protocol_version = "HTTP/1.1"

    # -- helpers -------------------------------------------------------
    def _security_headers(self) -> None:
        origin = self.headers.get("Origin")
        if origin in TAURI_ORIGINS or (origin or "").startswith("http://127.0.0.1:"):
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        self.send_header("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")

    def _send(self, status: int, body: bytes, ctype: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self._security_headers()
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, payload, status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
        self._send(status, body, "application/json; charset=utf-8")

    def _error(self, status: int, message: str) -> None:
        self._json({"ok": False, "error": message, "generated_at": now_ms()}, status)

    def _authorized(self) -> bool:
        token = self.headers.get("X-Monitor-Token")
        expected = _SERVER_STATE["token"]
        return bool(expected) and bool(token) and secrets.compare_digest(str(token), str(expected))

    def _body_json(self) -> dict:
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return {}
        if length <= 0 or length > MAX_BODY:
            return {}
        try:
            return json.loads(self.rfile.read(length).decode("utf-8"))
        except Exception:
            return {}

    # -- lifecycle -----------------------------------------------------
    def log_message(self, fmt, *args):
        sys.stderr.write(f"[{iso_utc_now()}] {self.address_string()} {fmt % args}\n")

    def do_GET(self):  # noqa: N802
        self._handle("GET")

    def do_HEAD(self):  # noqa: N802
        self._handle("HEAD")

    def do_POST(self):  # noqa: N802
        self._handle("POST")

    def do_PUT(self):  # noqa: N802
        self._error(405, "只读服务：仅支持读取与本地设置写入")

    do_DELETE = do_PUT
    do_PATCH = do_PUT

    def do_OPTIONS(self):  # noqa: N802
        ok, _ = _headers_ok(self)
        origin = self.headers.get("Origin")
        if not ok or origin not in (*TAURI_ORIGINS,):
            return self._error(403, "跨域来源被拒绝")
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", origin)
        self.send_header("Access-Control-Allow-Methods", "GET, HEAD, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Monitor-Token")
        self.send_header("Access-Control-Max-Age", "600")
        self.send_header("Content-Length", "0")
        self.end_headers()

    # -- routing -------------------------------------------------------
    def _handle(self, method: str) -> None:
        started = time.time()
        try:
            ok, reason = _headers_ok(self)
            if not ok:
                return self._error(421 if "Host" in reason else 403, reason)
            parsed = urlparse(self.path)
            path = parsed.path.rstrip("/") or "/"
            qs = {k: v[0] for k, v in parse_qs(parsed.query).items()}
            _SERVER_STATE["requests"] += 1

            # health is the only anonymous endpoint (minimal payload)
            if path == "/api/health":
                if self._authorized():
                    return self._json(api.health())
                return self._json({"ok": True, "version": __version__, "anonymous": True})

            if not path.startswith("/api/"):
                return self._error(404, "未知路径")
            if not self._authorized():
                return self._error(401, "缺少或无效的实例令牌")

            if method == "POST":
                if path == "/api/desktop/config":
                    patch = self._body_json()
                    if not isinstance(patch, dict):
                        return self._error(400, "请求体必须是 JSON 对象")
                    return self._json(api.save_config_patch(patch))
                return self._error(405, "该路径不支持写入")

            if path == "/api/desktop/bootstrap":
                return self._json(api.desktop_bootstrap())
            if path == "/api/desktop/sources":
                return self._json(api.sources_payload())
            if path == "/api/desktop/config":
                return self._json(api.config_payload())
            if path == "/api/search":
                return self._json(api.search_payload((qs.get("q") or "")[:200], limit=min(50, int(qs.get("limit") or 20))))
            if path == "/api/overview":
                return self._json(api.overview())
            if path == "/api/tasks":
                return self._json(
                    api.tasks_payload(
                        q=(qs.get("q") or "")[:200],
                        status=(qs.get("status") or "")[:40],
                        limit=min(500, int(qs.get("limit") or 200)),
                    )
                )
            if path.startswith("/api/stream/"):
                parts = path.split("/")
                if len(parts) != 4:
                    return self._error(404, "路径无效")
                data = api.stream_payload(unquote(parts[3]))
                if data is None:
                    return self._error(404, "任务或会话不存在")
                return self._json(data)
            if path.startswith("/api/usage/task/"):
                parts = path.split("/")
                if len(parts) != 5:
                    return self._error(404, "路径无效")
                data = api.usage_task_payload(unquote(parts[4]))
                if data is None:
                    return self._error(404, "任务或会话不存在")
                return self._json(data)
            if path.startswith("/api/task/") or path.startswith("/api/chain/") or path.startswith("/api/log/"):
                parts = path.split("/")
                if len(parts) != 4:
                    return self._error(404, "路径无效")
                kind, task_id = parts[2], unquote(parts[3])
                if kind == "task":
                    data = api.task_detail(task_id)
                elif kind == "chain":
                    data = api.chain_payload(task_id)
                else:
                    data = api.log_payload(task_id, after=int(qs.get("after") or 0), limit=min(3000, int(qs.get("limit") or 800)))
                if data is None:
                    return self._error(404, "任务不存在或参数非法")
                return self._json(data)
            if path == "/api/billing":
                return self._json(api.billing_payload(days=int(qs.get("days") or 30)))
            if path == "/api/research":
                return self._json(api.research_payload())
            if path == "/api/system":
                return self._json(api.system_payload())
            return self._error(404, "未知路径")
        except BrokenPipeError:
            pass
        except Exception as exc:
            _SERVER_STATE["errors"] += 1
            traceback.print_exc()
            try:
                self._error(500, f"{type(exc).__name__}: {exc}")
            except Exception:
                pass
        finally:
            elapsed = (time.time() - started) * 1000
            if elapsed > 1500:
                sys.stderr.write(f"[monitor] slow request {self.path} {elapsed:.0f}ms\n")


def _pick_port(host: str, preferred: int) -> int:
    if preferred == 0:
        return 0
    for port in [preferred] + list(range(preferred + 1, preferred + 30)):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind((host, port))
                return port
            except OSError:
                continue
    return 0


def _warmup() -> None:
    from agentbridge_monitor import billing, codex, search, sessions

    started = time.time()
    try:
        sessions.scan()
        codex.scan()
        billing.ledger()
        search.ensure_index()
        print(f"[monitor] warmup complete in {time.time() - started:.1f}s", flush=True)
    except Exception as exc:
        print(f"[monitor] warmup warning: {exc}", flush=True)


def _setup_logging() -> None:
    path = os.environ.get("MONITOR_LOG")
    if not path:
        return
    try:
        fh = open(path, "a", encoding="utf-8", buffering=1)
        sys.stdout = fh
        sys.stderr = fh
    except OSError:
        pass


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="AgentBridge Monitor local data service")
    parser.add_argument("--port", type=int, default=int(os.environ.get("MONITOR_PORT", "0")))
    parser.add_argument("--token", default=os.environ.get("MONITOR_TOKEN", ""))
    parser.add_argument("--owner", default=os.environ.get("MONITOR_OWNER", "cli"))
    parser.add_argument("--log", default=os.environ.get("MONITOR_LOG", ""))
    args = parser.parse_args(argv)

    if args.log:
        os.environ["MONITOR_LOG"] = args.log
    _setup_logging()
    token = args.token or secrets.token_hex(24)
    _SERVER_STATE["token"] = token
    os.environ["MONITOR_OWNER"] = args.owner

    system.start()
    port = _pick_port(config.HOST, args.port)
    server = ThreadingHTTPServer((config.HOST, port), Handler)
    server.daemon_threads = True
    port = server.server_address[1]
    url = f"http://{config.HOST}:{port}/"

    info = {
        "url": url,
        "port": port,
        "pid": os.getpid(),
        "owner": args.owner,
        "token": token,
        "version": config.VERSION,
        "started_at": now_ms(),
        "config_path": str(config.config_path()),
    }
    cache = config.cache_dir()
    (cache / "server_url.txt").write_text(url, encoding="utf-8")
    (cache / "server.json").write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")

    print(f"[monitor] listening on {url} (token redacted)", flush=True)
    print(f"[monitor] mode={config.discover()['mode']}", flush=True)
    threading.Thread(target=_warmup, name="warmup", daemon=True).start()

    try:
        server.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        print("[monitor] stopping", flush=True)
    finally:
        server.server_close()
        try:
            current = json.loads((cache / "server.json").read_text(encoding="utf-8"))
            if current.get("pid") == os.getpid():
                (cache / "server.json").unlink()
        except Exception:
            pass


if __name__ == "__main__":
    main()
