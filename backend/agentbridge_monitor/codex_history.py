"""Codex paginated thread history reader (Codex v26+).

Newer Codex builds migrate supervisor conversations out of
``~/.codex/sessions/**/rollout-*.jsonl`` into a paginated SQLite history
(``thread_history_1.sqlite``) and keep per-thread metadata in ``state_5.sqlite``.
The monitor needs three things from the supervisor:

* which ``task_id`` was dispatched through the deepseek/bridge MCP server,
* the review verdict and its findings, and
* the supervisor's own user/assistant text for titles, search and context.

The store is opened with ``mode=ro`` + ``query_only``: it is never written, no WAL
is checkpointed and no lock is held beyond a single query batch. Parsing is cached
by (db size, mtime) so the 2 second first read does not repeat on every refresh.

This module is optional: when the store is missing, ``scan()`` returns an empty
list and the rollout reader keeps working unchanged.
"""
from __future__ import annotations

import json
import re
import sqlite3
import threading
import time
from pathlib import Path

from . import config
from .util import load_json, save_json_atomic

_CACHE_VERSION = 1
_LOCK = threading.Lock()
_STATE: dict = {"loaded": False, "signature": None, "records": [], "scan_ms": 0.0, "error": None}
_CACHE_FILE = config.cache_dir() / "codex_history.json"

_WORKER = re.compile(r"deepseek|bridge|worker", re.I)

_USERS_PER_THREAD = 6
_ASSISTANTS_PER_THREAD = 12
_TEXT_CHARS = 6000
_USER_CHARS = 4000
_OBJECTIVE_CHARS = 1200
_FINDINGS_CHARS = 900
_CALL_GUARD = 4000


def history_path() -> Path:
    return config.codex_home() / "thread_history_1.sqlite"


def state_path() -> Path:
    return config.codex_home() / "state_5.sqlite"


def available() -> bool:
    return history_path().exists()


def _signature(db: Path) -> list:
    sig = []
    for path in (db, state_path()):
        try:
            st = path.stat()
            sig.extend([str(path), st.st_size, int(st.st_mtime * 1000)])
        except OSError:
            sig.extend([str(path), None, None])
    return sig


def _connect(db: Path) -> sqlite3.Connection:
    con = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True, timeout=5)
    try:
        con.execute("pragma query_only = ON")
    except sqlite3.Error:
        pass
    return con


def _thread_meta() -> dict:
    path = state_path()
    if not path.exists():
        return {}
    meta = {}
    try:
        con = _connect(path)
    except sqlite3.Error:
        return {}
    try:
        rows = con.execute(
            "select id, title, cwd, model, created_at_ms, updated_at_ms, tokens_used, first_user_message "
            "from threads"
        )
        for tid, title, cwd, model, created, updated, tokens, first_user in rows:
            meta[tid] = {
                "title": title,
                "cwd": (cwd or "").replace("\\\\?\\", ""),
                "model": model,
                "created_ms": int(created) if created else None,
                "updated_ms": int(updated) if updated else None,
                "tokens_used": int(tokens) if tokens else None,
                "first_user_message": first_user or "",
            }
    except sqlite3.Error:
        pass
    finally:
        con.close()
    return meta


def _turns(cur) -> dict:
    turns: dict[str, list] = {}
    try:
        rows = cur.execute("select thread_id, status, started_at, completed_at from thread_turns")
    except sqlite3.Error:
        return turns
    for tid, status, started, completed in rows:
        turns.setdefault(tid, []).append(
            {
                "status": status,
                "started_ms": int(started) * 1000 if started else None,
                "completed_ms": int(completed) * 1000 if completed else None,
            }
        )
    for items in turns.values():
        items.sort(key=lambda t: t.get("started_ms") or 0)
    return turns


def _content_text(content) -> str:
    if not isinstance(content, list):
        return ""
    parts = []
    for part in content:
        if isinstance(part, dict) and part.get("type") in ("text", "input_text", "output_text"):
            parts.append(part.get("text") or "")
    return "".join(parts).strip()


def _worker_calls(cur) -> dict:
    calls: dict[str, list] = {}
    try:
        rows = cur.execute(
            "select thread_id, created_at_ms, item_json from thread_items "
            "where item_type = 'mcpToolCall' and item_json like '%deepseek_worker%' "
            "order by created_at_ms"
        )
    except sqlite3.Error:
        return calls
    seen = 0
    for tid, created, blob in rows:
        if seen >= _CALL_GUARD:
            break
        try:
            obj = json.loads(blob)
        except (TypeError, ValueError):
            continue
        if not isinstance(obj, dict):
            continue
        server = obj.get("server") or ""
        if not _WORKER.search(server):
            continue
        args = obj.get("arguments")
        if not isinstance(args, dict):
            args = {}
        tool = obj.get("tool") or ""
        calls.setdefault(tid, []).append(
            {
                "at": int(created) if created else None,
                "origin": "mcpToolCall",
                "server": server,
                "tool": tool,
                "name": f"{server}.{tool}" if server else tool,
                "task_id": args.get("task_id"),
                "stage": args.get("stage"),
                "decision": args.get("decision"),
                "objective": (args.get("objective") or "")[: _OBJECTIVE_CHARS] or None,
                "findings": (args.get("findings") or "")[: _FINDINGS_CHARS] or None,
            }
        )
        seen += 1
    for items in calls.values():
        items.sort(key=lambda c: c.get("at") or 0)
    return calls


def _thread_messages(cur, thread_id: str) -> tuple[list, list]:
    users: list = []
    assistants: list = []
    try:
        rows = list(
            cur.execute(
                "select created_at_ms, item_json from thread_items "
                "where thread_id = ? and item_type = 'userMessage' order by rollout_ordinal desc limit ?",
                (thread_id, _USERS_PER_THREAD),
            )
        )
    except sqlite3.Error:
        rows = []
    for created, blob in reversed(rows):
        try:
            obj = json.loads(blob)
        except (TypeError, ValueError):
            continue
        text = _content_text(obj.get("content")) if isinstance(obj, dict) else ""
        if text:
            users.append({"at": int(created) if created else None, "text": text[: _USER_CHARS]})
    try:
        rows = list(
            cur.execute(
                "select created_at_ms, item_json from thread_items "
                "where thread_id = ? and item_type = 'agentMessage' order by rollout_ordinal desc limit ?",
                (thread_id, _ASSISTANTS_PER_THREAD),
            )
        )
    except sqlite3.Error:
        rows = []
    for created, blob in reversed(rows):
        try:
            obj = json.loads(blob)
        except (TypeError, ValueError):
            continue
        text = (obj.get("text") or "") if isinstance(obj, dict) else ""
        if text:
            assistants.append({"at": int(created) if created else None, "text": text[: _TEXT_CHARS]})
    return users, assistants


def _read(db: Path) -> list[dict]:
    meta = _thread_meta()
    records: list[dict] = []
    con = _connect(db)
    try:
        cur = con.cursor()
        turns = _turns(cur)
        calls = _worker_calls(cur)
        for tid, thread_calls in calls.items():
            if not thread_calls:
                continue
            users, assistants = _thread_messages(cur, tid)
            info = meta.get(tid) or {}
            created = info.get("created_ms") or next((c.get("at") for c in thread_calls if c.get("at")), None)
            records.append(
                {
                    "path": str(db),
                    "source": "codex-history",
                    "id": tid,
                    "cwd": info.get("cwd"),
                    "created_ms": created,
                    "title": info.get("title") or (users[0]["text"][:120] if users else tid),
                    "model": info.get("model"),
                    "tokens_used": info.get("tokens_used"),
                    "turns": turns.get(tid, []),
                    "users": users,
                    "assistants": assistants,
                    "calls": thread_calls,
                    "parse_error": None,
                }
            )
    finally:
        con.close()
    records.sort(key=lambda r: r.get("created_ms") or 0)
    return records


def scan(force: bool = False) -> list[dict]:
    """Parse the paginated Codex history (cached by db size/mtime)."""
    db = history_path()
    if not db.exists():
        return []
    signature = _signature(db)
    with _LOCK:
        if not force and _STATE["loaded"] and _STATE["signature"] == signature:
            return _STATE["records"]
        if not force:
            cached = load_json(_CACHE_FILE, {}) or {}
            if cached.get("version") == _CACHE_VERSION and cached.get("signature") == signature:
                _STATE.update(
                    {
                        "loaded": True,
                        "signature": signature,
                        "records": cached.get("records") or [],
                        "scan_ms": 0.0,
                        "error": None,
                    }
                )
                return _STATE["records"]
        started = time.time()
        try:
            records = _read(db)
            error = None
        except Exception as exc:  # noqa: BLE001 - never break the monitor
            records, error = [], f"{type(exc).__name__}: {exc}"
        _STATE.update(
            {
                "loaded": True,
                "signature": signature,
                "records": records,
                "scan_ms": round((time.time() - started) * 1000, 1),
                "error": error,
            }
        )
        try:
            save_json_atomic(
                _CACHE_FILE,
                {"version": _CACHE_VERSION, "signature": signature, "records": records},
            )
        except Exception:  # noqa: BLE001
            pass
        return records


def reset_cache() -> None:
    with _LOCK:
        _STATE.update({"loaded": False, "signature": None, "records": [], "scan_ms": 0.0, "error": None})


def thread_count() -> int:
    """Cheap thread count for source discovery (no full item scan)."""
    db = history_path()
    if not db.exists():
        return 0
    try:
        con = _connect(db)
    except sqlite3.Error:
        return 0
    try:
        return int(con.execute("select count(distinct thread_id) from thread_turns").fetchone()[0])
    except sqlite3.Error:
        return 0
    finally:
        con.close()


def summary(records: list[dict] | None = None) -> dict:
    recs = scan() if records is None else records
    calls = [c for r in recs for c in r.get("calls") or []]
    return {
        "threads": len(recs),
        "threads_in_store": thread_count(),
        "calls": len(calls),
        "with_task_id": sum(1 for c in calls if c.get("task_id")),
        "db": str(history_path()),
        "exists": history_path().exists(),
        "scan_ms": _STATE["scan_ms"],
        "error": _STATE["error"],
    }
