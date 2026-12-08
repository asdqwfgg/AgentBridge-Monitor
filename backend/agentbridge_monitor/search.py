"""Small local search index over tasks, Codex sessions and recent DSH sessions.

Built once per process in a background thread.  It never re-reads the whole
history for every query and never touches the original files.
"""
from __future__ import annotations

import threading
import time

from . import codex, config, db, demo, sessions, stream

_LOCK = threading.Lock()
_STATE: dict = {"ready": False, "building": False, "docs": [], "built_at": None, "error": None}
_MAX_SESSIONS = 24
_MAX_TEXT = 24000


def _bridge_docs() -> list[dict]:
    if not config.bridge_root():
        return []
    docs = []
    try:
        tasks = db.list_tasks()
    except Exception:
        return []
    for task in tasks:
        text = " ".join(
            str(task.get(k) or "")
            for k in ("objective", "result_summary", "review_findings", "last_error", "stage", "task_id")
        )
        docs.append(
            {
                "kind": "task",
                "id": task["task_id"],
                "title": (task.get("objective") or task["task_id"]).splitlines()[0][:120],
                "project": task.get("project_id"),
                "text": text[:_MAX_TEXT],
                "at": task.get("updated_at"),
            }
        )
    return docs


def _codex_docs() -> list[dict]:
    docs = []
    for rec in codex.scan():
        text = " ".join(
            [u.get("text") or "" for u in rec.get("users") or []]
            + [a.get("text") or "" for a in rec.get("assistants") or []]
            + [f"{c.get('tool')} {c.get('task_id') or ''} {c.get('stage') or ''}" for c in rec.get("calls") or []]
        )
        docs.append(
            {
                "kind": "codex",
                "id": f"codex:{rec.get('id')}",
                "title": (rec.get("users") or [{}])[0].get("text", "")[:120] or str(rec.get("id")),
                "project": rec.get("cwd"),
                "text": text[:_MAX_TEXT],
                "at": rec.get("created_ms"),
            }
        )
    return docs


def _dsh_docs() -> list[dict]:
    by_id = sessions.scan()
    files = sorted(by_id.values(), key=lambda r: r.get("mtime") or 0, reverse=True)[:_MAX_SESSIONS]
    docs = []
    for rec in files:
        first = rec.get("first_user_text") or ""
        first_line = first.splitlines()[0] if first.strip() else ""
        tools = " ".join(str(t.get("name") or "") for t in rec.get("tool_calls") or [])
        text = "\n".join([first, rec.get("cwd") or "", tools])
        docs.append(
            {
                "kind": "dsh",
                "id": f"dsh:{rec.get('id')}",
                "title": (rec.get("title") or first_line or rec.get("id"))[:120],
                "project": rec.get("cwd"),
                "text": text[:_MAX_TEXT],
                "at": rec.get("last_event_ms") or rec.get("mtime"),
            }
        )
    return docs


def _build() -> None:
    try:
        docs = _bridge_docs() + _codex_docs() + _dsh_docs() + demo.documents()
        with _LOCK:
            _STATE.update({"docs": docs, "ready": True, "building": False, "built_at": int(time.time() * 1000)})
    except Exception as exc:
        with _LOCK:
            _STATE.update({"error": f"{type(exc).__name__}: {exc}", "building": False, "ready": True})


def ensure_index() -> None:
    with _LOCK:
        if _STATE["ready"] or _STATE["building"]:
            return
        _STATE["building"] = True
    threading.Thread(target=_build, name="search-index", daemon=True).start()


def reset() -> None:
    with _LOCK:
        _STATE.update({"ready": False, "building": False, "docs": [], "built_at": None, "error": None})


def query(text: str, limit: int = 20) -> dict:
    q = (text or "").strip().lower()
    ensure_index()
    with _LOCK:
        ready = _STATE["ready"]
        docs = list(_STATE["docs"])
        error = _STATE["error"]
    if not q:
        return {"ready": ready, "items": [], "error": error}
    scored = []
    for doc in docs:
        haystack = f"{doc.get('title') or ''}\n{doc.get('text') or ''}".lower()
        hits = haystack.count(q)
        if not hits:
            continue
        idx = haystack.find(q)
        start = max(0, idx - 60)
        snippet = (doc.get("title") or "") + " · " + (doc.get("text") or "")[start : start + 220].replace("\n", " ")
        score = hits + (4 if q in (doc.get("title") or "").lower() else 0)
        scored.append((score, doc, snippet))
    scored.sort(key=lambda item: item[0], reverse=True)
    return {
        "ready": ready,
        "error": error,
        "items": [
            {
                "kind": doc.get("kind"),
                "id": doc.get("id"),
                "title": doc.get("title"),
                "project": doc.get("project"),
                "snippet": snippet.strip(),
                "at": doc.get("at"),
            }
            for _, doc, snippet in scored[: max(1, min(limit, 50))]
        ],
    }
