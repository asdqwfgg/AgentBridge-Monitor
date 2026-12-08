"""Codex rollout reader (Codex desktop, ~/.codex/sessions/YYYY/MM/DD/rollout-*.jsonl).

Only two things are needed from Codex:

* which task_id the supervisor actually dispatched through the
  ``deepseek_worker`` MCP server (the literal call arguments), and
* the supervisor's review verdict and its message context.

Current Codex invokes MCP tools through the ``exec`` custom tool, so the call is
a JavaScript snippet inside ``payload.input`` of a ``custom_tool_call``; older
rollouts use ``function_call`` with a JSON ``arguments`` string. Both shapes are
handled and the extraction is marked as a derived parse.

Read-only. Files are parsed once and cached by (path, mtime, size).
"""
from __future__ import annotations

import json
import re
import threading
import time
from pathlib import Path

from . import config
from .util import load_json, parse_iso_ms, save_json_atomic

_CACHE_VERSION = 3
_LOCK = threading.Lock()
_STATE: dict = {"by_path": {}, "loaded": False, "scan_ms": 0.0}
_CACHE_FILE = config.cache_dir() / "codex_rollouts.json"

_MCP_CALL = re.compile(r"mcp__deepseek_worker__([a-z_]+)\s*\(")
_JSON_CALL = re.compile(r'"name"\s*:\s*"(mcp__deepseek_worker__[a-z_]+)"')
_TASK_ID = re.compile(r"task_id\s*[:=]\s*[\"']([^\"']+)[\"']")
_STAGE = re.compile(r"stage\s*[:=]\s*[\"']([^\"']+)[\"']")
_DECISION = re.compile(r"decision\s*[:=]\s*[\"']([A-Za-z_]+)[\"']")
_OBJECTIVE = re.compile(r"objective\s*[:=]\s*(['\"])(.{0,4000}?)\1", re.S)


def _extract_mcp(text: str) -> list[dict]:
    calls = []
    seen = set()
    for m in _MCP_CALL.finditer(text):
        tool = m.group(1)
        tail = text[m.end(): m.end() + 8000]
        task_id = _TASK_ID.search(tail)
        stage = _STAGE.search(tail)
        decision = _DECISION.search(tail)
        objective = _OBJECTIVE.search(tail)
        key = (tool, task_id.group(1) if task_id else None, decision.group(1) if decision else None)
        if key in seen:
            continue
        seen.add(key)
        calls.append(
            {
                "tool": tool,
                "task_id": task_id.group(1) if task_id else None,
                "stage": stage.group(1) if stage else None,
                "decision": decision.group(1) if decision else None,
                "objective": objective.group(2)[:1200] if objective else None,
            }
        )
    return calls


def _parse_rollout(path: Path, size: int, mtime: int, first_line: str) -> dict:
    rec = {
        "path": str(path),
        "size": size,
        "mtime": mtime,
        "id": None,
        "cwd": None,
        "created_ms": None,
        "parent_id": None,
        "thread_source": None,
        "users": [],
        "assistants": [],
        "calls": [],
        "parse_error": None,
    }
    try:
        meta = json.loads(first_line)
        payload = meta.get("payload") or {}
        rec["id"] = payload.get("id")
        rec["cwd"] = payload.get("cwd")
        rec["created_ms"] = parse_iso_ms(payload.get("timestamp")) or parse_iso_ms(meta.get("timestamp"))
        rec["parent_id"] = payload.get("parent_thread_id")
        rec["thread_source"] = payload.get("thread_source") or ((payload.get("source") or {}).get("subagent") or {}).get("other")
    except Exception as exc:
        rec["parse_error"] = f"meta: {exc}"

    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            next(fh, None)  # meta line already handled
            for line in fh:
                if not line or line[0] != "{":
                    continue
                is_call = '"mcp__deepseek_worker__' in line or '"custom_tool_call"' in line or '"function_call"' in line
                is_user = '"role": "user"' in line
                if not (is_call or is_user):
                    continue
                try:
                    obj = json.loads(line)
                except Exception:
                    continue
                payload = obj.get("payload") or {}
                ptype = payload.get("type")
                ts = parse_iso_ms(obj.get("timestamp"))
                if ptype == "message" and payload.get("role") == "assistant":
                    text = "".join(
                        c.get("text") or ""
                        for c in (payload.get("content") or [])
                        if isinstance(c, dict) and c.get("type") in ("output_text", "text")
                    ).strip()
                    if text and len(rec["assistants"]) < 12:
                        rec["assistants"].append({"at": ts, "text": text[:6000]})
                elif ptype == "message" and payload.get("role") == "user":
                    text = "".join(
                        c.get("text") or ""
                        for c in (payload.get("content") or [])
                        if isinstance(c, dict) and c.get("type") in ("input_text", "text")
                    ).strip()
                    if text and len(rec["users"]) < 6:
                        rec["users"].append({"at": ts, "text": text[:4000]})
                elif ptype in ("custom_tool_call", "function_call"):
                    blob = payload.get("input") or payload.get("arguments") or ""
                    if not isinstance(blob, str):
                        blob = json.dumps(blob, ensure_ascii=False)
                    if "deepseek_worker" not in blob:
                        continue
                    for call in _extract_mcp(blob):
                        call["at"] = ts
                        call["origin"] = ptype
                        call["name"] = payload.get("name")
                        rec["calls"].append(call)
    except Exception as exc:
        rec["parse_error"] = f"{type(exc).__name__}: {exc}"
    rec["calls"].sort(key=lambda c: c.get("at") or 0)
    return rec


def sessions_root() -> Path:
    return config.codex_home() / "sessions"


def reset_cache() -> None:
    with _LOCK:
        _STATE.clear()
        _STATE.update({"by_path": {}, "loaded": False, "scan_ms": 0.0})
    try:
        from . import codex_history

        codex_history.reset_cache()
    except Exception:  # noqa: BLE001 - optional store
        pass


def _discover() -> list[Path]:
    root = sessions_root()
    if not root.exists():
        return []
    return list(root.rglob("rollout-*.jsonl"))


def scan(force: bool = False) -> list[dict]:
    with _LOCK:
        if not _STATE["loaded"] or force:
            cached = load_json(_CACHE_FILE, {}) or {}
            if cached.get("version") == _CACHE_VERSION:
                _STATE["by_path"] = cached.get("by_path", {})
            _STATE["loaded"] = True
        started = time.time()
        by_path = _STATE["by_path"]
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
            try:
                with open(path, "r", encoding="utf-8", errors="replace") as fh:
                    first = fh.readline()
            except OSError:
                continue
            by_path[key] = _parse_rollout(path, size, mtime, first)
        for key in list(by_path):
            if key not in seen:
                by_path.pop(key, None)
        _STATE["scan_ms"] = round((time.time() - started) * 1000, 1)
        save_json_atomic(_CACHE_FILE, {"version": _CACHE_VERSION, "by_path": by_path})
        recs = sorted(by_path.values(), key=lambda r: r.get("created_ms") or 0, reverse=True)
    return _merge_history(recs, force)


def _merge_history(rollouts: list[dict], force: bool) -> list[dict]:
    """Merge the paginated Codex history (v26+) with the legacy rollout records."""
    try:
        from . import codex_history

        history = codex_history.scan(force=force)
    except Exception:  # noqa: BLE001 - the optional store must never break the scan
        history = []
    if not history:
        return rollouts
    merged = list(rollouts) + list(history)
    merged.sort(key=lambda r: r.get("created_ms") or 0, reverse=True)
    return merged


def summary() -> dict:
    recs = scan()
    rollouts = [r for r in recs if r.get("source") != "codex-history"]
    history = [r for r in recs if r.get("source") == "codex-history"]
    calls = [c for r in recs for c in r.get("calls") or []]
    try:
        from . import codex_history

        history_summary = codex_history.summary(history)
    except Exception:  # noqa: BLE001
        history_summary = {}
    return {
        "rollouts": len(rollouts),
        "mcp_calls": len(calls),
        "with_task_id": sum(1 for c in calls if c.get("task_id")),
        "history_threads": len(history),
        "history_calls": sum(len(r.get("calls") or []) for r in history),
        "scan_ms": _STATE["scan_ms"],
        "root": str(sessions_root()),
        "history": history_summary,
        "errors": [f"{Path(r['path']).name}: {r['parse_error']}" for r in recs if r.get("parse_error")][:10],
    }
