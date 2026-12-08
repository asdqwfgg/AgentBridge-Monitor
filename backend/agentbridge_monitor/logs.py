"""Incremental reader for AgentBridge NDJSON execution logs.

The bridge writes one line per streamed event (``session``, ``status``,
``thinking``, ``text``, ``tool_call``, ``tool_result``, ``final``) but puts no
timestamp on the line. Real times come from the matching DSH session's
``tool/call`` events keyed by callId; anything else is left blank rather than
invented.

Files are read incrementally from a byte offset, so a 600 KB log is not rescanned
on every refresh.
"""
from __future__ import annotations

import json
import threading
from collections import deque
from pathlib import Path

from . import config
from .util import clip, redact

_LOCK = threading.Lock()
_STATE: dict = {"files": {}}  # path -> {offset, partial, seq, entries: deque, mtime}
_MAX_ENTRIES = 4000
_SEED_BYTES = 256 * 1024


def _new_state() -> dict:
    return {"offset": 0, "partial": b"", "seq": 0, "entries": deque(maxlen=_MAX_ENTRIES), "mtime": 0}


def _decode_line(raw: bytes) -> dict | None:
    try:
        return json.loads(raw.decode("utf-8", errors="replace"))
    except Exception:
        return None


def _normalise(obj: dict, seq: int, ctime: int | None) -> dict:
    t = obj.get("type") or "unknown"
    entry = {"n": seq, "type": t, "t": ctime}
    if t == "session":
        entry["title"] = "会话开始"
        entry["text"] = f"sessionId={obj.get('sessionId')} · cwd={obj.get('cwd')}"
    elif t == "status":
        entry["title"] = obj.get("phase") or "status"
        entry["text"] = f"turn {obj.get('turn')}"
        entry["turn"] = obj.get("turn")
    elif t == "thinking":
        entry["title"] = "思考"
        entry["text"] = redact(obj.get("text") or "", config.MAX_FIELD_CHARS)
    elif t == "text":
        entry["title"] = "回复"
        entry["text"] = redact(obj.get("text") or "", config.MAX_FIELD_CHARS)
    elif t == "tool_call":
        entry["title"] = obj.get("tool") or "tool"
        entry["tool"] = obj.get("tool")
        entry["callId"] = obj.get("callId")
        payload = obj.get("input")
        entry["text"] = redact(json.dumps(payload, ensure_ascii=False, indent=1) if not isinstance(payload, str) else payload, config.MAX_FIELD_CHARS)
    elif t == "tool_result":
        entry["title"] = "结果" if obj.get("status") != "error" else "错误"
        entry["callId"] = obj.get("callId")
        entry["status"] = obj.get("status")
        entry["error"] = obj.get("status") not in (None, "completed", "success")
        entry["text"] = redact(str(obj.get("result") or ""), config.MAX_FIELD_CHARS)
    elif t == "final":
        entry["title"] = "最终结果"
        entry["text"] = redact(str(obj.get("text") or ""), config.MAX_FIELD_CHARS)
        entry["reason"] = (obj.get("reason") or {}).get("kind")
    elif t == "error":
        entry["title"] = "错误"
        entry["text"] = redact(str(obj.get("error") or obj.get("message") or ""), config.MAX_FIELD_CHARS)
        entry["error"] = True
    else:
        entry["title"] = t
        entry["text"] = clip(redact(json.dumps(obj, ensure_ascii=False)), 1200)
    return entry


def task_log_files(task: dict) -> list[Path]:
    """Resolve every NDJSON/runner log that belongs to this task, newest last."""
    paths: list[Path] = []
    logs = task.get("log_paths") or {}
    if isinstance(logs, dict):
        for key in ("ndjson", "external_log", "crash_log:jsonl"):
            p = logs.get(key)
            if p and Path(p).suffix == ".jsonl":
                paths.append(Path(p))
    tid = task.get("task_id")
    log_root = config.bridge_log_dir()
    if tid and log_root is not None and log_root.exists():
        for p in log_root.glob(f"{tid}.*.jsonl"):
            if p not in paths:
                paths.append(p)
    return sorted(paths, key=lambda p: p.name)


def read_task_log(task: dict, call_times: dict[str, int] | None = None) -> list[dict]:
    """Return all buffered entries for a task (incremental)."""
    files = task_log_files(task)
    out: list[dict] = []
    with _LOCK:
        for path in files:
            key = str(path)
            state = _STATE["files"].get(key)
            try:
                st = path.stat()
            except OSError:
                continue
            if state is None:
                state = _new_state()
                _STATE["files"][key] = state
                start = max(0, st.st_size - _SEED_BYTES)
                try:
                    with open(path, "rb") as fh:
                        fh.seek(start)
                        chunk = fh.read()
                except OSError:
                    continue
                if start:
                    # drop the partial first line of a tail seed
                    nl = chunk.find(b"\n")
                    chunk = chunk[nl + 1:] if nl >= 0 else b""
                state["offset"] = st.st_size
                state["partial"] = b""
                _consume(state, chunk, call_times)
            elif st.st_size < state["offset"]:
                # truncated or rewritten: restart from scratch
                _STATE["files"][key] = state = _new_state()
                start = max(0, st.st_size - _SEED_BYTES)
                try:
                    with open(path, "rb") as fh:
                        fh.seek(start)
                        chunk = fh.read()
                except OSError:
                    continue
                if start:
                    nl = chunk.find(b"\n")
                    chunk = chunk[nl + 1:] if nl >= 0 else b""
                state["offset"] = st.st_size
                _consume(state, chunk, call_times)
            elif st.st_size > state["offset"]:
                try:
                    with open(path, "rb") as fh:
                        fh.seek(state["offset"])
                        chunk = fh.read()
                except OSError:
                    continue
                state["offset"] = st.st_size
                _consume(state, chunk, call_times)
            out.extend(state["entries"])
    out.sort(key=lambda e: e["n"])
    return out


def _consume(state: dict, chunk: bytes, call_times: dict[str, int] | None) -> None:
    if not chunk:
        return
    buf = state["partial"] + chunk
    lines = buf.split(b"\n")
    state["partial"] = lines.pop() if lines else b""
    for raw in lines:
        raw = raw.strip()
        if not raw:
            continue
        obj = _decode_line(raw)
        if obj is None:
            continue
        state["seq"] += 1
        ctime = None
        cid = obj.get("callId")
        if cid and call_times:
            ctime = call_times.get(cid)
        state["entries"].append(_normalise(obj, state["seq"], ctime))


def stderr_tail(task: dict, limit: int = 40) -> list[str]:
    path = (task.get("log_paths") or {}).get("stderr")
    if not path:
        return []
    p = Path(path)
    try:
        text = p.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    lines = [ln for ln in text.splitlines() if ln.strip()]
    return [redact(clip(ln, 800)) for ln in lines[-limit:]]


def reset_cache() -> None:
    with _LOCK:
        _STATE["files"] = {}
