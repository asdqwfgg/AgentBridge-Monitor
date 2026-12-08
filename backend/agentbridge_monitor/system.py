"""GPU and Windows process identity (read-only).

A background sampler refreshes the process table every few seconds so HTTP
handlers never block on WMI. Liveness is proven by PID *and* creation time, so a
recycled PID cannot be mistaken for the original research process.
"""
from __future__ import annotations

import ctypes
import json
import subprocess
import threading
import time
from datetime import datetime

_STATE: dict = {
    "procs": {},          # pid -> {name, ppid, created_epoch, cmdline}
    "procs_at": 0.0,
    "gpu": [],
    "gpu_at": 0.0,
    "gpu_error": None,
    "lock": threading.Lock(),
    "started": False,
}

_STILL_ACTIVE = 259
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


def _alive(pid: int) -> bool:
    if not pid:
        return False
    k32 = ctypes.windll.kernel32
    handle = k32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
    if not handle:
        return False
    code = ctypes.c_ulong()
    try:
        if not k32.GetExitCodeProcess(handle, ctypes.byref(code)):
            return False
        return code.value == _STILL_ACTIVE
    finally:
        k32.CloseHandle(handle)


def _sample_processes() -> dict:
    ps = (
        "$ErrorActionPreference='SilentlyContinue';"
        "Get-CimInstance Win32_Process | "
        "Select-Object ProcessId,ParentProcessId,Name,CreationDate,CommandLine | "
        "ConvertTo-Json -Compress -Depth 2"
    )
    try:
        out = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", ps],
            capture_output=True,
            text=True,
            timeout=20,
            encoding="utf-8",
            errors="replace",
            creationflags=0x08000000,
        ).stdout
        data = json.loads(out) if out.strip() else []
    except Exception:
        return {}
    if isinstance(data, dict):
        data = [data]
    procs = {}
    for item in data:
        pid = item.get("ProcessId")
        if pid is None:
            continue
        created = item.get("CreationDate")
        epoch = None
        if isinstance(created, str):
            try:
                # /Date(1733...)/  or ISO
                if created.startswith("/Date("):
                    epoch = int(created[6:-2]) / 1000.0
                else:
                    epoch = datetime.fromisoformat(created.replace("Z", "+00:00")).timestamp()
            except Exception:
                epoch = None
        procs[int(pid)] = {
            "pid": int(pid),
            "ppid": item.get("ParentProcessId"),
            "name": item.get("Name"),
            "created_epoch": epoch,
            "cmdline": (item.get("CommandLine") or "")[:1000],
        }
    return procs


def _sample_gpu() -> tuple[list, str | None]:
    query = (
        "index,name,utilization.gpu,memory.used,memory.total,temperature.gpu,"
        "power.draw,power.limit,clocks.sm"
    )
    try:
        out = subprocess.run(
            ["nvidia-smi", f"--query-gpu={query}", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=8,
            creationflags=0x08000000,
        )
        if out.returncode != 0:
            return [], (out.stderr or "nvidia-smi failed").strip()[:300]
        gpus = []
        for line in out.stdout.splitlines():
            parts = [p.strip() for p in line.split(",")]
            if len(parts) < 8:
                continue

            def num(x):
                try:
                    return float(x)
                except Exception:
                    return None

            gpus.append(
                {
                    "index": int(parts[0]),
                    "name": parts[1],
                    "util": num(parts[2]),
                    "mem_used": num(parts[3]),
                    "mem_total": num(parts[4]),
                    "temp": num(parts[5]),
                    "power": num(parts[6]),
                    "power_limit": num(parts[7]),
                    "clock": num(parts[8]) if len(parts) > 8 else None,
                }
            )
        return gpus, None
    except Exception as exc:
        return [], f"{type(exc).__name__}: {exc}"


def _loop() -> None:
    last_procs = 0.0
    while True:
        try:
            now = time.time()
            if now - last_procs > 6:
                procs = _sample_processes()
                if procs:
                    with _STATE["lock"]:
                        _STATE["procs"] = procs
                        _STATE["procs_at"] = now
                last_procs = now
            gpus, err = _sample_gpu()
            with _STATE["lock"]:
                _STATE["gpu"] = gpus
                _STATE["gpu_at"] = now
                _STATE["gpu_error"] = err
        except Exception:
            pass
        time.sleep(2.0)


def start() -> None:
    if _STATE["started"]:
        return
    _STATE["started"] = True
    t = threading.Thread(target=_loop, name="system-sampler", daemon=True)
    t.start()


def snapshot() -> dict:
    with _STATE["lock"]:
        return {
            "gpu": list(_STATE["gpu"]),
            "gpu_at": int(_STATE["gpu_at"] * 1000) if _STATE["gpu_at"] else None,
            "gpu_error": _STATE["gpu_error"],
            "procs_at": int(_STATE["procs_at"] * 1000) if _STATE["procs_at"] else None,
            "proc_count": len(_STATE["procs"]),
        }


def proc(pid: int | None) -> dict | None:
    if not pid:
        return None
    with _STATE["lock"]:
        p = _STATE["procs"].get(int(pid))
    return dict(p) if p else None


def procs_matching(needle: str) -> list[dict]:
    needle = needle.lower()
    with _STATE["lock"]:
        items = list(_STATE["procs"].values())
    return [dict(p) for p in items if needle in (p.get("cmdline") or "").lower()]


def identity(pid: int | None, start_epoch: float | None) -> dict:
    """Prove a process identity: same PID *and* same creation time (±2s)."""
    result = {"pid": pid, "alive": False, "verified": False, "detail": "无 PID"}
    if not pid:
        return result
    info = proc(pid)
    alive = _alive(int(pid))
    if not info:
        # The sampler table can lag a fresh process; liveness itself is checked
        # directly so a live research job is never reported as gone.
        result["alive"] = alive
        result["detail"] = "进程存活，但暂未取到创建时间" if alive else "进程不存在"
        return result
    result["alive"] = alive
    result["name"] = info.get("name")
    result["cmdline"] = info.get("cmdline")
    result["created_epoch"] = info.get("created_epoch")
    if start_epoch and info.get("created_epoch"):
        delta = abs(info["created_epoch"] - float(start_epoch))
        result["delta_s"] = round(delta, 3)
        if delta <= 2.0:
            result["verified"] = True
            result["detail"] = "PID 与启动时间一致"
        else:
            result["detail"] = f"PID 存在但启动时间差 {delta:.1f}s，身份不匹配"
    else:
        result["detail"] = "缺少启动时间基线，无法证明身份"
    if not alive and result["verified"]:
        result["detail"] = "进程已退出"
    return result
