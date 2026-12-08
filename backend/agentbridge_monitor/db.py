"""Read-only access to the AgentBridge production SQLite database.

The database is opened with ``mode=ro`` for every query; nothing in the monitor
writes to it, and no PRAGMA that mutates state is issued. WAL files are read by
SQLite itself, which is the only safe way to see in-flight commits.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path

from . import config

_TASKS_CACHE: dict = {"rows": None, "at": 0.0, "path": None, "lock": threading.Lock()}
_TASKS_TTL = 2.0


def _db_path() -> Path | None:
    return config.bridge_db_path()


@contextmanager
def connect():
    path = _db_path()
    if path is None or not path.exists():
        raise FileNotFoundError("未配置可用的 AgentBridge 数据库")
    conn = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True, timeout=5.0)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def _loads(value, default):
    if value is None:
        return default
    try:
        return json.loads(value)
    except Exception:
        return default


def list_tasks(force: bool = False) -> list[dict]:
    """Tasks with JSON columns decoded; cached for two seconds so one browser
    poll does not run the same query for /api/tasks, /api/overview and billing."""
    path = _db_path()
    with _TASKS_CACHE["lock"]:
        cached = _TASKS_CACHE["rows"]
        same = _TASKS_CACHE["path"] == (str(path) if path else None)
        if not force and same and cached is not None and time.time() - _TASKS_CACHE["at"] < _TASKS_TTL:
            return cached
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT task_id, project_id, stage, objective, working_directory,
                   allowed_write_paths, readonly_paths, acceptance_checks,
                   expected_artifacts, session_id, parent_task_id, process_id,
                   process_start_time, status, exit_code, log_paths, created_at,
                   updated_at, last_progress_at, result_summary, progress,
                   runner_pid, runner_start_time, attempts, last_error,
                   review_decision, review_findings, reviewed_at, reviewed_by,
                   instruction_history, owner, protected, notes, cycle_attempts,
                   revision, execution_class, deadline_epoch, output_dir,
                   checkpoint_paths, runner_log, spawn_method, identity_state,
                   observed_state
            FROM tasks ORDER BY created_at DESC
            """
        ).fetchall()
    out = []
    for row in rows:
        task = dict(row)
        task["log_paths"] = _loads(task.get("log_paths"), {})
        task["acceptance_checks"] = _loads(task.get("acceptance_checks"), [])
        task["expected_artifacts"] = _loads(task.get("expected_artifacts"), [])
        task["allowed_write_paths"] = _loads(task.get("allowed_write_paths"), [])
        task["readonly_paths"] = _loads(task.get("readonly_paths"), [])
        task["instruction_history"] = _loads(task.get("instruction_history"), [])
        task["checkpoint_paths"] = _loads(task.get("checkpoint_paths"), [])
        task["progress"] = _loads(task.get("progress"), None)
        out.append(task)
    with _TASKS_CACHE["lock"]:
        _TASKS_CACHE["rows"] = out
        _TASKS_CACHE["at"] = time.time()
        _TASKS_CACHE["path"] = str(path) if path else None
    return out


def task_events(task_id: str | None = None, limit: int = 500) -> list[dict]:
    sql = "SELECT id, task_id, at, kind, detail FROM task_events"
    args: list = []
    if task_id:
        sql += " WHERE task_id=?"
        args.append(task_id)
    sql += " ORDER BY id DESC LIMIT ?"
    args.append(limit)
    with connect() as conn:
        rows = conn.execute(sql, args).fetchall()
    events = []
    for row in rows:
        item = dict(row)
        item["detail"] = _loads(item.get("detail"), item.get("detail"))
        events.append(item)
    events.reverse()
    return events


def db_status() -> dict:
    try:
        with connect() as conn:
            version = conn.execute("PRAGMA schema_version").fetchone()[0]
            total = conn.execute("SELECT count(*) FROM tasks").fetchone()[0]
            statuses = dict(
                conn.execute("SELECT status, count(*) FROM tasks GROUP BY status").fetchall()
            )
        st = _db_path().stat()
        return {
            "ok": True,
            "schema_version": version,
            "tasks": total,
            "statuses": statuses,
            "size": st.st_size,
            "mtime": int(st.st_mtime * 1000),
            "path": str(_db_path()),
        }
    except Exception as exc:
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}", "path": str(_db_path() or "")}


def task_prompt(task_id: str) -> str | None:
    base = config.bridge_task_dir()
    if base is None:
        return None
    path = base / f"{task_id}.prompt.txt"
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
        return text
    except OSError:
        return None


def task_definition(task_id: str) -> dict | None:
    base = config.bridge_task_dir()
    if base is None:
        return None
    path = base / f"{task_id}.json"
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None
