"""DSH session store reader.

Real layout on this machine (verified 2026-12-08, DSH 0.2.2-rc.5):

    <DSH_HOME>/sessions/--<encoded workdir>--/session-<uuid>/session.v4.jsonl.zstd

Each file is a zstd stream of JSONL events. Per-request usage lives on
``assistant/message`` events as ``data.usage``:

    {inputTokens, outputTokens, cacheReadTokens, cacheWriteTokens, totalTokens}

``inputTokens`` is cache-miss input, ``cacheReadTokens`` is cache-hit input and
``outputTokens`` already includes reasoning tokens (totalTokens proves it:
input + cacheRead + cacheWrite + output). Nothing is summed twice here.

Files are rewritten wholesale by the host, so the cache is keyed on
(path, mtime_ms, size) and only changed files are decompressed again.
"""
from __future__ import annotations

import io
import json
import re
import threading
import time
from pathlib import Path

import zstandard

from . import config, pricing
from .util import load_json, save_json_atomic

# Active session files are rewritten with multi-megabyte message payloads;
# json.loads() on every line costs seconds. Only the small usage object and the
# provider/model pair are needed, so they are pulled out of the raw line and
# parsed on their own. Any mismatch falls back to a full JSON parse.
_USAGE_RE = re.compile(r'"usage"\s*:\s*(\{[^{}]*\})')
_PROVIDER_MODEL_RE = re.compile(r'"provider"\s*:\s*"([^"]*)"\s*,\s*"model"\s*:\s*"([^"]*)"')
_SEQ_RE = re.compile(r'"seq"\s*:\s*(\d+)')
_TIME_RE = re.compile(r'"time"\s*:\s*(\d+)')
_CALL_ID_RE = re.compile(r'"callId"\s*:\s*"([^"]+)"')
_CALL_NAME_RE = re.compile(r'"name"\s*:\s*"([^"]+)"')
_TURN_RE = re.compile(r'"turn"\s*:\s*(\d+)')


def _num(value) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


_CACHE_VERSION = 8
_LOCK = threading.Lock()
_SCAN_LOCK = threading.Lock()
_STATE: dict = {"by_path": {}, "loaded": False, "scan_ms": 0.0, "errors": [], "by_id": {}}
_CACHE_FILE = config.cache_dir() / "dsh_sessions.json"


def _iter_lines(path: Path):
    """Yield JSONL lines, transparently reading every zstd frame.

    The host appends a fresh zstd frame per flush, so a whole-file
    ``decompress`` would stop after the first frame; a streaming reader
    concatenates all of them.
    """
    raw = path.read_bytes()
    if path.name.endswith(".zstd") or path.name.endswith(".zst"):
        dctx = zstandard.ZstdDecompressor()
        with dctx.stream_reader(io.BytesIO(raw)) as reader:
            text = io.TextIOWrapper(reader, encoding="utf-8", errors="replace")
            for line in text:
                yield line.rstrip("\r\n")
    else:
        for line in raw.decode("utf-8", errors="replace").splitlines():
            yield line


def _parse_file(path: Path, size: int, mtime: int) -> dict:
    rec = {
        "path": str(path),
        "size": size,
        "mtime": mtime,
        "id": None,
        "cwd": None,
        "created_ms": None,
        "title": None,
        "requests": [],
        "tool_calls": [],
        "tool_results": [],
        "user_messages": 0,
        "first_user_text": None,
        "last_event_ms": None,
        "parse_error": None,
    }
    try:
        for line in _iter_lines(path):
            if not line or line[0] != "{" or '"type"' not in line:
                continue
            if '"assistant/message"' in line:
                # fast path: only the usage object and the source model are kept
                usage = None
                model = provider = None
                seq = ts = None
                match = _USAGE_RE.search(line)
                if match:
                    try:
                        usage = json.loads(match.group(1))
                    except Exception:
                        usage = None
                if usage is not None:
                    pm = _PROVIDER_MODEL_RE.search(line)
                    if pm:
                        provider, model = pm.group(1), pm.group(2)
                    seq_m = _SEQ_RE.search(line)
                    time_m = _TIME_RE.search(line)
                    seq = int(seq_m.group(1)) if seq_m else None
                    ts = int(time_m.group(1)) if time_m else None
                else:
                    try:
                        obj = json.loads(line)
                    except Exception:
                        continue
                    data = obj.get("data") or {}
                    usage = data.get("usage")
                    if not usage:
                        continue
                    source = (data.get("message") or {}).get("source") or {}
                    model, provider = source.get("model"), source.get("provider")
                    seq, ts = obj.get("seq"), obj.get("time")
                req = {
                    "seq": seq,
                    "time": ts,
                    "model": model,
                    "provider": provider,
                    "input": _num(usage.get("inputTokens")),
                    "cache_read": _num(usage.get("cacheReadTokens")),
                    "cache_write": _num(usage.get("cacheWriteTokens")),
                    "output": _num(usage.get("outputTokens")),
                    "total": _num(usage.get("totalTokens")),
                }
                turn_m = _TURN_RE.search(line)
                req["turn"] = int(turn_m.group(1)) if turn_m else None
                cost = pricing.cost_cny(req["model"], req["time"] or 0, req["cache_read"], req["input"], req["output"])
                req["cost"] = cost
                req["tier"] = pricing.tier(req["time"] or 0)
                rec["requests"].append(req)
                rec["last_event_ms"] = max(rec["last_event_ms"] or 0, req["time"] or 0)
            elif '"tool/call"' in line:
                cid = _CALL_ID_RE.search(line)
                name = _CALL_NAME_RE.search(line)
                tmatch = _TIME_RE.search(line)
                rec["tool_calls"].append(
                    {
                        "callId": cid.group(1) if cid else None,
                        "time": int(tmatch.group(1)) if tmatch else None,
                        "name": name.group(1) if name else None,
                    }
                )
            elif '"tool/result"' in line:
                cid = _CALL_ID_RE.search(line)
                tmatch = _TIME_RE.search(line)
                rec["tool_results"].append(
                    {"callId": cid.group(1) if cid else None, "time": int(tmatch.group(1)) if tmatch else None}
                )
            elif '"session/title"' in line:
                try:
                    obj = json.loads(line)
                    title = ((obj.get("data") or {}).get("title") or "").strip()
                    if title:
                        rec["title"] = title[:160]
                except Exception:
                    pass
            elif '"type":"session"' in line.replace(" ", ""):
                try:
                    obj = json.loads(line)
                except Exception:
                    continue
                if obj.get("type") != "session":
                    continue
                rec["id"] = obj.get("id")
                rec["cwd"] = obj.get("cwd")
                rec["created_ms"] = obj.get("createdAt")
            elif '"user/message"' in line and '"text"' in line:
                rec["user_messages"] += 1
                if rec["first_user_text"] is None:
                    try:
                        obj = json.loads(line)
                        parts = [
                            b.get("text") or ""
                            for b in ((obj.get("data") or {}).get("content") or [])
                            if isinstance(b, dict) and b.get("type") == "text"
                        ]
                        text = "\n".join(p for p in parts if p).strip()
                        if text:
                            rec["first_user_text"] = text[:800]
                    except Exception:
                        pass
    except Exception as exc:  # unreadable/partial file: keep the record, mark it
        rec["parse_error"] = f"{type(exc).__name__}: {exc}"
    rec["requests"].sort(key=lambda r: r.get("time") or 0)
    rec["parsed_at"] = time.time()
    return rec


def sessions_root() -> Path:
    return config.dsh_home() / "sessions"


def reset_cache() -> None:
    with _LOCK:
        _STATE.clear()
        _STATE.update({"by_path": {}, "loaded": False, "scan_ms": 0.0, "errors": [], "by_id": {}})


def _discover() -> list[Path]:
    root = sessions_root()
    if not root.exists():
        return []
    files = []
    try:
        for proj in root.iterdir():
            if not proj.is_dir():
                continue
            for sess in proj.iterdir():
                if not sess.is_dir():
                    continue
                for f in sess.iterdir():
                    if f.is_file() and (f.name.endswith(".zstd") or f.name.endswith(".zst") or f.name.endswith(".jsonl")):
                        files.append(f)
    except OSError:
        pass
    return files


def scan(force: bool = False) -> dict:
    """Return {session_id: record}. Incremental: unchanged files are reused.

    Only one scan runs at a time; a concurrent caller immediately gets the last
    published snapshot instead of queueing behind a full parse of a live session.
    """
    if not _SCAN_LOCK.acquire(blocking=False):
        return _STATE.get("by_id") or {}
    try:
        return _scan_locked(force)
    finally:
        _SCAN_LOCK.release()


def _scan_locked(force: bool = False) -> dict:
    with _LOCK:
        if not _STATE["loaded"] or force:
            cached = load_json(_CACHE_FILE, {}) or {}
            if cached.get("version") == _CACHE_VERSION:
                _STATE["by_path"] = cached.get("by_path", {})
            _STATE["loaded"] = True
        started = time.time()
        by_path = _STATE["by_path"]
        errors: list[str] = []
        seen = set()
        for path in _discover():
            key = str(path)
            seen.add(key)
            try:
                st = path.stat()
            except OSError:
                continue
            size, mtime = st.st_size, int(st.st_mtime * 1000)
            rec = by_path.get(key)
            if rec and rec.get("size") == size and rec.get("mtime") == mtime and not force:
                continue
            # A live session is rewritten on every event; re-parsing it on every
            # poll would cost ~1s. Two seconds of staleness is invisible in the UI.
            if rec and not force and time.time() - (rec.get("parsed_at") or 0) < 4.0:
                continue
            by_path[key] = _parse_file(path, size, mtime)
            if by_path[key].get("parse_error"):
                errors.append(f"{path.name}: {by_path[key]['parse_error']}")
        for key in list(by_path):
            if key not in seen:
                by_path.pop(key, None)
        _STATE["errors"] = errors
        _STATE["scan_ms"] = round((time.time() - started) * 1000, 1)
        save_json_atomic(_CACHE_FILE, {"version": _CACHE_VERSION, "by_path": by_path})

        by_id: dict[str, dict] = {}
        for rec in by_path.values():
            sid = rec.get("id")
            if not sid:
                continue
            prev = by_id.get(sid)
            if prev and (prev.get("last_event_ms") or 0) >= (rec.get("last_event_ms") or 0):
                continue
            by_id[sid] = rec
        _STATE["by_id"] = by_id
        return by_id


def summary() -> dict:
    by_id = scan()
    return {
        "sessions": len(by_id),
        "files": len(_STATE["by_path"]),
        "requests": sum(len(r.get("requests") or []) for r in by_id.values()),
        "scan_ms": _STATE["scan_ms"],
        "errors": _STATE["errors"][:10],
        "root": str(sessions_root()),
    }
