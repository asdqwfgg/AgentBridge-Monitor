# Build

## Prerequisites (development only)

| Tool | Version used | Notes |
|---|---|---|
| Windows | 10/11 x64 | tested on this release line only |
| Node.js | 24.x (20+ works) | frontend is plain JS; Node only drives the Tauri CLI |
| Rust | stable MSVC (1.100 at release) | `rustup default stable-msvc` |
| Visual Studio Build Tools | 2022 | MSVC linker for Rust |
| Python | 3.12 | only to freeze the sidecar |
| WebView2 | Evergreen | runtime, present on Windows 11; installer can bootstrap |

## 1. Python data service (sidecar)

```powershell
cd backend
pip install -r requirements.txt pyinstaller
./build_backend.ps1
```

`build_backend.ps1` runs PyInstaller (`--onefile`) with the demo dataset embedded
and copies the result to `src-tauri/binaries/agentbridge-backend.exe`.

The frozen service is self-contained; the end user does not need Python.

## 2. Desktop app

```powershell
npm install
npm run tauri build -- --bundles nsis
```

Artifacts:

* `src-tauri/target/release/agentbridge-monitor.exe`
* `src-tauri/target/release/bundle/nsis/AgentBridge Monitor_<version>_x64-setup.exe`

Portable package:

```powershell
./scripts/build_portable.ps1
```

It assembles `dist-portable/AgentBridge-Monitor_<version>_x64-portable/` with the
exe, `binaries/agentbridge-backend.exe`, `LICENSE`, `README.md` and a zip.

## 3. Development run

Terminal A — backend from source:

```powershell
cd backend
$env:PYTHONPATH = (Get-Location)
python -m agentbridge_monitor.server --port 8899 --token devtoken --owner dev
```

Terminal B — Tauri shell (it falls back to the Python backend when no frozen
sidecar exists):

```powershell
npm run tauri dev
```

The shell starts the backend itself in development; `backend_info` exposes the
token to the frontend.

## Configuration

Runtime config: `%APPDATA%\AgentBridgeMonitor\config.json`

```json
{
  "codex_home": "D:\\optional\\codex-home",
  "dsh_home": "D:\\optional\\dsh-home",
  "bridge_root": "D:\\optional\\AgentBridge",
  "research_roots": ["D:\\optional\\training-output"],
  "demo": false,
  "language": "zh"
}
```

Environment overrides: `CODEX_HOME`, `DSH_HOME`, `AGENTBRIDGE_HOME`,
`AGENTBRIDGE_MONITOR_HOME` (app data), `AGENTBRIDGE_MONITOR_CONFIG`.

## Troubleshooting

* **“安装包缺少后端组件”** — build and copy the sidecar before `tauri build`.
* **`cargo` not found** — open a shell with `%USERPROFILE%\.cargo\bin` on PATH.
* **NSIS config error** — this project targets Tauri 2.13; older/newer config
  shapes differ (see `src-tauri/tauri.conf.json`).
* **WebView2 missing** — the NSIS installer uses `downloadBootstrapper`; on a
  fully offline machine install the Evergreen runtime manually.
