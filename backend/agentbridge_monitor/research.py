"""Optional local-compute monitoring.

No model names, projects, seeds or paths are hard-coded.  The user points the
app at one or more output roots; every seed directory below them is read
leniently: whatever metrics exist are shown, missing fields stay unknown.
Only small metadata files are parsed; tensors are never loaded.
"""
from __future__ import annotations

import json
import threading
from pathlib import Path

from . import config, system

_LOCK = threading.Lock()
_STATE: dict = {"files": {}}


def _roots() -> list[Path]:
    return config.research_roots()


def _mean(values) -> float | None:
    vals = [float(v) for v in values if isinstance(v, (int, float))]
    return sum(vals) / len(vals) if vals else None


def _epoch_metrics(entry: dict) -> dict:
    physical = entry.get("physical") or {}
    j_rel, jvp_rel, update_rel, update_cos = [], [], [], []
    states, per_state = [], {}
    for state, values in physical.items():
        if not isinstance(values, dict):
            continue
        states.append(state)
        if isinstance(values.get("J_rel"), (int, float)):
            j_rel.append(values["J_rel"])
        if isinstance(values.get("JVP_rel"), list):
            jvp_rel.extend(v for v in values["JVP_rel"] if isinstance(v, (int, float)))
        if isinstance(values.get("update_rel"), (int, float)):
            update_rel.append(values["update_rel"])
        if isinstance(values.get("update_cos"), (int, float)):
            update_cos.append(values["update_cos"])
        per_state[state] = {
            "j_rel": values.get("J_rel"),
            "jvp_rel": _mean(values.get("JVP_rel") or []),
            "update_rel": values.get("update_rel"),
            "update_cos": values.get("update_cos"),
            "lambda_rel": values.get("lambda_rel"),
        }
    validation = entry.get("validation_by_state") or {}
    val_means = {}
    for state, vals in validation.items():
        m = _mean(vals) if isinstance(vals, list) else None
        if m is not None:
            val_means[state] = round(m, 6)
    train_losses = entry.get("train_losses") or []
    return {
        "epoch": entry.get("epoch"),
        "seconds": entry.get("seconds"),
        "train_losses": [round(float(x), 6) for x in train_losses if isinstance(x, (int, float))],
        "train_loss_mean": _mean(train_losses),
        "validation_mean": _mean(val_means.values()),
        "validation_by_state": val_means,
        "j_rel_mean": _mean(j_rel),
        "jvp_rel_mean": _mean(jvp_rel),
        "update_rel_mean": _mean(update_rel),
        "update_cos_mean": _mean(update_cos),
        "states": sorted(states),
        "physical_by_state": per_state,
        "optimizer_steps": entry.get("optimizer_steps"),
        "max_gradient": entry.get("max_gradient"),
        "score": entry.get("score"),
        "learning_rate": entry.get("learning_rate"),
    }


def _load_training(path: Path) -> dict | None:
    try:
        st = path.stat()
    except OSError:
        return None
    key = str(path)
    with _LOCK:
        cached = _STATE["files"].get(key)
    if cached and cached["mtime"] == int(st.st_mtime * 1000) and cached["size"] == st.st_size:
        return cached["data"]
    try:
        data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return None
    if not isinstance(data, dict):
        return None
    history = data.get("history") or []
    parsed = {
        "seed": data.get("seed"),
        "converged": data.get("converged"),
        "best_epoch": data.get("best_epoch"),
        "total_seconds": data.get("seconds"),
        "epochs": len(history),
        "last": _epoch_metrics(history[-1]) if history else None,
        "curve": [
            {
                "epoch": e.get("epoch"),
                "loss": _mean(e.get("train_losses") or []),
                "j_rel": _mean(
                    [v.get("J_rel") for v in (e.get("physical") or {}).values() if isinstance(v, dict)]
                ),
                "update_rel": _mean(
                    [v.get("update_rel") for v in (e.get("physical") or {}).values() if isinstance(v, dict)]
                ),
            }
            for e in history
        ],
        "mtime": int(st.st_mtime * 1000),
        "size": st.st_size,
        "path": str(path),
    }
    with _LOCK:
        _STATE["files"][key] = {"mtime": int(st.st_mtime * 1000), "size": st.st_size, "data": parsed}
    return parsed


def _checkpoints(seed_dir: Path) -> list[dict]:
    out = []
    try:
        for p in seed_dir.glob("*.pt"):
            st = p.stat()
            out.append({"name": p.name, "size": st.st_size, "mtime": int(st.st_mtime * 1000)})
    except OSError:
        pass
    return sorted(out, key=lambda c: c["mtime"], reverse=True)


def _training_processes() -> list[dict]:
    procs = system.procs_matching("train")
    out, seen = [], set()
    for p in procs:
        pid = p["pid"]
        if pid in seen:
            continue
        seen.add(pid)
        cmd = (p.get("cmdline") or "").lower()
        if "python" not in cmd and "python.exe" not in cmd:
            continue
        ident = system.identity(pid, p.get("created_epoch"))
        if not ident.get("alive"):
            continue
        out.append(
            {
                "pid": pid,
                "name": p.get("name"),
                "started_epoch": p.get("created_epoch"),
                "cmdline": p.get("cmdline"),
                "verified": ident.get("verified"),
            }
        )
    return out


def _experiments(root: Path) -> list[dict]:
    out = []
    try:
        for p in sorted(root.glob("*.json")):
            if p.name.startswith("."):
                continue
            st = p.stat()
            if st.st_size > 2_000_000:
                continue
            keys = []
            try:
                keys = list(json.loads(p.read_text(encoding="utf-8")).keys())[:10]
            except Exception:
                pass
            out.append({"name": p.name, "size": st.st_size, "mtime": int(st.st_mtime * 1000), "keys": keys})
    except OSError:
        pass
    return out[:20]


def snapshot() -> dict:
    roots = _roots()
    seeds = []
    active = None
    for root in roots:
        try:
            dirs = [p for p in root.iterdir() if p.is_dir() and p.name.startswith("seed_")]
        except OSError:
            continue
        for seed_dir in sorted(dirs):
            training = _load_training(seed_dir / "training.json")
            entry = {
                "dir": f"{root.name}/{seed_dir.name}" if len(roots) > 1 else seed_dir.name,
                "seed": (training or {}).get("seed") or seed_dir.name.replace("seed_", ""),
                "root": str(root),
                "training": training,
                "checkpoints": _checkpoints(seed_dir),
                "dir_mtime": int(seed_dir.stat().st_mtime * 1000),
            }
            seeds.append(entry)
            stamp = max([training["mtime"]] if training else [], default=entry["dir_mtime"] or 0)
            if active is None or stamp > active.get("_stamp", 0):
                entry["_stamp"] = stamp
                active = entry

    if active:
        active = dict(active)
        active.pop("_stamp", None)

    experiments = []
    validation = []
    for root in roots:
        experiments.extend(_experiments(root))
        vroot = root / "validation"
        if vroot.exists():
            try:
                for p in sorted(vroot.glob("*.json")):
                    st = p.stat()
                    validation.append({"name": p.name, "size": st.st_size, "mtime": int(st.st_mtime * 1000)})
            except OSError:
                pass

    procs = _training_processes()
    jobs: dict[str, list[int]] = {}
    for p in procs:
        cmd = p.get("cmdline") or ""
        key = cmd.split(".py", 1)[-1] if ".py" in cmd else cmd
        jobs.setdefault(key, []).append(p["pid"])

    return {
        "roots": [str(r) for r in roots],
        "root": str(roots[0]) if roots else None,
        "seeds": seeds,
        "active": active,
        "active_inference": "按 training.json / checkpoint 最近写入推断；进程命令行不携带种子" if seeds else None,
        "experiments": experiments[:20],
        "validation": validation[:20],
        "processes": procs,
        "process_count": len(procs),
        "job_count": len([k for k in jobs if k]),
        "jobs": [{"cmdline": k, "pids": v} for k, v in jobs.items()],
        "gpu": system.snapshot().get("gpu"),
    }
