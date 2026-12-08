"""Application configuration and data-source discovery.

Nothing here is specific to one machine: every external path comes from an
environment variable, the user's own config file (``%APPDATA%/AgentBridgeMonitor/
config.json``), or a small set of conventional candidates.  The application data
directory is always separate from the installation directory.
"""
from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from . import __version__

APP_NAME = "AgentBridge Monitor"
APP_ID = "com.agentbridge.monitor"
VERSION = __version__

HOST = "127.0.0.1"
DEFAULT_PORT = int(os.environ.get("AGENTBRIDGE_MONITOR_PORT", "8765"))

CONFIG_VERSION = 1

# Upper bound for a single rendered log/stream field. A bridge log line can carry
# a whole tool result, so the reader keeps a bounded excerpt instead.
MAX_FIELD_CHARS = 12000


def _home() -> Path:
    return Path(os.environ.get("USERPROFILE") or Path.home())


def app_data_dir() -> Path:
    override = os.environ.get("AGENTBRIDGE_MONITOR_HOME")
    if override:
        return Path(override)
    base = os.environ.get("APPDATA") or os.environ.get("XDG_CONFIG_HOME")
    if base:
        return Path(base) / "AgentBridgeMonitor"
    return _home() / ".agentbridge-monitor"


def config_path() -> Path:
    override = os.environ.get("AGENTBRIDGE_MONITOR_CONFIG")
    return Path(override) if override else app_data_dir() / "config.json"


def cache_dir() -> Path:
    path = app_data_dir() / "cache"
    path.mkdir(parents=True, exist_ok=True)
    return path


def log_dir() -> Path:
    path = app_data_dir() / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return path


DEFAULTS: dict = {
    "config_version": CONFIG_VERSION,
    "codex_home": None,
    "dsh_home": None,
    "bridge_root": None,
    "research_roots": [],
    "demo": False,
    "language": None,
    "seen_sources": {},
}

_STATE: dict = {"config": None, "mtime": None, "path": None}


def load_config(force: bool = False) -> dict:
    path = config_path()
    try:
        stat = path.stat()
    except OSError:
        _STATE.update({"config": dict(DEFAULTS), "mtime": None, "path": path})
        return _STATE["config"]
    mtime = int(stat.st_mtime * 1000)
    if not force and _STATE["path"] == path and _STATE["mtime"] == mtime and _STATE["config"] is not None:
        return _STATE["config"]
    cfg = dict(DEFAULTS)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            cfg.update(raw)
    except Exception:
        pass
    _STATE.update({"config": cfg, "mtime": mtime, "path": path})
    return cfg


def save_config(patch: dict) -> dict:
    cfg = dict(load_config(force=True))
    for key, value in (patch or {}).items():
        if key in DEFAULTS or key in ("language", "seen_sources"):
            cfg[key] = value
    cfg["config_version"] = CONFIG_VERSION
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(cfg, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            try:
                os.unlink(tmp)
            except OSError:
                pass
    load_config(force=True)
    _invalidate_caches()
    return cfg


def _invalidate_caches() -> None:
    for module, func in (
        ("sessions", "reset_cache"),
        ("codex", "reset_cache"),
    ):
        try:
            mod = __import__(f"agentbridge_monitor.{module}", fromlist=[func])
            getattr(mod, func)()
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Data-source paths
# ---------------------------------------------------------------------------
def codex_home() -> Path:
    env = os.environ.get("CODEX_HOME")
    if env:
        return Path(env)
    cfg = load_config().get("codex_home")
    return Path(cfg) if cfg else _home() / ".codex"


def dsh_home() -> Path:
    env = os.environ.get("DSH_HOME")
    if env:
        return Path(env)
    cfg = load_config().get("dsh_home")
    return Path(cfg) if cfg else _home() / ".dsh"


def bridge_candidates() -> list[Path]:
    candidates = []
    env = os.environ.get("AGENTBRIDGE_HOME")
    if env:
        candidates.append(Path(env))
    cfg = load_config().get("bridge_root")
    if cfg:
        candidates.append(Path(cfg))
    base = os.environ.get("LOCALAPPDATA")
    if base:
        candidates.append(Path(base) / "AgentBridge")
    candidates.append(_home() / "AgentBridge")
    base = os.environ.get("APPDATA")
    if base:
        candidates.append(Path(base) / "AgentBridge")
    seen, out = set(), []
    for item in candidates:
        key = str(item).lower()
        if key not in seen:
            seen.add(key)
            out.append(item)
    return out


def bridge_root() -> Path | None:
    for candidate in bridge_candidates():
        if (candidate / "runtime" / "bridge.sqlite3").exists():
            return candidate
    return None


def bridge_db_path() -> Path | None:
    root = bridge_root()
    return (root / "runtime" / "bridge.sqlite3") if root else None


def bridge_log_dir() -> Path | None:
    root = bridge_root()
    return (root / "runtime" / "logs") if root else None


def bridge_task_dir() -> Path | None:
    root = bridge_root()
    return (root / "runtime" / "tasks") if root else None


def research_roots() -> list[Path]:
    raw = load_config().get("research_roots") or []
    out = []
    for item in raw if isinstance(raw, list) else []:
        path = Path(str(item))
        if path.exists():
            out.append(path)
    return out


# ---------------------------------------------------------------------------
# Discovery / status
# ---------------------------------------------------------------------------
def _dsh_files(root: Path) -> int:
    try:
        return sum(1 for p in root.rglob("*.zstd") if p.is_file())
    except OSError:
        return 0


def _codex_files(root: Path) -> int:
    try:
        return sum(1 for p in root.rglob("rollout-*.jsonl") if p.is_file())
    except OSError:
        return 0


def _codex_history_threads(path: Path) -> int:
    """Thread count of the paginated Codex history (cheap read-only query)."""
    if not path.exists():
        return 0
    try:
        import sqlite3

        conn = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True, timeout=3)
        try:
            conn.execute("pragma query_only = ON")
            return int(conn.execute("select count(distinct thread_id) from thread_turns").fetchone()[0])
        finally:
            conn.close()
    except Exception:  # noqa: BLE001 - optional store
        return 0


def _dir_mtime(path: Path) -> int | None:
    try:
        return int(path.stat().st_mtime * 1000)
    except OSError:
        return None


def discover() -> dict:
    sources = {}

    codex_root = codex_home() / "sessions"
    jsonl_count = _codex_files(codex_root) if codex_root.exists() else 0
    history_db = codex_home() / "thread_history_1.sqlite"
    history_threads = _codex_history_threads(history_db)
    if jsonl_count or history_threads:
        detail_parts = []
        if history_threads:
            detail_parts.append(f"{history_threads} 个线程（sqlite 历史库）")
        if jsonl_count:
            detail_parts.append(f"{jsonl_count} 个 rollout 会话")
        primary = history_db if history_threads else codex_root
        sources["codex"] = {
            "id": "codex",
            "label": "Codex",
            "status": "connected",
            "path": str(primary),
            "detail": " · ".join(detail_parts),
            "sessions": jsonl_count,
            "threads": history_threads,
            "history": str(history_db) if history_db.exists() else None,
            "last_modified": _dir_mtime(primary),
        }
    else:
        sources["codex"] = {
            "id": "codex",
            "label": "Codex",
            "status": "unconfigured" if not codex_home().exists() else "missing",
            "path": str(history_db if codex_home().exists() else codex_root),
            "detail": "未找到 sessions 目录或 Codex 历史库",
            "sessions": 0,
            "threads": 0,
        }

    dsh_root = dsh_home() / "sessions"
    if not dsh_root.exists():
        sources["dsh"] = {
            "id": "dsh",
            "label": "DeepSeek Harness",
            "status": "unconfigured" if not dsh_home().exists() else "missing",
            "path": str(dsh_root),
            "detail": "未找到 sessions 目录",
            "sessions": 0,
        }
    else:
        count = _dsh_files(dsh_root)
        sources["dsh"] = {
            "id": "dsh",
            "label": "DeepSeek Harness",
            "status": "connected" if count else "empty",
            "path": str(dsh_root),
            "detail": f"{count} 个会话文件" if count else "目录存在但没有会话",
            "sessions": count,
            "last_modified": _dir_mtime(dsh_root),
        }

    root = bridge_root()
    db = bridge_db_path()
    if root and db and db.exists():
        try:
            import sqlite3

            conn = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True, timeout=3)
            try:
                has_tasks = conn.execute(
                    "select count(*) from sqlite_master where type='table' and name='tasks'"
                ).fetchone()[0]
                count = conn.execute("select count(*) from tasks").fetchone()[0] if has_tasks else 0
            finally:
                conn.close()
            sources["bridge"] = {
                "id": "bridge",
                "label": "AgentBridge",
                "status": "connected" if has_tasks else "unsupported",
                "path": str(db),
                "detail": f"{count} 个任务" if has_tasks else "缺少 tasks 表",
                "tasks": count,
                "last_modified": _dir_mtime(db),
            }
        except Exception as exc:
            sources["bridge"] = {
                "id": "bridge",
                "label": "AgentBridge",
                "status": "error",
                "path": str(db),
                "detail": f"读取失败：{exc}",
                "tasks": 0,
            }
    else:
        sources["bridge"] = {
            "id": "bridge",
            "label": "AgentBridge",
            "status": "unconfigured",
            "path": str(root) if root else "",
            "detail": "未发现 AgentBridge 运行时数据库（协作模式可选）",
            "tasks": 0,
        }

    roots = research_roots()
    sources["research"] = {
        "id": "research",
        "label": "本地计算日志",
        "status": "connected" if roots else "unconfigured",
        "path": str(roots[0]) if roots else "",
        "detail": f"{len(roots)} 个工作区" if roots else "可选：配置训练输出目录",
        "roots": [str(p) for p in roots],
    }

    configured = any(s.get("status") == "connected" for s in sources.values() if s["id"] in ("codex", "dsh", "bridge"))
    demo = bool(load_config().get("demo")) and not configured
    sources["demo"] = {
        "id": "demo",
        "label": "演示数据",
        "status": "active" if demo else "off",
        "path": "",
        "detail": "无本地数据源时展示合成示例" if demo else "未启用",
    }
    return {
        "sources": sources,
        "mode": "collaboration" if sources["bridge"].get("status") == "connected" else ("standalone" if configured else ("demo" if demo else "empty")),
        "config_path": str(config_path()),
        "app_data_dir": str(app_data_dir()),
    }


def owner() -> str:
    return os.environ.get("MONITOR_OWNER", "cli")


def public_url() -> str:
    try:
        return (cache_dir() / "server_url.txt").read_text(encoding="utf-8").strip()
    except OSError:
        return f"http://{HOST}:{DEFAULT_PORT}/"


def is_dev() -> bool:
    return os.environ.get("AGENTBRIDGE_MONITOR_DEV") == "1"


def env_report() -> dict:
    return {
        "owner": owner(),
        "dsh_home": str(dsh_home()),
        "codex_home": str(codex_home()),
        "bridge_root": str(bridge_root()) if bridge_root() else None,
        "db_path": str(bridge_db_path()) if bridge_db_path() else None,
        "research_roots": [str(p) for p in research_roots()],
        "app_data_dir": str(app_data_dir()),
        "config_path": str(config_path()),
    }
