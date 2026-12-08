"""Build the end-to-end execution chain for one task.

Linkage rules (no inference by timestamps or shared working directory):

* Codex  -> task_id : literal ``task_id`` argument inside a
  ``mcp__deepseek_worker__submit_task`` / ``review_task`` call.
* task  -> session  : the ``session_id`` column in the AgentBridge database,
  matched to the DSH session file's own ``session`` metadata line.
* task  -> process  : PID plus process creation time recorded by the bridge,
  re-checked against the live Windows process table.
* task  -> artifacts: only the paths the task itself declares
  (output_dir / expected_artifacts / acceptance_checks / log_paths).

Anything that cannot be proven this way is returned as unlinked instead of being
guessed.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from . import db, system
from .util import clip, iso_local, parse_iso_ms, redact

_PATH_HINT = re.compile(r"[A-Za-z]:\\\\?[^\s\"',;]+|[A-Za-z]:/[^\s\"',;]+")


def _events_index(events: list[dict]) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for e in events:
        out.setdefault(e.get("task_id"), []).append(e)
    return out


def _artifact_state(paths: list[str], limit: int = 8) -> list[dict]:
    out = []
    for p in paths[:limit]:
        if not p or not isinstance(p, str):
            continue
        try:
            ap = Path(p)
            exists = ap.exists()
            item = {"path": p, "exists": exists}
            if exists:
                st = ap.stat()
                item["size"] = st.st_size
                item["mtime"] = int(st.st_mtime * 1000)
                item["is_dir"] = ap.is_dir()
            out.append(item)
        except OSError:
            out.append({"path": p, "exists": False})
    return out


def build(task: dict, codex_records: list[dict], dsh_session: dict | None, events: list[dict]) -> dict:
    tid = task["task_id"]
    stages: list[dict] = []

    # --- 1. Codex supervisor dispatch -------------------------------------
    codex_items = []
    for rec in codex_records:
        for call in rec.get("calls") or []:
            if call.get("task_id") != tid:
                continue
            tool = call.get("tool")
            if tool not in ("submit_task", "review_task", "resume_task", "cancel_task"):
                continue
            when = call.get("at")
            if tool == "submit_task":
                title = "Codex → MCP submit_task"
                detail = f"stage={call.get('stage') or '—'}"
                if call.get("objective"):
                    detail += f"；objective={clip(call['objective'], 260)}"
            elif tool == "review_task":
                title = f"Codex → MCP review_task（{call.get('decision') or '?'}）"
                detail = "审核决定经 MCP 回写 AgentBridge"
                if call.get("findings"):
                    detail += f"；findings={clip(call['findings'], 260)}"
            else:
                title = f"Codex → MCP {tool}"
                detail = ""
            codex_items.append(
                {
                    "at": when,
                    "title": title,
                    "detail": detail,
                    "confidence": "exact",
                    "basis": f"调用参数含 task_id={tid}",
                    "source": (
                        "Codex 线程（sqlite 历史）"
                        if rec.get("source") == "codex-history"
                        else f"Codex 会话 {rec.get('id')}"
                    ),
                    "path": rec.get("path"),
                }
            )
    stages.append(
        {
            "stage": "codex",
            "label": "Codex 指令与 MCP 调用",
            "state": "ok" if codex_items else "missing",
            "note": None
            if codex_items
            else "Codex 本地记录中未找到该 task_id 的 MCP 调用；若该 Codex 回合仍在进行，需等回合结束后才会写入历史库",
            "items": sorted(codex_items, key=lambda i: i.get("at") or 0),
        }
    )

    # --- 2. AgentBridge task record ---------------------------------------
    bridge_items = []
    if task.get("created_at"):
        bridge_items.append(
            {
                "at": parse_iso_ms(task["created_at"]),
                "title": f"AgentBridge 受理任务（{task.get('project_id')}）",
                "detail": f"stage={task.get('stage')} · revision={task.get('revision')} · 尝试={task.get('attempts')}",
                "confidence": "exact",
                "basis": "tasks 表 created_at / revision / attempts",
                "source": "bridge.sqlite3",
            }
        )
    for e in events:
        kind = e.get("kind")
        detail = e.get("detail")
        at = parse_iso_ms(e.get("at"))
        if kind == "runner_spawned":
            bridge_items.append(
                {
                    "at": at,
                    "title": "runner 进程已派生",
                    "detail": f"pid={(detail or {}).get('pid')} · method={(detail or {}).get('method')} · verified={(detail or {}).get('verified')}",
                    "confidence": "exact",
                    "basis": "task_events.runner_spawned",
                    "source": "bridge.sqlite3",
                }
            )
        elif kind == "dsh_started":
            d = detail or {}
            bridge_items.append(
                {
                    "at": at,
                    "title": "DeepSeek Headless 进程启动（DSH）",
                    "detail": f"pid={d.get('pid')} · argv={' '.join((d.get('argv') or [])[:6])}",
                    "confidence": "exact",
                    "basis": "task_events.dsh_started",
                    "source": "bridge.sqlite3",
                }
            )
        elif kind in ("submitted", "reviewed", "waiting_review", "cancelled", "blocked_preflight", "reconciled_interrupted", "registered_existing"):
            if isinstance(detail, str):
                detail_text = detail
            else:
                detail_text = json.dumps(detail, ensure_ascii=False)
            bridge_items.append(
                {
                    "at": at,
                    "title": f"状态事件：{kind}",
                    "detail": clip(redact(detail_text), 400) if detail is not None else None,
                    "confidence": "exact",
                    "basis": "task_events",
                    "source": "bridge.sqlite3",
                }
            )
    stages.append(
        {
            "stage": "bridge",
            "label": "AgentBridge 任务与进程",
            "state": "ok",
            "note": None,
            "items": sorted(bridge_items, key=lambda i: i.get("at") or 0),
        }
    )

    # --- 3. DSH execution --------------------------------------------------
    dsh_items = []
    if dsh_session:
        calls = dsh_session.get("tool_calls") or []
        first = min((c.get("time") or 0 for c in calls), default=None) or dsh_session.get("created_ms")
        last = max((c.get("time") or 0 for c in calls), default=None) or dsh_session.get("last_event_ms")
        dsh_items.append(
            {
                "at": dsh_session.get("created_ms"),
                "title": "DSH 会话建立",
                "detail": f"session_id={dsh_session.get('id')} · cwd={dsh_session.get('cwd')}",
                "confidence": "exact",
                "basis": "session.v4 首行 session 元数据，id 与任务 session_id 完全一致",
                "source": dsh_session.get("path"),
            }
        )
        dsh_items.append(
            {
                "at": last,
                "title": f"会话结束/最近事件（共 {len(calls)} 次工具调用）",
                "detail": (
                    f"首个工具调用 {iso_local(first)} → 最近 {iso_local(last)}"
                    if first
                    else f"共 {len(calls)} 次工具调用"
                ),
                "confidence": "exact",
                "basis": "DSH tool/call 事件时间",
                "source": dsh_session.get("path"),
            }
        )
        stage_state = "ok"
        note = None
    else:
        stage_state = "missing"
        note = "数据库 session_id 为空，或未在 DSH 会话目录找到对应文件"
        if not task.get("session_id"):
            note = "该任务没有 DSH 会话（外部作业或未启动执行）"
    stages.append(
        {
            "stage": "dsh",
            "label": "DeepSeek Headless 执行",
            "state": stage_state,
            "note": note,
            "items": sorted(dsh_items, key=lambda i: i.get("at") or 0),
        }
    )

    # --- 4. Research computation / artefacts -------------------------------
    research_items = []
    ident = system.identity(task.get("process_id"), task.get("process_start_time"))
    if task.get("process_id"):
        research_items.append(
            {
                "at": int((task.get("process_start_time") or 0) * 1000) or None,
                "title": f"执行进程 PID {task.get('process_id')}",
                "detail": f"{ident.get('name') or '?'} · {ident.get('detail')} · 命令行={clip(ident.get('cmdline') or '', 220)}",
                "confidence": "exact" if ident.get("verified") else "partial",
                "basis": "PID + 进程创建时间与数据库记录比对",
                "source": "Windows 进程表",
            }
        )
    declared = []
    if task.get("output_dir"):
        declared.append(task["output_dir"])
    declared.extend(task.get("checkpoint_paths") or [])
    declared.extend([p for p in (task.get("expected_artifacts") or []) if isinstance(p, str)])
    arts = _artifact_state(declared, limit=10)
    for art in arts:
        research_items.append(
            {
                "at": art.get("mtime"),
                "title": ("产物存在" if art["exists"] else "产物缺失") + f"：{Path(art['path']).name}",
                "detail": art["path"] + (f" · 目录" if art.get("is_dir") else (f" · {art.get('size')} bytes" if art.get("size") else "")),
                "confidence": "exact",
                "basis": "任务声明的 output_dir / expected_artifacts / checkpoint_paths",
                "source": art["path"],
                "missing": not art["exists"],
            }
        )
    stages.append(
        {
            "stage": "research",
            "label": "科研计算与产物",
            "state": "ok" if any(a["exists"] for a in arts) else ("missing" if declared else "none"),
            "note": None if declared else "任务未声明任何科研产物路径",
            "items": sorted(research_items, key=lambda i: i.get("at") or 0),
        }
    )

    # --- 5. Review ---------------------------------------------------------
    review_items = []
    if task.get("reviewed_at"):
        review_items.append(
            {
                "at": parse_iso_ms(task["reviewed_at"]),
                "title": f"审核结论：{task.get('review_decision') or '—'}",
                "detail": f"reviewer={task.get('reviewed_by')} · findings={clip(redact(str(task.get('review_findings') or '')), 400)}",
                "confidence": "exact",
                "basis": "tasks.review_decision / reviewed_by / reviewed_at",
                "source": "bridge.sqlite3",
            }
        )
    for rec in codex_records:
        for call in rec.get("calls") or []:
            if call.get("task_id") == tid and call.get("tool") == "review_task":
                review_items.append(
                    {
                        "at": call.get("at"),
                        "title": f"Codex MCP 审核回写：{call.get('decision')}",
                        "detail": f"来源会话 {rec.get('id')}",
                        "confidence": "exact",
                        "basis": "review_task 调用参数含 task_id 与 decision",
                        "source": rec.get("path"),
                    }
                )
    stages.append(
        {
            "stage": "review",
            "label": "审核与验收",
            "state": "ok" if review_items else ("pending" if task.get("status") == "WAITING_REVIEW" else "none"),
            "note": None if review_items else ("等待审核" if task.get("status") == "WAITING_REVIEW" else "尚无审核记录"),
            "items": sorted(review_items, key=lambda i: i.get("at") or 0),
        }
    )

    return {
        "task_id": tid,
        "status": task.get("status"),
        "generated_at": system.snapshot().get("procs_at"),
        "stages": stages,
        "links": {
            "codex_task": bool(codex_items),
            "session": bool(dsh_session),
            "process_verified": bool(ident.get("verified")),
        },
    }


def unlinked_codex(codex_records: list[dict], known_tasks: set[str]) -> list[dict]:
    """Codex MCP calls that point at task ids the bridge does not know."""
    out = []
    for rec in codex_records:
        for call in rec.get("calls") or []:
            tid = call.get("task_id")
            if tid and tid not in known_tasks:
                out.append(
                    {
                        "task_id": tid,
                        "tool": call.get("tool"),
                        "at": call.get("at"),
                        "codex_session": rec.get("id"),
                    }
                )
    return out
