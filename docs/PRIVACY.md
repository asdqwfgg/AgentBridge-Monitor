# Privacy

AgentBridge Monitor is designed to read agent telemetry that is already on your
machine, and to do nothing else with it.

## What is read

| Source | Data | Permission |
|---|---|---|
| Codex | rollout JSONL under `$CODEX_HOME/sessions` | read-only |
| DSH | `session.v4.jsonl.zstd` under `$DSH_HOME/sessions` | read-only |
| AgentBridge (optional) | `runtime/bridge.sqlite3` + NDJSON attempt logs | SQLite `mode=ro` |
| Compute roots (optional) | `training.json`, checkpoint *metadata* | read-only, small files only |
| Balance (optional) | a snapshot previously written by a locally installed balance widget | read-only; no key access |

No API key, browser token, cookie or credential file is read. The app never
opens `auth.json`, `.credentials.yaml` or `.env`.

## What is stored

Only the app's own files under `%APPDATA%\AgentBridgeMonitor\`:

* `config.json` — the data-source paths and language you selected;
* `cache/` — parse caches and the per-run discovery file (`server.json` also
  contains the random local token; it is never logged);
* `logs/backend.log` — service diagnostics, no session content.

UI preferences (theme, font, pinned tasks, read state) live in the WebView's
local storage.

## Network

The data service binds `127.0.0.1` and is reachable only from the local app,
which must present the per-instance token. There is no telemetry, no cloud sync,
and no runtime outbound request. The optional “check for updates” action fetches
the public GitHub release metadata only when you trigger it; it sends nothing
about your sessions.

## Exports

Markdown/JSON exports are written only to the path you pick in the native save
dialog. Credential-shaped strings are redacted before export. Original raw logs
are never uploaded or attached automatically.

## Removing data

Uninstalling removes the application. `%APPDATA%\AgentBridgeMonitor` can be
deleted separately; it contains no agent source data. Deleting it never touches
Codex/DSH sessions, the AgentBridge database or research outputs.
