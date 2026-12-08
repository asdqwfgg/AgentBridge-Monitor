# Architecture

```
┌──────────────────────────────┐
│ Tauri 2 shell (Rust)         │
│  · single instance           │
│  · tray / notifications      │
│  · window state              │
│  · backend lifecycle+token   │
└──────────────┬───────────────┘
               │  loopback HTTP + X-Monitor-Token
┌──────────────▼───────────────┐
│ Python data service          │
│  adapters: codex / dsh /     │
│  bridge / compute / demo     │
│  stream builder, billing,    │
│  search index                │
└──────────────┬───────────────┘
               │ read-only file access
   Codex rollouts · DSH sessions · AgentBridge SQLite/NDJSON · compute metadata
```

## Event model

The stream builder emits nodes with a stable shape:

```json
{
  "kind": "tool",
  "at": 1796600030000,
  "callId": "call_…",
  "name": "pwsh",
  "args": "{…}",
  "result": "…",
  "error": false,
  "result_at": 1796600030500
}
```

Kinds: `user_input`, `assistant`, `reasoning`, `tool`, `compute`,
`external_job`, `final`, `review`, plus `codex_instruction` on a revision.

Provenance rules:

* task ↔ session: the database `session_id` must equal the session file's own
  `id`;
* task ↔ process: PID plus process creation time within 2 s;
* task ↔ Codex: the literal `task_id` in an MCP `submit_task`/`review_task`
  call (or the bridge's own instruction history);
* no link is inferred from timestamps, working directories or title similarity.

## Cost attribution

Each request is priced at its own timestamp with the era-appropriate rate
(cache hit / miss / output; peak or off-peak). A revision's cost is the sum of
requests from the matching DSH `turn`; the task total sums its revisions. The
session totals are never added repeatedly.

Official balance/debit, when present, comes from a local snapshot and is shown
separately from the local estimate.

## Backend lifecycle

The shell spawns the bundled sidecar with `--port 0 --token <random>` and waits
for `.cache/server.json` whose PID matches the child. On exit it kills only that
child. If a compatible server is already published and healthy, the shell
attaches to it instead and never kills it.

The token is per process, sent as `X-Monitor-Token`, validated with a constant
time comparison, and never written to logs.

## Frontend

Plain ES2020 modules (no framework): a two-pane view, incremental polling of
`/api/stream/<id>`, expanded-state preservation, client-side filtering, and a
small settings layer persisted in local storage. Markdown is rendered as escaped
text with code blocks only; no HTML from tool output is executed.
