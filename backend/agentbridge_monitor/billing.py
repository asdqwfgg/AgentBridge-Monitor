"""Request-level usage accounting and CNY cost estimation.

Rules enforced here:

* one cost record per model request (``assistant/message`` with usage) — streamed
  cumulative usage is never summed repeatedly;
* ``outputTokens`` already contains reasoning tokens, so reasoning is never
  added a second time;
* cache-hit and cache-miss input are priced separately, at the tier (peak or
  off-peak) that was in force at the request timestamp;
* a model outside the verified rate table is reported as UNPRICED, never as 0.

The official balance / official daily debit come from the already-installed
local balance synchronization snapshot (``<DSH_HOME>/.dshw-usage.json``), which
polls ``https://api.deepseek.com/user/balance`` with the host-managed key. The
monitor only reads that snapshot; it never touches the key itself and clearly
separates the official numbers from the local estimate.
"""
from __future__ import annotations

import json
import threading
from collections import defaultdict
from datetime import datetime, timedelta

from . import config, pricing, sessions
from .util import CN, cn_day, load_json, now_ms

_LOCK = threading.Lock()
_STATE: dict = {"fingerprint": None, "aggregate": None, "ledger": None, "ledger_mtime": None}


def _fingerprint() -> tuple:
    by_id = sessions.scan()
    return (
        len(by_id),
        sum(len(r.get("requests") or []) for r in by_id.values()),
        max((r.get("mtime") or 0) for r in by_id.values()) if by_id else 0,
    )


def _new_bucket() -> dict:
    return {
        "requests": 0,
        "cache_hit": 0,
        "cache_miss": 0,
        "cache_write": 0,
        "output": 0,
        "cost": 0.0,
        "unpriced": 0,
        "peak": 0,
        "offpeak": 0,
    }


def _add(bucket: dict, req: dict, cost: float | None, tier: str) -> None:
    bucket["requests"] += 1
    bucket["cache_hit"] += req["cache_read"]
    bucket["cache_miss"] += req["input"]
    bucket["cache_write"] += req["cache_write"]
    bucket["output"] += req["output"]
    bucket["peak" if tier == "peak" else "offpeak"] += 1
    if cost is None:
        bucket["unpriced"] += 1
    else:
        bucket["cost"] += cost


def _finish(bucket: dict) -> dict:
    if bucket["requests"]:
        bucket["cost"] = round(bucket["cost"], 6)
        bucket["cost_per_request"] = round(bucket["cost"] / bucket["requests"], 6)
    return bucket


def _task_index(tasks: list[dict]) -> dict[str, dict]:
    idx = {}
    for t in tasks:
        sid = t.get("session_id")
        if not sid:
            continue
        prev = idx.get(sid)
        if prev is None or (t.get("updated_at") or "") >= (prev.get("updated_at") or ""):
            idx[sid] = t
    return idx


def aggregate(tasks: list[dict], days: int = 30) -> dict:
    fp = _fingerprint()
    with _LOCK:
        if _STATE["fingerprint"] == fp and _STATE["aggregate"] is not None:
            agg = _STATE["aggregate"]
            return _slice(agg, days)

    by_id = sessions.scan()
    task_by_session = _task_index(tasks)
    total = _new_bucket()
    per_day = defaultdict(_new_bucket)
    per_model = defaultdict(_new_bucket)
    per_session = defaultdict(_new_bucket)
    per_workspace = defaultdict(_new_bucket)
    per_task = defaultdict(_new_bucket)
    unpriced_models = defaultdict(int)
    calls = []

    for sid, rec in by_id.items():
        task = task_by_session.get(sid)
        task_id = task.get("task_id") if task else None
        cwd = rec.get("cwd") or "(未知工作区)"
        for req in rec.get("requests") or []:
            ts = req.get("time") or rec.get("created_ms") or 0
            # cost/tier are precomputed and cached per session file; recompute
            # only for records written by an older cache version.
            if "cost" in req:
                cost = req.get("cost")
                tier = req.get("tier") or pricing.tier(ts)
            else:
                tier = pricing.tier(ts)
                cost = pricing.cost_cny(
                    req.get("model"), ts, req.get("cache_read") or 0, req.get("input") or 0, req.get("output") or 0
                )
            if cost is None:
                unpriced_models[str(req.get("model") or "(空模型名)")] += 1
            _add(total, req, cost, tier)
            _add(per_day[cn_day(ts)], req, cost, tier)
            _add(per_model[str(req.get("model") or "(空模型名)")], req, cost, tier)
            _add(per_session[sid], req, cost, tier)
            _add(per_workspace[cwd], req, cost, tier)
            _add(per_task[task_id or "(未关联会话)"], req, cost, tier)
            calls.append((ts, cost or 0.0))

    agg = {
        "fingerprint": fp,
        "generated_at": now_ms(),
        "total": _finish(total),
        "per_day": {d: _finish(b) for d, b in per_day.items()},
        "per_model": {m: _finish(b) for m, b in per_model.items()},
        "per_session": {s: _finish(b) for s, b in per_session.items()},
        "per_workspace": {w: _finish(b) for w, b in per_workspace.items()},
        "per_task": {t: _finish(b) for t, b in per_task.items()},
        "unpriced_models": dict(unpriced_models),
        "session_meta": {
            sid: {
                "cwd": rec.get("cwd"),
                "created_ms": rec.get("created_ms"),
                "last_event_ms": rec.get("last_event_ms"),
                "path": rec.get("path"),
                "title": rec.get("title"),
            }
            for sid, rec in by_id.items()
        },
    }
    with _LOCK:
        _STATE["fingerprint"] = fp
        _STATE["aggregate"] = agg
    return _slice(agg, days)


def _window_days(days: int) -> list[str]:
    today = datetime.now(CN).date()
    return [(today - timedelta(days=i)).isoformat() for i in range(days - 1, -1, -1)]


def _slice(agg: dict, days: int) -> dict:
    window = _window_days(days)
    day_rows = []
    for day in window:
        b = agg["per_day"].get(day) or _finish(_new_bucket())
        day_rows.append({"day": day, **b})
    window_set = set(window)
    total_window = _new_bucket()
    for day in window:
        b = agg["per_day"].get(day)
        if not b:
            continue
        for key in ("requests", "cache_hit", "cache_miss", "cache_write", "output", "unpriced", "peak", "offpeak"):
            total_window[key] += b[key]
        total_window["cost"] += b["cost"]

    tasks_rows = []
    for tid, b in sorted(agg["per_task"].items(), key=lambda kv: -kv[1]["cost"]):
        tasks_rows.append({"task_id": tid, **b})

    models_rows = []
    for model, b in sorted(agg["per_model"].items(), key=lambda kv: -kv[1]["cost"]):
        models_rows.append({"model": model, **b})

    workspaces = []
    for ws, b in sorted(agg["per_workspace"].items(), key=lambda kv: -kv[1]["cost"])[:30]:
        workspaces.append({"workspace": ws, **b})

    sessions_rows = []
    for sid, b in sorted(agg["per_session"].items(), key=lambda kv: -kv[1]["cost"])[:40]:
        meta = agg["session_meta"].get(sid) or {}
        sessions_rows.append(
            {
                "session_id": sid,
                "cwd": meta.get("cwd"),
                "last_event_ms": meta.get("last_event_ms"),
                **b,
            }
        )

    return {
        "currency": pricing.CURRENCY,
        "window_days": days,
        "total_all_time": agg["total"],
        "window_total": _finish(total_window),
        "days": day_rows,
        "models": models_rows,
        "tasks": tasks_rows,
        "workspaces": workspaces,
        "sessions": sessions_rows,
        "unpriced_models": agg["unpriced_models"],
        "session_count": len(agg["session_meta"]),
        "generated_at": agg["generated_at"],
    }


def ledger() -> dict | None:
    # Optional snapshot written by a locally installed DSH balance widget.
    path = config.dsh_home() / ".dshw-usage.json"
    if not path.exists():
        return None
    try:
        st = path.stat()
    except OSError:
        return None
    mtime = int(st.st_mtime * 1000)
    with _LOCK:
        if _STATE["ledger_mtime"] == mtime and _STATE["ledger"] is not None:
            return _STATE["ledger"]
    data = load_json(path)
    if not isinstance(data, dict):
        return None
    accounting = data.get("accounting") or {}
    books = accounting.get("books") or {}
    active_key = accounting.get("active")
    book = books.get(active_key) or {}
    days = book.get("days") or {}
    last_day = max(days) if days else None
    official_days = []
    for day in sorted(days):
        d = days[day]
        units = d.get("lastUnits")
        opening = d.get("openingUnits")
        debit = d.get("debitUnits")
        official_days.append(
            {
                "day": day,
                "debit": round(debit / 1e8, 4) if isinstance(debit, (int, float)) else None,
                "balance": round(units / 1e8, 2) if isinstance(units, (int, float)) else None,
                "opening": round(opening / 1e8, 2) if isinstance(opening, (int, float)) else None,
                "last_at": d.get("lastAt"),
                "credit": round((d.get("creditUnits") or 0) / 1e8, 2),
            }
        )
    result = {
        "source": "本机既有余额同步快照（DSH 余额控件调用官方 /user/balance）",
        "path": str(path),
        "mtime": mtime,
        "currency": book.get("currency") or "CNY",
        "balance": round(data["lastBalance"], 2) if isinstance(data.get("lastBalance"), (int, float)) else None,
        "today_usage": data.get("todayUsage"),
        "day_start": data.get("dayStart"),
        "balance_at": last_day and days[last_day].get("lastAt"),
        "official_days": official_days[-40:],
        "history": data.get("history") or {},
        "stale_seconds": round((now_ms() - mtime) / 1000, 1),
    }
    with _LOCK:
        _STATE["ledger"] = result
        _STATE["ledger_mtime"] = mtime
    return result


def codex_note() -> dict:
    """Codex runs on its own subscription model; kept out of DeepSeek costs."""
    model = None
    try:
        for line in (config.codex_home() / "config.toml").read_text(encoding="utf-8", errors="replace").splitlines():
            s = line.strip()
            if s.startswith("model") and "=" in s and "provider" not in s:
                model = s.split("=", 1)[1].strip().strip('"')
                break
    except OSError:
        pass
    return {
        "model": model,
        "billing": "Codex 订阅制（不消耗 DeepSeek API 余额）",
        "separate": True,
    }


def summary(tasks: list[dict], days: int = 30) -> dict:
    agg = aggregate(tasks, days)
    led = ledger()
    coverage = []
    if led:
        official = {d["day"]: d for d in led["official_days"]}
        for row in agg["days"]:
            off = official.get(row["day"])
            est = row["cost"]
            coverage.append(
                {
                    "day": row["day"],
                    "estimate": est,
                    "official_debit": (off or {}).get("debit"),
                    "ratio": round(est / off["debit"], 3) if off and off.get("debit") else None,
                }
            )
    agg["ledger"] = led
    agg["coverage"] = coverage
    agg["pricing"] = {
        "currency": pricing.CURRENCY,
        "source": pricing.PRICING_SOURCE,
        "fetched_at": pricing.PRICING_FETCHED_AT,
        "note": pricing.PRICING_NOTE,
        "peak_windows": "09:00-12:00 / 14:00-18:00（周一至周五，北京时间，不含法定节假日）",
        "offpeak_factor": 0.5,
        "table": pricing.rate_table(),
    }
    agg["codex"] = codex_note()
    return agg
