"""HTTP-facing data assembly for the monitor.

Every function here is read-only and side-effect free. Expensive collectors
(DSH session scan, Codex scan, process table, GPU) are cached by their own
modules; handlers only slice and shape.
"""
from __future__ import annotations

import hashlib
import re
from collections import defaultdict
from pathlib import Path

from . import billing, chain, codex, config, db, demo, logs, research, sessions, stream, system
from .util import cn_day, clip, iso_local, now_ms, redact

_TASK_ID_RE = re.compile(r"^[A-Za-z0-9._\-]{1,120}$")

_STATUS_LABEL = {
    "RUNNING": "运行中",
    "WAITING_REVIEW": "待审核",
    "ACCEPTED": "已验收",
    "BLOCKED": "阻塞",
    "CANCELLED": "已取消",
    "INTERRUPTED": "已中断",
    "FAILED": "失败",
    "SUBMITTED": "已提交",
    "QUEUED": "排队中",
}


def _task_rows() -> list[dict]:
    tasks = db.list_tasks()
    codex_recs = codex.scan()
    by_id = sessions.scan()
    codex_links = defaultdict(int)
    for rec in codex_recs:
        for call in rec.get("calls") or []:
            if call.get("task_id"):
                codex_links[call["task_id"]] += 1
    rows = []
    for t in tasks:
        sid = t.get("session_id")
        sess = by_id.get(sid) if sid else None
        ident = system.identity(t.get("process_id"), t.get("process_start_time"))
        created = _ts(t.get("created_at"))
        updated = _ts(t.get("updated_at"))
        db_start = int((t.get("process_start_time") or 0) * 1000) or None
        # A running task must be measured against *now*, not its last database
        # write; the database write time is only the end for finished tasks.
        if t.get("status") == "RUNNING" and ident.get("alive"):
            end = now_ms()
        else:
            end = updated or now_ms()
        # Verified WMI creation time wins over the recorded start; both come from
        # the same process identity proof.
        if ident.get("verified") and ident.get("created_epoch"):
            start = int(ident["created_epoch"] * 1000)
        else:
            start = db_start or created
        runtime_verified = bool(ident.get("verified") or db_start)
        logs = t.get("log_paths") or {}
        has_log = bool(logs.get("ndjson"))
        log_root = config.bridge_log_dir()
        if not has_log and log_root is not None and log_root.exists():
            has_log = any(log_root.glob(f"{t['task_id']}.*.jsonl"))
        rows.append(
            {
                "task_id": t["task_id"],
                "project_id": t.get("project_id"),
                "stage": t.get("stage"),
                "status": t.get("status"),
                "status_label": _STATUS_LABEL.get(t.get("status"), t.get("status")),
                "revision": t.get("revision"),
                "attempts": t.get("attempts"),
                "owner": t.get("owner"),
                "execution_class": t.get("execution_class"),
                "created_ms": created,
                "created_at": t.get("created_at"),
                "updated_ms": updated,
                "updated_at": t.get("updated_at"),
                "elapsed_s": round(max(0, end - start) / 1000, 1) if start else None,
                "runtime_verified": runtime_verified,
                "runtime_start_ms": start,
                "session_id": sid,
                "session_linked": bool(sess),
                "session_requests": len(sess.get("requests") or []) if sess else 0,
                "tool_calls": len(sess.get("tool_calls") or []) if sess else 0,
                "codex_linked": codex_links.get(t["task_id"], 0) > 0,
                "codex_calls": codex_links.get(t["task_id"], 0),
                "pid": t.get("process_id"),
                "pid_alive": ident.get("alive"),
                "pid_verified": ident.get("verified"),
                "pid_detail": ident.get("detail"),
                "process_name": ident.get("name"),
                "exit_code": t.get("exit_code"),
                "review_decision": t.get("review_decision"),
                "reviewed_by": t.get("reviewed_by"),
                "reviewed_at": t.get("reviewed_at"),
                "last_error": clip(redact(str(t.get("last_error") or "")), 500),
                "objective": clip(redact(str(t.get("objective") or "")), 400),
                "working_directory": t.get("working_directory"),
                "output_dir": t.get("output_dir"),
                "log_paths": t.get("log_paths") or {},
                "has_log": has_log,
                "cost_note": "费用按会话归集",
            }
        )
    return rows


def _ts(value: str | None) -> int | None:
    from .util import parse_iso_ms

    return parse_iso_ms(value)


def tasks_payload(q: str = "", status: str = "", limit: int = 200) -> dict:
    rows = _task_rows()
    known = {r["task_id"] for r in rows}
    unlinked = chain.unlinked_codex(codex.scan(), known)
    if q:
        needle = q.lower()
        rows = [
            r
            for r in rows
            if needle in (r["task_id"] or "").lower()
            or needle in (r["stage"] or "").lower()
            or needle in (r["objective"] or "").lower()
            or needle in (r["session_id"] or "").lower()
            or needle in (r.get("last_error") or "").lower()
        ]
    if status:
        rows = [r for r in rows if r["status"] == status]
    return {
        "tasks": rows[:limit],
        "total": len(rows),
        "statuses": sorted({r["status"] for r in rows}),
        "unlinked_codex_calls": unlinked[:20],
        "generated_at": now_ms(),
    }


def task_detail(task_id: str) -> dict | None:
    if not _TASK_ID_RE.match(task_id):
        return None
    tasks = db.list_tasks()
    task = next((t for t in tasks if t["task_id"] == task_id), None)
    if not task:
        return None
    events = db.task_events(task_id, limit=500)
    codex_recs = codex.scan()
    by_id = sessions.scan()
    sess = by_id.get(task.get("session_id") or "")
    definition = db.task_definition(task_id) or {}
    prompt = db.task_prompt(task_id)
    ident = system.identity(task.get("process_id"), task.get("process_start_time"))
    return {
        "task": {
            **{k: v for k, v in task.items() if k != "instruction_history"},
            "objective": clip(redact(str(task.get("objective") or "")), 4000),
            "last_error": clip(redact(str(task.get("last_error") or "")), 2000),
            "result_summary": clip(redact(str(task.get("result_summary") or "")), 6000),
            "review_findings": clip(redact(str(task.get("review_findings") or "")), 4000),
        },
        "definition": definition,
        "prompt_excerpt": clip(redact(prompt or ""), 6000),
        "events": events,
        "identity": ident,
        "session": {
            "id": sess.get("id"),
            "cwd": sess.get("cwd"),
            "created_ms": sess.get("created_ms"),
            "last_event_ms": sess.get("last_event_ms"),
            "requests": len(sess.get("requests") or []),
            "tool_calls": len(sess.get("tool_calls") or []),
            "path": sess.get("path"),
        }
        if sess
        else None,
        "chain": chain.build(task, codex_recs, sess, events),
    }


def chain_payload(task_id: str) -> dict | None:
    detail = task_detail(task_id)
    if not detail:
        return None
    return {
        "task_id": task_id,
        "status": detail["task"].get("status"),
        "objective": clip(detail["task"].get("objective") or "", 800),
        "stage_name": detail["task"].get("stage"),
        "chain": detail["chain"],
        "generated_at": now_ms(),
    }


def _session_call_times(sess: dict | None) -> dict[str, int]:
    if not sess:
        return {}
    return {c.get("callId"): c.get("time") for c in sess.get("tool_calls") or [] if c.get("callId")}


def log_payload(task_id: str, after: int = 0, limit: int = 800) -> dict | None:
    if not _TASK_ID_RE.match(task_id):
        return None
    tasks = db.list_tasks()
    task = next((t for t in tasks if t["task_id"] == task_id), None)
    if not task:
        return None
    by_id = sessions.scan()
    sess = by_id.get(task.get("session_id") or "")
    entries = logs.read_task_log(task, _session_call_times(sess))
    fresh = [e for e in entries if e["n"] > after]
    tail = fresh[-limit:] if limit else fresh
    return {
        "task_id": task_id,
        "status": task.get("status"),
        "session_id": task.get("session_id"),
        "files": [str(p) for p in logs.task_log_files(task)],
        "total": len(entries),
        "next": (tail[-1]["n"] if tail else after),
        "lines": tail,
        "stderr": logs.stderr_tail(task),
        "generated_at": now_ms(),
    }


def overview() -> dict:
    rows = _task_rows() if config.bridge_root() else []
    bill = billing.summary(_tasks_safe(), days=30)
    today = bill["days"][-1] if bill["days"] else None
    hist = bill.get("ledger") or {}
    res = research.snapshot()
    sys_snap = system.snapshot()
    dbstat = db.db_status()

    running = [r for r in rows if r["status"] == "RUNNING"]
    waiting = [r for r in rows if r["status"] == "WAITING_REVIEW"]
    anomalies = _anomalies(rows)
    active = res.get("active") or {}
    tr = (active.get("training") or {}).get("last") if active else None
    return {
        "generated_at": now_ms(),
        "counts": {
            "total": len(rows),
            "running": len(running),
            "waiting_review": len(waiting),
            "accepted": sum(1 for r in rows if r["status"] == "ACCEPTED"),
            "abnormal": len(anomalies),
        },
        "running": running,
        "waiting": waiting,
        "anomalies": anomalies[:8],
        "billing": {
            "today_cost": (today or {}).get("cost"),
            "today_requests": (today or {}).get("requests"),
            "today_unpriced": (today or {}).get("unpriced"),
            "window_cost": (bill.get("window_total") or {}).get("cost"),
            "balance": hist.get("balance"),
            "balance_at": hist.get("balance_at"),
            "official_today_debit": _official_today(hist),
            "currency": bill.get("currency"),
            "ledger_stale_s": hist.get("stale_seconds"),
        },
        "gpu": (sys_snap.get("gpu") or [None])[0],
        "gpu_at": sys_snap.get("gpu_at"),
        "gpu_error": sys_snap.get("gpu_error"),
        "research": {
            "active_seed": active.get("seed") if active else None,
            "epoch": (tr or {}).get("epoch"),
            "j_rel": (tr or {}).get("j_rel_mean"),
            "updated_ms": ((active.get("training") or {}).get("mtime") if active else None),
            "processes": res.get("process_count"),
            "converged": (active.get("training") or {}).get("converged") if active else None,
        },
        "health": {
            "db_ok": dbstat.get("ok"),
            "db_error": dbstat.get("error"),
            "dsh_sessions": sessions.summary(),
            "codex": codex.summary(),
            "ledger_present": bool(hist),
            "ledger_stale_s": hist.get("stale_seconds"),
            "monitor_cost_calls": 0,
        },
    }


def _official_today(led: dict) -> float | None:
    if not led:
        return None
    days = led.get("official_days") or []
    if not days:
        return None
    last = days[-1]
    if last.get("day") == cn_day(now_ms()):
        return last.get("debit")
    return None


def _anomalies(rows: list[dict]) -> list[dict]:
    out = []
    now = now_ms()
    for r in rows:
        status = r["status"]
        if status in ("BLOCKED", "INTERRUPTED", "FAILED"):
            out.append(
                {
                    "task_id": r["task_id"],
                    "kind": f"{r['status_label']}",
                    "detail": r.get("last_error") or "无错误说明",
                    "at": r.get("updated_ms") or r.get("created_ms"),
                }
            )
        elif status == "RUNNING":
            if r.get("pid") and r.get("pid_alive") is False:
                out.append(
                    {
                        "task_id": r["task_id"],
                        "kind": "运行中但进程不存在",
                        "detail": r.get("pid_detail") or "",
                        "at": r.get("updated_ms"),
                    }
                )
            elif (
                r.get("updated_ms")
                and now - r["updated_ms"] > 2 * 3600 * 1000
                and not (r.get("pid_alive") and r.get("pid_verified"))
            ):
                out.append(
                    {
                        "task_id": r["task_id"],
                        "kind": "超过 2 小时无进展",
                        "detail": "数据库 updated_at 未更新，且没有已核验的存活进程",
                        "at": r.get("updated_ms"),
                    }
                )
        elif status == "WAITING_REVIEW" and r.get("updated_ms") and now - r["updated_ms"] > 24 * 3600 * 1000:
            out.append(
                {
                    "task_id": r["task_id"],
                    "kind": "待审核超过 24 小时",
                    "detail": "等待 supervisor 决定",
                    "at": r.get("updated_ms"),
                }
            )
        if (r.get("attempts") or 0) >= 3 and status != "ACCEPTED":
            out.append(
                {
                    "task_id": r["task_id"],
                    "kind": f"已重试 {r['attempts']} 次",
                    "detail": r.get("last_error") or "",
                    "at": r.get("updated_ms"),
                }
            )
    out.sort(key=lambda a: a.get("at") or 0, reverse=True)
    return out


def _tasks_safe() -> list[dict]:
    if not config.bridge_root():
        return []
    try:
        return db.list_tasks()
    except Exception:
        return []


def billing_payload(days: int = 30) -> dict:
    days = max(1, min(365, int(days)))
    return billing.summary(_tasks_safe(), days=days)


def research_payload() -> dict:
    snap = research.snapshot()
    sys_snap = system.snapshot()
    return {"research": snap, "gpu": sys_snap.get("gpu"), "gpu_at": sys_snap.get("gpu_at"), "generated_at": now_ms()}


def system_payload() -> dict:
    snap = system.snapshot()
    return {
        **snap,
        "env": config.env_report(),
        "db": db.db_status(),
        "dsh": sessions.summary(),
        "codex": codex.summary(),
        "generated_at": now_ms(),
    }


def health() -> dict:
    return {
        "ok": True,
        "generated_at": now_ms(),
        "db": db.db_status(),
        "dsh": sessions.summary(),
        "codex": codex.summary(),
        "gpu": (system.snapshot().get("gpu") or [None])[0],
        "ledger": bool(billing.ledger()),
        "version": "1.0.0",
    }

# ---------------------------------------------------------------------------
# Desktop observer API
# ---------------------------------------------------------------------------
_TEST_RE = re.compile(
    r"(^|[-_./ ])(e2e|smoke|survival|mcp|protocol|selftest|self-test|deploy)([-_./ ]|$)",
    re.I,
)


def is_test_task(task: dict) -> bool:
    # Only the identifiers classify a test; a real stage may legitimately contain
    # words like "protocol" and must not be hidden.
    blob = " ".join(str(task.get(k) or "") for k in ("task_id", "project_id"))
    if _TEST_RE.search(blob):
        return True
    if str(task.get("project_id") or "").lower() in ("codex-e2e", "e2e_project", "e2e_v2"):
        return True
    return False


def display_title(task: dict) -> str:
    obj = (task.get("objective") or "").strip()
    first = obj.splitlines()[0] if obj else ""
    first = re.sub(r"^[#>*\-\s]+", "", first)
    # several bridge prompts start with "TASK_ID xxx." — that is an id, not a title
    first = re.sub(r"^TASK_ID\s+\S+\.?\s*", "", first, flags=re.I)
    first = re.sub(r"\s+", " ", first).strip()
    if not first:
        first = (task.get("stage") or "").strip()
    if len(first) > 74:
        first = first[:74].rstrip() + "…"
    return first or task.get("task_id") or "未命名任务"


def _external_groups(rows: list[dict]) -> list[dict]:
    groups: dict[str, list[dict]] = {}
    for r in rows:
        if r.get("owner") != "external":
            continue
        key = str(r.get("output_dir") or r["task_id"])
        groups.setdefault(key, []).append(r)
    out = []
    for key, members in groups.items():
        members.sort(key=lambda m: m.get("created_ms") or 0)
        alive = any(m.get("pid_alive") for m in members)
        starts = [m["runtime_start_ms"] for m in members if m.get("runtime_start_ms")]
        start = min(starts) if starts else None
        end = now_ms() if alive else max((m.get("updated_ms") or 0) for m in members)
        name = Path(key).name or key
        out.append(
            {
                "id": "external:" + hashlib.md5(key.encode("utf-8", "replace")).hexdigest()[:8],
                "kind": "external",
                "task_ids": [m["task_id"] for m in members],
                "title": f"外部科研计算 · {name}",
                "project": "外部科研计算",
                "stage": "external-existing-job",
                "status": "RUNNING" if alive else "FINISHED",
                "status_label": "运行中" if alive else "已结束",
                "revision": 1,
                "attempts": 0,
                "created_ms": min((m.get("created_ms") or 0) for m in members),
                "updated_ms": max((m.get("updated_ms") or 0) for m in members),
                "runtime_s": round((end - start) / 1000, 1) if start else None,
                "runtime_verified": all(m.get("runtime_verified") for m in members),
                "codex_linked": False,
                "session_linked": False,
                "is_test": False,
                "pids": [m.get("pid") for m in members if m.get("pid")],
                "output_dir": key,
            }
        )
    return out


def _entries() -> list[dict]:
    rows = _task_rows()
    entries = []
    for r in rows:
        if r.get("owner") == "external":
            continue
        entries.append(
            {
                "id": r["task_id"],
                "kind": "task",
                "task_ids": [r["task_id"]],
                "title": display_title(r),
                "project": r.get("project_id") or "未标注项目",
                "stage": r.get("stage"),
                "status": r["status"],
                "status_label": r["status_label"],
                "revision": r.get("revision"),
                "attempts": r.get("attempts"),
                "created_ms": r.get("created_ms"),
                "updated_ms": r.get("updated_ms"),
                "runtime_s": r.get("elapsed_s"),
                "runtime_verified": r.get("runtime_verified"),
                "codex_linked": r.get("codex_linked"),
                "session_linked": r.get("session_linked"),
                "is_test": is_test_task({"task_id": r["task_id"], "project_id": r.get("project_id"), "stage": r.get("stage")}),
                "pids": [r.get("pid")] if r.get("pid") else [],
                "objective": r.get("objective"),
                "last_error": r.get("last_error"),
            }
        )
    entries.extend(_external_groups(rows))
    order = {"RUNNING": 0, "WAITING_REVIEW": 1}
    entries.sort(
        key=lambda e: (
            order.get(e.get("status"), 2),
            -(e.get("updated_ms") or e.get("created_ms") or 0),
        )
    )
    return entries


def _standalone_entries() -> list[dict]:
    entries = []
    by_id = sessions.scan()
    for sid, rec in by_id.items():
        first = (rec.get("first_user_text") or "").strip()
        first_line = first.splitlines()[0] if first else ""
        title = (rec.get("title") or first_line or "").strip()
        title = title or Path(rec.get("cwd") or sid).name or sid
        last = rec.get("last_event_ms") or rec.get("mtime") or 0
        active = bool(last) and (now_ms() - last) < 15 * 60 * 1000
        entries.append(
            {
                "id": f"dsh:{sid}",
                "kind": "session",
                "source": "dsh",
                "task_ids": [],
                "title": title[:120],
                "project": Path(rec.get("cwd") or "未标注工作区").name or "未标注工作区",
                "stage": "DSH 会话",
                "status": "ACTIVE" if active else "SESSION",
                "status_label": "活跃" if active else "会话",
                "revision": 1,
                "attempts": 1,
                "created_ms": rec.get("created_ms"),
                "updated_ms": last,
                "runtime_s": None,
                "runtime_verified": False,
                "codex_linked": False,
                "session_linked": True,
                "is_test": first.startswith("# Worker Policy"),
                "pids": [],
                "objective": first[:400],
            }
        )
    for rec in codex.scan():
        first = ((rec.get("users") or [{}])[0].get("text") or "").strip()
        entries.append(
            {
                "id": f"codex:{rec.get('id')}",
                "kind": "session",
                "source": "codex",
                "task_ids": [],
                "title": (first.splitlines()[0] if first else str(rec.get("id")))[:120],
                "project": Path(rec.get("cwd") or "未标注工作区").name or "未标注工作区",
                "stage": "Codex 会话",
                "status": "SESSION",
                "status_label": "会话",
                "revision": 1,
                "attempts": 1,
                "created_ms": rec.get("created_ms"),
                "updated_ms": rec.get("created_ms"),
                "runtime_s": None,
                "runtime_verified": False,
                "codex_linked": True,
                "session_linked": False,
                "is_test": False,
                "pids": [],
                "objective": first[:400],
            }
        )
    entries.sort(key=lambda e: e.get("updated_ms") or e.get("created_ms") or 0, reverse=True)
    return entries


def _demo_entries() -> list[dict]:
    return [dict(e, demo=True) for e in demo.entries()]


def _mode_entries(mode: str) -> list[dict]:
    if mode == "collaboration":
        return _entries()
    if mode == "standalone":
        return _standalone_entries()
    if mode == "demo":
        return _demo_entries()
    return []


def _billing_bundle(mode: str) -> dict:
    if mode == "demo":
        return {
            "currency": "CNY",
            "today_cost": None,
            "today_requests": 0,
            "balance": None,
            "balance_at": None,
            "balance_stale_s": None,
            "demo": True,
        }
    tasks = db.list_tasks() if mode == "collaboration" else []
    try:
        bill = billing.summary(tasks, days=30)
    except Exception:
        bill = {"currency": "CNY", "days": [], "window_total": {}, "ledger": None}
    today = bill["days"][-1] if bill.get("days") else {}
    led = bill.get("ledger") or {}
    return {
        "currency": bill.get("currency") or "CNY",
        "today_cost": today.get("cost"),
        "today_requests": today.get("requests"),
        "balance": led.get("balance"),
        "balance_at": led.get("balance_at"),
        "balance_stale_s": led.get("stale_seconds"),
        "pricing_source": bill.get("pricing", {}).get("source") if isinstance(bill.get("pricing"), dict) else None,
    }


def desktop_bootstrap() -> dict:
    discovery = config.discover()
    mode = discovery["mode"]
    entries = _mode_entries(mode)
    real = [e for e in entries if not e.get("is_test")]
    running = [e for e in real if e["status"] in ("RUNNING", "ACTIVE")]
    waiting = [e for e in real if e["status"] == "WAITING_REVIEW"]
    default = None
    if mode == "demo" and real:
        default = real[0]
    if default is None:
        default = next((e for e in real if e["status"] in ("RUNNING", "ACTIVE") and e.get("codex_linked")), None)
    if default is None:
        default = next((e for e in real if e.get("codex_linked")), None)
    if default is None:
        default = next((e for e in real if e["status"] in ("RUNNING", "ACTIVE")), None)
    if default is None:
        default = real[0] if real else None
    return {
        "entries": entries,
        "counts": {"running": len(running), "waiting_review": len(waiting), "total_real": len(real)},
        "default_id": (default or {}).get("id"),
        "billing": _billing_bundle(mode),
        "mode": mode,
        "demo": mode == "demo",
        "sources": discovery["sources"],
        "config_path": discovery["config_path"],
        "app_data_dir": discovery["app_data_dir"],
        "version": config.VERSION,
        "server": {
            "owner": config.owner(),
            "url": config.public_url(),
            "generated_at": now_ms(),
        },
    }


def sources_payload() -> dict:
    return config.discover()


def config_payload() -> dict:
    discovery = config.discover()
    return {
        "config": config.load_config(),
        "discovery": discovery,
        "config_path": discovery["config_path"],
        "app_data_dir": discovery["app_data_dir"],
        "version": config.VERSION,
    }


def save_config_patch(patch: dict) -> dict:
    clean = {}
    for key in ("codex_home", "dsh_home", "bridge_root", "language", "demo"):
        if key in patch:
            clean[key] = patch[key]
    if "research_roots" in patch:
        roots = patch["research_roots"]
        if isinstance(roots, str):
            roots = [line.strip() for line in roots.splitlines() if line.strip()]
        if isinstance(roots, list):
            clean["research_roots"] = [str(x) for x in roots if str(x).strip()][:10]
    config.save_config(clean)
    try:
        from . import search as search_module

        search_module.reset()
    except Exception:
        pass
    return config_payload()


def search_payload(text: str, limit: int = 20) -> dict:
    from . import search as search_module

    return search_module.query(text, limit=limit)


def _find_task_ref(task_id: str) -> tuple[dict | None, list[str]]:
    if not config.bridge_root():
        return None, []
    tasks = db.list_tasks()
    if task_id.startswith("external:"):
        group = next((e for e in _external_groups(_task_rows()) if e["id"] == task_id), None)
        if not group:
            return None, []
        members = [t for t in tasks if t.get("task_id") in set(group["task_ids"])]
        if not members:
            return None, []
        return members[0], [t["task_id"] for t in members]
    task = next((t for t in tasks if t["task_id"] == task_id), None)
    return task, ([task_id] if task else [])


def stream_payload(task_id: str) -> dict | None:
    if task_id.startswith("demo:"):
        return demo.stream(task_id)
    if task_id.startswith("dsh:"):
        payload = stream.build_standalone_session(task_id[4:])
        if payload:
            payload["title"] = payload.get("title") or task_id
        return payload
    if task_id.startswith("codex:"):
        return stream.build_standalone_codex(task_id[6:])
    task, task_ids = _find_task_ref(task_id)
    if not task:
        return None
    payload = stream.build(task, codex.scan(), db.task_events(task["task_id"]))
    payload["group_task_ids"] = task_ids
    if task.get("owner") == "external":
        pids = [t.get("process_id") for t in db.list_tasks() if t.get("task_id") in task_ids and t.get("process_id")]
        for revision in payload["revisions"]:
            for attempt in revision["attempts"]:
                for item in attempt["items"]:
                    if item.get("kind") == "external_job":
                        item["pids"] = pids
    payload["title"] = display_title(task)
    payload["project"] = task.get("project_id")
    payload["is_test"] = is_test_task(task)
    payload["review"] = {
        "decision": task.get("review_decision"),
        "by": task.get("reviewed_by"),
        "at": task.get("reviewed_at"),
    }
    return payload


def usage_task_payload(task_id: str) -> dict | None:
    if task_id.startswith("demo:"):
        payload = demo.stream(task_id) or {}
        return {"task_id": task_id, "attempts": [], "note": "演示数据不包含真实计费", "demo": True}
    if task_id.startswith("dsh:"):
        rec = sessions.scan().get(task_id[4:])
        if not rec:
            return None
        attempts = []
        for index, turn in enumerate(sorted(t for t in {r.get("turn") for r in rec.get("requests") or []} if t is not None), start=1):
            reqs = [r for r in rec.get("requests") or [] if r.get("turn") == turn]
            attempts.append(
                {
                    "revision": index,
                    "attempt": 1,
                    "turn": turn,
                    "requests": [
                        {
                            "seq": r.get("seq"),
                            "at": r.get("time"),
                            "model": r.get("model"),
                            "cache_hit": r.get("cache_read"),
                            "cache_miss": r.get("input"),
                            "output": r.get("output"),
                            "tier": r.get("tier"),
                            "cost": r.get("cost"),
                        }
                        for r in reqs
                    ],
                    "cost": {
                        "cny": round(sum((r.get("cost") or 0) for r in reqs), 6),
                        "requests": len(reqs),
                        "models": sorted({r.get("model") for r in reqs if r.get("model")}),
                        "priced": all(r.get("cost") is not None for r in reqs),
                    },
                }
            )
        return {"task_id": task_id, "attempts": attempts}
    if task_id.startswith("codex:"):
        return {"task_id": task_id, "attempts": [], "note": "Codex 会话不产生本地 API 费用"}
    task, task_ids = _find_task_ref(task_id)
    if not task:
        return None
    if task.get("owner") == "external":
        return {
            "task_id": task_id,
            "attempts": [],
            "note": "外部科研计算没有 Codex/DSH 会话，用量不计入任务费用",
        }
    data = stream.usage_for_task(task)
    data["group_task_ids"] = task_ids
    return data
