"""Bundled synthetic demonstration data."""
from __future__ import annotations

import copy
import json
import time
from pathlib import Path

_DATA: dict | None = None


def data() -> dict:
    global _DATA
    if _DATA is None:
        try:
            _DATA = json.loads((Path(__file__).with_name("demo_data.json")).read_text(encoding="utf-8"))
        except Exception:
            _DATA = {"entries": [], "streams": {}, "notice": "demo data unavailable"}
    return _DATA


_KEYS = ("at", "created_ms", "updated_ms", "result_at", "last_event_ms")


def _shift(value, delta: int):
    if isinstance(value, dict):
        return {k: (_shift(v, delta) if k in _KEYS else _shift(v, delta)) for k, v in value.items()}
    if isinstance(value, list):
        return [_shift(v, delta) for v in value]
    return value


def _shift_all(payload):
    """Move every timestamp so the newest demo event is a few minutes ago."""
    stamps = []

    def walk(v):
        if isinstance(v, dict):
            for k, x in v.items():
                if k in _KEYS and isinstance(x, (int, float)):
                    stamps.append(x)
                else:
                    walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)

    walk(payload)
    if not stamps:
        return payload
    delta = int(time.time() * 1000) - 6 * 60 * 1000 - int(max(stamps))
    if abs(delta) < 60_000:
        return payload
    def apply(v):
        if isinstance(v, dict):
            return {k: (int(x + delta) if k in _KEYS and isinstance(x, (int, float)) else apply(x)) for k, x in v.items()}
        if isinstance(v, list):
            return [apply(x) for x in v]
        return v
    return apply(payload)


def entries() -> list[dict]:
    return copy.deepcopy(_shift_all(data().get("entries") or []))


def stream(task_id: str) -> dict | None:
    payload = (data().get("streams") or {}).get(task_id)
    if payload is None:
        return None
    out = _shift_all(copy.deepcopy(payload))
    out["demo"] = True
    return out


def documents() -> list[dict]:
    docs = []
    for entry in entries():
        payload = stream(entry["id"]) or {}
        parts = [entry.get("title") or "", entry.get("project") or ""]
        for rev in payload.get("revisions") or []:
            instruction = rev.get("instruction") or {}
            parts.append(instruction.get("text") or "")
            for attempt in rev.get("attempts") or []:
                for item in attempt.get("items") or []:
                    if item.get("kind") in ("assistant", "final", "user_input"):
                        parts.append(item.get("text") or "")
                    elif item.get("kind") == "tool":
                        parts.append(f"{item.get('name')} {item.get('args') or ''} {item.get('result') or ''}")
            review = rev.get("review") or {}
            parts.append(review.get("findings") or "")
        docs.append(
            {
                "kind": "demo",
                "id": entry["id"],
                "title": entry.get("title") or entry["id"],
                "project": entry.get("project"),
                "text": "\n".join(p for p in parts if p),
                "at": entry.get("updated_ms"),
            }
        )
    return docs
