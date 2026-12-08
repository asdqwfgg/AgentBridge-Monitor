"""Per-task collaboration stream for the desktop observer.

One task = one Codex delegation, possibly revised over several attempts.  For
each attempt the stream merges, in real event order:

* the Codex instruction that started the revision (task record + MCP call),
* what DeepSeek actually did (assistant text, tool calls with their results),
* local compute nodes when a training command is visible,
* the Codex review and any later revision instruction.

Evidence rules: DSH session events are the primary source because they carry
real timestamps; the AgentBridge NDJSON is the fallback for attempts whose
session is missing, and its entries have no timestamp of their own (except tool
calls mapped by callId).  Nothing is inferred from proximity: a missing link is
reported as missing.

Cost is never recomputed here.  Each attempt's cost is the sum of the cached,
priced request records of the same DSH turn, so a session reused by several
revisions is never counted twice.
"""
from __future__ import annotations

import io
import json
import re
import threading
import time
from pathlib import Path

import zstandard

from . import config, db, logs, research, sessions, system
from .util import clip, iso_local, parse_iso_ms, redact

_EVENT_CACHE: dict[str, tuple[int, int, dict]] = {}
_EVENT_LOCK = threading.Lock()

_FINAL_LIMIT = 6000


# --------------------------------------------------------------------------
# DSH session events
# --------------------------------------------------------------------------
def _session_events(path: str) -> dict:
    """Parse one session file into per-turn event lists (cached by mtime/size)."""
    p = Path(path)
    try:
        st = p.stat()
    except OSError:
        return {"turns": {}, "error": "session file missing"}
    key = str(p)
    stamp = (int(st.st_mtime * 1000), st.st_size)
    with _EVENT_LOCK:
        hit = _EVENT_CACHE.get(key)
    if hit and hit[0] == stamp[0] and hit[1] == stamp[1]:
        return hit[2]

    turns: dict[int, list[dict]] = {}
    error = None
    try:
        raw = p.read_bytes()
        if p.name.endswith(".zstd") or p.name.endswith(".zst"):
            with zstandard.ZstdDecompressor().stream_reader(io.BytesIO(raw)) as reader:
                text = io.TextIOWrapper(reader, encoding="utf-8", errors="replace").read()
        else:
            text = raw.decode("utf-8", errors="replace")
        for line in text.splitlines():
            if not line.startswith("{"):
                continue
            # only the events the stream renders (skip usage-only bulk payloads)
            if not (
                '"assistant/message"' in line
                or '"tool/call"' in line
                or '"tool/result"' in line
                or '"turn/start"' in line
                or '"turn/end"' in line
            ):
                continue
            try:
                obj = json.loads(line)
            except Exception:
                continue
            etype = obj.get("type")
            data = obj.get("data") or {}
            turn = data.get("turn")
            if etype == "turn/start":
                continue
            if etype == "turn/end":
                turns.setdefault(turn, []).append(
                    {"kind": "turn_end", "at": obj.get("time"), "reason": (data.get("reason") or {}).get("kind")}
                )
                continue
            if turn is None:
                continue
            if etype == "assistant/message":
                msg = data.get("message") or {}
                blocks = msg.get("content") or []
                text_parts, reasoning_parts = [], []
                for block in blocks:
                    if not isinstance(block, dict):
                        continue
                    btype = block.get("type")
                    if btype == "text" and block.get("text"):
                        text_parts.append(block["text"])
                    elif btype == "reasoning" and block.get("text"):
                        reasoning_parts.append(block["text"])
                if text_parts:
                    turns.setdefault(turn, []).append(
                        {"kind": "assistant", "at": obj.get("time"), "text": "\n\n".join(text_parts)}
                    )
                if reasoning_parts:
                    turns.setdefault(turn, []).append(
                        {"kind": "reasoning", "at": obj.get("time"), "text": "\n\n".join(reasoning_parts)}
                    )
            elif etype == "tool/call":
                turns.setdefault(turn, []).append(
                    {
                        "kind": "tool_call",
                        "at": obj.get("time"),
                        "callId": data.get("callId"),
                        "name": data.get("name"),
                        "args": data.get("arguments"),
                    }
                )
            elif etype == "tool/result":
                msg = data.get("message") or {}
                content = []
                for block in msg.get("content") or []:
                    if isinstance(block, dict) and block.get("type") == "text" and block.get("text"):
                        content.append(block["text"])
                turns.setdefault(turn, []).append(
                    {
                        "kind": "tool_result",
                        "at": obj.get("time"),
                        "callId": (msg.get("source") or {}).get("callId") or msg.get("toolCallId"),
                        "text": "\n".join(content),
                        "error": bool(data.get("isError") or msg.get("isError")),
                    }
                )
    except Exception as exc:  # partial file, corrupt frame
        error = f"{type(exc).__name__}: {exc}"

    parsed = {"turns": turns, "error": error}
    with _EVENT_LOCK:
        _EVENT_CACHE[key] = (stamp[0], stamp[1], parsed)
    return parsed


def _merge_turn(events: list[dict]) -> list[dict]:
    """Fold tool_call/tool_result pairs by callId and drop duplicate texts."""
    results = {e.get("callId"): e for e in events if e["kind"] == "tool_result" and e.get("callId")}
    out: list[dict] = []
    used_results = set()
    seen_texts = set()
    for e in events:
        if e["kind"] == "tool_result":
            continue
        if e["kind"] == "turn_end":
            continue
        if e["kind"] in ("assistant", "reasoning"):
            text = (e.get("text") or "").strip()
            if not text:
                continue
            fingerprint = (e["kind"], text[:400])
            if fingerprint in seen_texts:
                continue
            seen_texts.add(fingerprint)
            out.append(e)
            continue
        if e["kind"] == "tool_call":
            cid = e.get("callId")
            result = results.get(cid)
            if result:
                used_results.add(cid)
            out.append(
                {
                    "kind": "tool",
                    "at": e.get("at"),
                    "callId": cid,
                    "name": e.get("name"),
                    "args": e.get("args"),
                    "result": (result or {}).get("text"),
                    "error": (result or {}).get("error"),
                    "result_at": (result or {}).get("at"),
                }
            )
    return out


# --------------------------------------------------------------------------
# NDJSON fallback
# --------------------------------------------------------------------------
_TURN_START_RE = re.compile(r'"phase"\s*:\s*"turn_start"')
_TURN_RE = re.compile(r'"turn"\s*:\s*(\d+)')


def _ndjson_meta(path: Path) -> dict:
    turn = None
    final = None
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if turn is None and _TURN_START_RE.search(line):
                    m = _TURN_RE.search(line)
                    if m:
                        turn = int(m.group(1))
                if final is None and line.startswith('{"type":"final"'):
                    try:
                        final = json.loads(line)
                    except Exception:
                        pass
    except OSError:
        pass
    return {"turn": turn, "final": final}


def _attempt_files(task: dict) -> list[dict]:
    files = []
    for path in logs.task_log_files(task):
        name = path.name
        m = re.search(r"\.a(\d+)\.(\d+)\.jsonl$", name)
        revision = int(m.group(1)) if m else 1
        attempt = int(m.group(2)) if m else 1
        files.append({"revision": revision, "attempt": attempt, "path": path})
    files.sort(key=lambda f: (f["revision"], f["attempt"]))
    return files


# --------------------------------------------------------------------------
# Cost
# --------------------------------------------------------------------------
def _cost_for_turn(session: dict | None, turn: int | None) -> dict:
    if not session:
        return {"cny": None, "requests": 0, "models": [], "priced": False, "note": "无 DSH 会话"}
    reqs = [r for r in session.get("requests") or [] if turn is not None and r.get("turn") == turn]
    if not reqs:
        return {
            "cny": None,
            "requests": 0,
            "models": [],
            "priced": False,
            "note": "会话中未找到本轮 turn 的用量记录" if turn is not None else "无法确定本轮 turn",
        }
    cny = sum((r.get("cost") or 0) for r in reqs)
    unpriced = sum(1 for r in reqs if r.get("cost") is None)
    return {
        "cny": round(cny, 6) if not unpriced else round(cny, 6),
        "requests": len(reqs),
        "models": sorted({r.get("model") for r in reqs if r.get("model")}),
        "priced": unpriced == 0,
        "unpriced": unpriced,
    }


def usage_for_task(task: dict) -> dict:
    """Per-request usage rows for the detail panel, grouped by attempt turn."""
    by_id = sessions.scan()
    session = by_id.get(task.get("session_id") or "")
    attempts = []
    for f in _attempt_files(task):
        meta = _ndjson_meta(f["path"])
        turn = meta["turn"]
        reqs = [r for r in (session or {}).get("requests") or [] if turn is not None and r.get("turn") == turn]
        attempts.append(
            {
                "revision": f["revision"],
                "attempt": f["attempt"],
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
                "cost": _cost_for_turn(session, turn),
            }
        )
    return {"task_id": task["task_id"], "attempts": attempts}


# --------------------------------------------------------------------------
# Codex side
# --------------------------------------------------------------------------
def _codex_calls_for(codex_records: list[dict], task_id: str) -> list[dict]:
    calls = []
    for rec in codex_records:
        users = rec.get("users") or []
        assistants = rec.get("assistants") or []
        for call in rec.get("calls") or []:
            if call.get("task_id") != task_id:
                continue
            item = dict(call)
            item["session_id"] = rec.get("id")
            item["session_path"] = rec.get("path")
            # nearest user message before the call gives the delegation context
            before = [u for u in users if (u.get("at") or 0) <= (call.get("at") or 0)]
            if before:
                item["context"] = clip(redact(before[-1].get("text") or ""), 4000)
            prior_analysis = [a for a in assistants if (a.get("at") or 0) <= (call.get("at") or 0)]
            if prior_analysis:
                item["analysis"] = clip(redact(prior_analysis[-1].get("text") or ""), 4000)
            calls.append(item)
    calls.sort(key=lambda c: c.get("at") or 0)
    return calls


def _instruction_for(task: dict, revision: int, calls: list[dict], submitted_at: int | None) -> dict:
    history = task.get("instruction_history")
    if not isinstance(history, list):
        history = []
    instruction_text = task.get("objective") or ""
    source = "tasks.objective（submit_task 的 objective 参数）"
    history_at = None
    if revision > 1 and len(history) >= revision - 1:
        entry = history[revision - 2]
        text = entry.get("instruction") if isinstance(entry, dict) else None
        if text:
            instruction_text = text
            source = "instruction_history（Codex 修订指令）"
            history_at = parse_iso_ms(entry.get("at"))
    submit = next((c for c in calls if c.get("tool") == "submit_task" and (c.get("at") or 0) <= (submitted_at or 0) + 60000), None)
    if submit is None:
        submit = next((c for c in calls if c.get("tool") == "submit_task"), None)
    return {
        "kind": "codex_instruction",
        "revision": revision,
        "at": history_at or (submit or {}).get("at") or submitted_at,
        "text": instruction_text,
        "source": source,
        "stage": task.get("stage"),
        "project_id": task.get("project_id"),
        "acceptance_checks": task.get("acceptance_checks") or [],
        "allowed_write_paths": task.get("allowed_write_paths") or [],
        "readonly_paths": task.get("readonly_paths") or [],
        "working_directory": task.get("working_directory"),
        "codex_session": (submit or {}).get("session_id"),
        "context": (submit or {}).get("context"),
        "analysis": (submit or {}).get("analysis"),
        "resume": revision > 1,
    }


def _review_node(task: dict, calls: list[dict]) -> dict | None:
    reviewed_at = parse_iso_ms(task.get("reviewed_at"))
    review_call = next((c for c in calls if c.get("tool") == "review_task"), None)
    if not reviewed_at and not review_call:
        return None
    return {
        "kind": "review",
        "at": (review_call or {}).get("at") or reviewed_at,
        "decision": task.get("review_decision") or (review_call or {}).get("decision"),
        "reviewer": task.get("reviewed_by") or "codex",
        "findings": clip(redact(str(task.get("review_findings") or "")), 6000),
        "source_session": (review_call or {}).get("session_id"),
        "recorded_at": reviewed_at,
    }


# --------------------------------------------------------------------------
# Compute nodes / external job
# --------------------------------------------------------------------------
_COMPUTE_RE = re.compile(r"\bpython(?:\.exe)?\s+[^\n|;&]*\.py\b|\btrain(?:ing)?\b.*\.py\b", re.I)
_EXIT_RE = re.compile(r"Exit code:\s*(-?\d+)")


def _compute_node(tool: dict) -> dict | None:
    args = tool.get("args") or ""
    if tool.get("name") not in ("pwsh", "shell_command", "exec", "bash"):
        return None
    command = args
    try:
        parsed = json.loads(args)
        if isinstance(parsed, dict):
            command = parsed.get("command") or parsed.get("input") or args
    except Exception:
        pass
    # judge the *command*, never the whole argument blob (descriptions mention python)
    if not _COMPUTE_RE.search(str(command)):
        return None
    exit_match = _EXIT_RE.search(str(tool.get("result") or ""))
    procs = system.procs_matching("sle_trajectory") if "sle_trajectory" in command else []
    return {
        "kind": "compute",
        "at": tool.get("at"),
        "command": clip(redact(str(command)), 3000),
        "tool_call": tool.get("callId"),
        "tool_status": tool.get("error") and "failed" or "completed",
        "exit_code": int(exit_match.group(1)) if exit_match else None,
        "processes": [
            {
                "pid": p["pid"],
                "alive": True,
                "started_epoch": p.get("created_epoch"),
            }
            for p in procs
        ],
        "metrics": None,
        "metrics_note": "未建立该命令与训练快照的身份关联" if not procs else "进程由当前命令运行",
    }


def _external_node(task: dict) -> dict:
    ident = system.identity(task.get("process_id"), task.get("process_start_time"))
    created = ident.get("created_epoch")
    snap = research.snapshot()
    active = snap.get("active") or {}
    training = active.get("training") or {}
    last = training.get("last") or {}
    return {
        "kind": "external_job",
        "at": int(created * 1000) if created else parse_iso_ms(task.get("created_at")),
        "pids": [p for p in (task.get("process_id"),) if p],
        "process": ident,
        "command": ident.get("cmdline"),
        "status": "运行中" if ident.get("alive") else "已退出",
        "runtime_verified": bool(ident.get("verified")),
        "metrics": {
            "seed": active.get("seed"),
            "epoch": last.get("epoch"),
            "loss": last.get("train_loss_mean"),
            "j_rel": last.get("j_rel_mean"),
            "jvp": last.get("jvp_rel_mean"),
            "update_rel": last.get("update_rel_mean"),
            "snapshot_at": training.get("mtime"),
        },
        "metrics_note": "进程命令行不含 seed；指标为最近观测到的训练快照，非该进程的确定归属",
    }


# --------------------------------------------------------------------------
# Stream builder
# --------------------------------------------------------------------------
def build(task: dict, codex_records: list[dict], task_events: list[dict]) -> dict:
    task_id = task["task_id"]
    by_id = sessions.scan()
    session = by_id.get(task.get("session_id") or "")
    calls = _codex_calls_for(codex_records, task_id)
    attempts = _attempt_files(task)

    submitted_at = None
    for e in task_events:
        if e.get("kind") == "submitted":
            submitted_at = parse_iso_ms(e.get("at"))
            break

    revisions: dict[int, dict] = {}

    def rev(revision: int) -> dict:
        node = revisions.get(revision)
        if node is None:
            node = {
                "revision": revision,
                "instruction": _instruction_for(task, revision, calls, submitted_at if revision == 1 else None),
                "attempts": [],
            }
            revisions[revision] = node
        return node

    for f in attempts:
        meta = _ndjson_meta(f["path"])
        turn = meta["turn"]
        events = _session_events(session.get("path")) if session else {"turns": {}}
        turn_events = (events.get("turns") or {}).get(turn) if turn is not None else []
        items: list[dict] = []
        source = None
        if turn_events:
            items = _merge_turn(turn_events)
            source = "dsh-session"
        else:
            # fallback: NDJSON entries (no timestamps except callId-mapped tools)
            call_times = {
                c.get("callId"): c.get("time")
                for c in (session or {}).get("tool_calls") or []
                if c.get("callId")
            }
            entry_list = logs.read_task_log(task, call_times)
            # logs.read_task_log merges all attempt files, so the fallback is only
            # used when this task has exactly one recorded attempt.
            if len(attempts) == 1:
                for e in entry_list:
                    if e["type"] == "tool_call":
                        items.append(
                            {
                                "kind": "tool",
                                "at": e.get("t"),
                                "callId": e.get("callId"),
                                "name": e.get("tool") or e.get("title"),
                                "args": e.get("text"),
                                "result": None,
                                "error": None,
                            }
                        )
                    elif e["type"] == "tool_result":
                        for prev in reversed(items):
                            if prev["kind"] == "tool" and prev.get("callId") == e.get("callId"):
                                prev["result"] = e.get("text")
                                prev["error"] = e.get("error")
                                prev["result_at"] = e.get("t")
                                break
                    elif e["type"] in ("thinking", "text", "final"):
                        items.append(
                            {
                                "kind": "reasoning" if e["type"] == "thinking" else "assistant",
                                "at": e.get("t"),
                                "text": e.get("text"),
                            }
                        )
                source = "ndjson"

        # dedupe consecutive identical assistant texts
        cleaned: list[dict] = []
        for item in items:
            if (
                cleaned
                and item["kind"] == "assistant"
                and cleaned[-1]["kind"] == "assistant"
                and (item.get("text") or "") == (cleaned[-1].get("text") or "")
            ):
                continue
            cleaned.append(item)

        # compute nodes right after a training-ish tool call
        for item in list(cleaned):
            if item["kind"] == "tool":
                node = _compute_node(item)
                if node:
                    cleaned.insert(cleaned.index(item) + 1, node)

        # bridge final output (authoritative completion text)
        final = meta.get("final") or {}
        final_text = final.get("text")
        if final_text:
            truncated = len(final_text) >= _FINAL_LIMIT - 50
            last_text = next((x.get("text") for x in reversed(cleaned) if x["kind"] == "assistant"), None)
            if (last_text or "").strip() != final_text.strip():
                cleaned.append(
                    {
                        "kind": "final",
                        "at": None,
                        "text": final_text,
                        "reason": (final.get("reason") or {}).get("kind"),
                        "truncated": truncated,
                    }
                )
            elif truncated and cleaned:
                cleaned[-1]["truncated"] = True

        cost = _cost_for_turn(session, turn)
        total_tokens = None
        if session and turn is not None:
            reqs = [r for r in session["requests"] if r.get("turn") == turn]
            if reqs:
                total_tokens = {
                    "cache_hit": sum(r["cache_read"] for r in reqs),
                    "cache_miss": sum(r["input"] for r in reqs),
                    "output": sum(r["output"] for r in reqs),
                }
        rev(f["revision"])["attempts"].append(
            {
                "attempt": f["attempt"],
                "revision": f["revision"],
                "turn": turn,
                "source": source,
                "log_path": str(f["path"]),
                "status": "已记录",
                "cost": cost,
                "tokens": total_tokens,
                "items": cleaned,
            }
        )

    # tasks with no NDJSON at all (external jobs)
    if not attempts:
        if task.get("owner") == "external":
            revisions[1] = {
                "revision": 1,
                "instruction": None,
                "attempts": [
                    {
                        "attempt": 1,
                        "revision": 1,
                        "turn": None,
                        "source": "process",
                        "status": "外部作业",
                        "cost": {"cny": None, "requests": 0, "models": [], "priced": False, "note": "无 Codex/DSH 会话"},
                        "items": [_external_node(task)],
                    }
                ],
            }
        else:
            revisions[1] = {
                "revision": 1,
                "instruction": _instruction_for(task, 1, calls, submitted_at),
                "attempts": [
                    {
                        "attempt": 1,
                        "revision": 1,
                        "turn": None,
                        "source": "none",
                        "status": "无执行日志",
                        "cost": {"cny": None, "requests": 0, "models": [], "priced": False, "note": "未找到 NDJSON/会话"},
                        "items": [],
                    }
                ],
            }

    # review belongs to the last revision
    last_rev = max(revisions)
    review = _review_node(task, calls)
    if review:
        revisions[last_rev]["review"] = review

    ordered = [revisions[r] for r in sorted(revisions)]
    all_costs = [a["cost"].get("cny") for r in ordered for a in r["attempts"]]
    priced = any(c is not None for c in all_costs)
    total = sum(c for c in all_costs if c is not None)
    requests = sum(a["cost"].get("requests") or 0 for r in ordered for a in r["attempts"])

    return {
        "task_id": task_id,
        "session_id": task.get("session_id"),
        "status": task.get("status"),
        "owner": task.get("owner"),
        "revision": task.get("revision"),
        "codex_linked": bool(calls),
        "revisions": ordered,
        "cost": {
            "cny": round(total, 6) if priced else None,
            "requests": requests,
            "complete": priced and all(a["cost"].get("priced") or a["cost"].get("requests") == 0 for r in ordered for a in r["attempts"]),
        },
        "generated_at": int(time.time() * 1000),
    }


# ---------------------------------------------------------------------------
# Standalone sessions (no AgentBridge)
# ---------------------------------------------------------------------------
def _basename(path: str | None) -> str:
    if not path:
        return "未标注工作区"
    return Path(path).name or path


def build_standalone_session(session_id: str) -> dict | None:
    rec = sessions.scan().get(session_id)
    if not rec:
        return None
    events = _session_events(rec.get("path") or "")
    turns = sorted(t for t in (events.get("turns") or {}) if t is not None)
    revisions = []
    for index, turn in enumerate(turns, start=1):
        items = _merge_turn((events.get("turns") or {}).get(turn) or [])
        revisions.append(
            {
                "revision": index,
                "instruction": None,
                "attempts": [
                    {
                        "attempt": 1,
                        "revision": index,
                        "turn": turn,
                        "source": "dsh-session",
                        "status": "已记录",
                        "cost": _cost_for_turn(rec, turn),
                        "items": items,
                    }
                ],
            }
        )
    if not revisions:
        revisions = [
            {
                "revision": 1,
                "instruction": None,
                "attempts": [
                    {
                        "attempt": 1,
                        "revision": 1,
                        "turn": None,
                        "source": "dsh-session",
                        "status": "无事件",
                        "cost": {"cny": None, "requests": 0, "models": [], "priced": False, "note": "会话没有可读事件"},
                        "items": [],
                    }
                ],
            }
        ]
    total = sum((a["cost"].get("cny") or 0) for r in revisions for a in r["attempts"])
    priced = any(a["cost"].get("cny") is not None for r in revisions for a in r["attempts"])
    intro = {
        "kind": "user_input",
        "at": rec.get("created_ms"),
        "text": rec.get("first_user_text") or "（该会话未记录首条用户消息）",
        "source": "DSH 会话记录",
    }
    return {
        "task_id": f"dsh:{session_id}",
        "session_id": session_id,
        "status": "SESSION",
        "owner": "dsh",
        "revision": len(revisions),
        "codex_linked": False,
        "standalone": True,
        "revisions": revisions,
        "intro": intro,
        "title": rec.get("title") or _basename(rec.get("cwd")),
        "project": _basename(rec.get("cwd")),
        "cost": {"cny": round(total, 6) if priced else None, "requests": sum(len(r.get("requests") or []) for r in [rec]), "complete": priced},
        "generated_at": int(time.time() * 1000),
    }


def build_standalone_codex(thread_id: str) -> dict | None:
    rec = next((r for r in codex.scan() if r.get("id") == thread_id), None)
    if not rec:
        return None
    items = []
    for user in rec.get("users") or []:
        items.append({"kind": "user_input", "at": user.get("at"), "text": user.get("text"), "source": "Codex 会话记录"})
    events = []
    for assistant in rec.get("assistants") or []:
        events.append({"at": assistant.get("at"), "kind": "assistant", "text": assistant.get("text")})
    for call in rec.get("calls") or []:
        events.append(
            {
                "at": call.get("at"),
                "kind": "tool",
                "callId": f"codex-{call.get('at')}",
                "name": call.get("tool"),
                "args": call.get("objective") or call.get("stage") or "",
                "result": None,
                "error": None,
            }
        )
    events.sort(key=lambda e: e.get("at") or 0)
    items.extend(events)
    return {
        "task_id": f"codex:{thread_id}",
        "session_id": thread_id,
        "status": "SESSION",
        "owner": "codex",
        "revision": 1,
        "codex_linked": True,
        "standalone": True,
        "revisions": [
            {
                "revision": 1,
                "instruction": None,
                "attempts": [
                    {
                        "attempt": 1,
                        "revision": 1,
                        "turn": None,
                        "source": "codex-rollout",
                        "status": "已记录",
                        "cost": {"cny": None, "requests": 0, "models": [], "priced": False, "note": "Codex 会话不按本地 API 费用计"},
                        "items": items,
                    }
                ],
            }
        ],
        "title": (rec.get("users") or [{}])[0].get("text", "")[:80] or thread_id,
        "project": _basename(rec.get("cwd")),
        "cost": {"cny": None, "requests": 0, "complete": False},
        "generated_at": int(time.time() * 1000),
    }
