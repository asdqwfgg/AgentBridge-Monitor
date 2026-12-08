# AgentBridge Monitor

**A local-first, read-only desktop observer for coding-agent collaboration.**

AgentBridge Monitor shows what a supervising agent actually asked for, what the
executing agent actually did, which tools it called, what came back, how the run
was reviewed, and what the request-level token usage and API cost were — in one
native Windows window.

It is **not** an agent controller, not a task runner, and not a research
dashboard. It never creates tasks, never reviews, never executes a shell and
never writes to an agent's database.

[English](README.md) · [简体中文](README.zh-CN.md)

![Instruction and execution](docs/screenshots/main-instruction.png)

| Tool call merged with its result | Review and revision chain |
|---|---|
| ![Tool call](docs/screenshots/tool-call.png) | ![Review](docs/screenshots/review.png) |
| **Local search** | **Data sources and privacy settings** |
| ![Search](docs/screenshots/search.png) | ![Settings](docs/screenshots/settings.png) |

All screenshots use the bundled synthetic demo data.

## Why it exists

Coding agents are increasingly supervised by one model and executed by another
(e.g. Codex delegating to DeepSeek). The agent UIs show fragments: the
supervisor sees a task id, the worker sees a prompt, and the real instruction,
tool calls, review verdict and cost live in different logs. AgentBridge Monitor
reconstructs the collaboration from local records, with explicit provenance for
every link.

Unlike a plain session viewer, it can:

* show the **actual instruction** sent to the executor (not a generated title),
* merge each tool call with its result by call id,
* keep **revision chains** in one continuous stream,
* show the supervisor's **review decision** next to the run it judged,
* attribute **request-level usage and estimated cost** per run and per task,
* link a task to a real OS process and a local compute job,
* work **without** AgentBridge when only Codex or DSH sessions exist.

## What it is not

* No task creation, cancellation, auto-review, shell execution or goal editing.
* No telemetry, no cloud sync, no uploaded sessions.
* No API key requirement: local sessions are read directly.
* No fabricated data: missing fields, unknown links and unpriced models are shown
  as unknown.

## Running modes

| Mode | Requirement | What you see |
|---|---|---|
| **Collaboration** | A compatible AgentBridge runtime database | Tasks, revisions, Codex↔DeepSeek links, reviews, process relationships |
| **Standalone** | `CODEX_HOME` / `DSH_HOME` sessions only | Codex and DSH sessions, execution events, available local usage |
| **Demo** | Nothing installed | Bundled **synthetic** sample data, clearly labelled |

Data-source status is always explicit: connected, not configured, path missing,
unsupported format, read error, empty, or indexing. Unknown never becomes zero.

## Install

Download the latest release from the
[Releases page](https://github.com/asdqwfgg/AgentBridge-Monitor/releases):

* `AgentBridge-Monitor_*_x64-setup.exe` — Windows 10/11 x64 installer
  (per-user install; no admin rights required).
* `AgentBridge-Monitor_*_x64-portable.zip` — unpack and run; no installer.

The installer checks for the Microsoft WebView2 runtime and offers to install it
if missing. The Python data service is bundled; **no Python, Node.js, Rust or
Anaconda installation is required** on the target machine.

The binaries are **not code-signed**. Windows SmartScreen may show a warning for
an unsigned installer; verify the release checksum if that matters to you.

## First run

1. Pick a language.
2. The app scans conventional locations and reports what it found:
   `CODEX_HOME` / `%USERPROFILE%\.codex`, `DSH_HOME` / `%USERPROFILE%\.dsh`,
   and AgentBridge under `%LOCALAPPDATA%\AgentBridge` or `%USERPROFILE%\AgentBridge`.
3. You can point it at custom paths in **Settings → Data sources**.
4. With no source at all, choose **Demo data** to explore the UI.

Configuration lives in `%APPDATA%\AgentBridgeMonitor\config.json`; the install
directory and user configuration are separate. Only the app's own config is
written.

## Supported local formats

* **DSH** (`0.2.x`): `sessions/<project>/<session>/session.v4.jsonl.zstd`
  (multi-frame zstd JSONL; per-request usage, tool calls and results).
* **Codex** (`v26+`): `thread_history_1.sqlite` paginated history
  (`thread_turns`, `thread_items`) plus `state_5.sqlite` thread metadata — the
  supervisor's dispatch and review calls are read from `mcpToolCall` arguments.
  Legacy `sessions/YYYY/MM/DD/rollout-*.jsonl` is still supported.
* **AgentBridge (optional)**: SQLite `runtime/bridge.sqlite3` read with
  `mode=ro`, plus its NDJSON attempt logs for live execution.
* **Compute (optional)**: a user-configured output root containing `seed_*`
  directories with `training.json` and checkpoint metadata. Tensor files are
  never loaded.

Formats are detected by content, not by fixed drive letters or user names.

## AgentBridge compatibility

Collaboration mode expects the AgentBridge task schema used by the reference
deployment: a `tasks` table with `task_id`, `revision`, `session_id`,
`review_*`, `log_paths`, `process_id` and `process_start_time`, and NDJSON
attempt logs named `<task>.<aN.M>.jsonl`. If the database does not contain this
schema the source is reported as **unsupported** and the app stays in standalone
mode.

The AgentBridge scheduler itself is **not** part of this project and is not
published here. Collaboration mode is optional; standalone mode needs no
AgentBridge.

## Privacy and security

* Local-only: the data service binds `127.0.0.1`, requires a per-instance random
  token, validates `Host` and `Origin`, and exposes only fixed read routes.
* The only write endpoint stores the app's own settings file.
* Production SQLite is opened read-only. No source session, task database or
  research file is modified.
* API keys, browser tokens and credentials are never read. Balance is only shown
  when a locally installed balance widget has already cached it.
* Exports are redacted; markdown and tool output are rendered as text, never as
  executable HTML.
* No telemetry and no external network calls at runtime. The only optional
  network feature is the public GitHub release check you trigger yourself.

See [PRIVACY.md](docs/PRIVACY.md) and [SECURITY.md](SECURITY.md).

## Build from source

Prerequisites (development only): Node.js 20+, Rust stable (MSVC), Python 3.11+
and WebView2.

```powershell
# 1. Python sidecar (bundled data service)
cd backend
pip install pyinstaller zstandard
./build_backend.ps1            # -> dist-backend/agentbridge-backend.exe

# 2. copy the onedir sidecar next to the Tauri bundle resources
New-Item -ItemType Directory -Force ../src-tauri/binaries/agentbridge-backend | Out-Null
copy ../dist-backend/agentbridge-backend/* ../src-tauri/binaries/agentbridge-backend/ -Recurse

# 3. desktop app
cd ..
npm install
npm run tauri build            # NSIS installer + release exe
```

For development without freezing Python:

```powershell
cd backend
$env:PYTHONPATH = (Get-Location)
python -m agentbridge_monitor.server --port 8899 --token dev --owner dev
# then run the Tauri dev shell with the same token in the local dev config
```

See [docs/BUILD.md](docs/BUILD.md) for details.

## Keyboard shortcuts

| Shortcut | Action |
|---|---|
| `Ctrl+K` | Global search |
| `Ctrl+F` | Search in the current task |
| `Esc` | Close dialog/detail panel |
| Right-click a task | Pin / unpin |

Shortcuts are local to the app; no system-wide hotkeys are registered.

## FAQ

**Does it need an internet connection?** No. Everything is read locally.

**Does it need an API key?** No.

**Why is cost “unknown”?** The model was not in the verified rate table, the
session predates the local logs, or the account-level balance source is absent.
Unknown is never replaced with zero.

**Why “Codex session not matched” for an old task?** The instruction is taken
from the task record (objective / revision history), but the original Codex
rollout may have been pruned — or the Codex turn was still running, because Codex
persists turn items when the turn completes. The provenance line says so.

**Can it control my agents?** No. There is no write path to any agent.

## License

MIT — see [LICENSE](LICENSE). Third-party components and design references are
listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Product screenshots
use synthetic demo data only.
