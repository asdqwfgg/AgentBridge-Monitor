# Data sources

Three adapters are independent. Each reports its own status; a missing adapter
never blocks the others.

## Discovery order

| Source | Environment | Config | Conventional candidates |
|---|---|---|---|
| Codex | `CODEX_HOME` | `codex_home` | `%USERPROFILE%\.codex` |
| DSH | `DSH_HOME` | `dsh_home` | `%USERPROFILE%\.dsh` |
| AgentBridge | `AGENTBRIDGE_HOME` | `bridge_root` | `%LOCALAPPDATA%\AgentBridge`, `%USERPROFILE%\AgentBridge`, `%APPDATA%\AgentBridge` |
| Compute roots | — | `research_roots` | none (must be configured) |

No full-disk scan is performed. Environment variables win over the config file.
Statuses: `connected`, `unconfigured`, `missing`, `empty`, `unsupported`,
`error`, `indexing`.

## Codex

`<CODEX_HOME>/sessions/YYYY/MM/DD/rollout-*.jsonl`

The adapter reads `session_meta`, user/assistant messages, `custom_tool_call`,
`function_call`, their outputs, and MCP calls to a delegation server. Token
counters are kept separate from local API cost: a Codex subscription is not an
API bill.

## DSH

`<DSH_HOME>/sessions/<project>/<session>/session.v4.jsonl.zstd`

* multi-frame zstd JSONL; the reader concatenates every frame;
* `assistant/message` carries per-request usage (`inputTokens`,
  `cacheReadTokens`, `cacheWriteTokens`, `outputTokens`, `totalTokens`);
* `tool/call` and `tool/result` are merged by `callId`;
* `turn` splits a session reused across revisions, so a shared session is never
  billed twice;
* files are cached by `(path, mtime, size)` and only changed files are re-parsed.

## AgentBridge (optional, collaboration mode)

SQLite `<bridge_root>/runtime/bridge.sqlite3`, opened read-only.

Required columns for collaboration mode: `task_id`, `project_id`, `stage`,
`objective`, `session_id`, `revision`, `attempts`, `status`, `review_*`,
`log_paths`, `process_id`, `process_start_time`, `output_dir`,
`instruction_history`.

Attempt logs: `<bridge_root>/runtime/logs/<task>.<aN.M>.jsonl` — the bridge's
streamed JSON (`thinking`, `tool_call`, `tool_result`, `text`, `final`). They
carry no per-line timestamps; tool rows take their timestamp from the matching
DSH `callId`, other rows show “time not recorded”.

Process identity is proven by PID **and** creation time (±2 s). External
parent/child processes from the same job are grouped into one node.

If the schema is not recognised the source is `unsupported` and the app remains
in standalone mode.

## Compute roots (optional)

Any directory containing `seed_*` subdirectories with `training.json` and
`*.pt` checkpoint metadata. Only small JSON files and file stats are read.
Tensors, matrices and labels are never loaded.

Metrics shown are whatever exists; missing fields stay unknown. When the seed
cannot be tied to a live process, the UI says “observed snapshot”, not “current
state”.

## Local index

Search uses a background in-memory index of task records, Codex rollouts and the
most recent DSH sessions (bounded). It is built once per process and stored only
in memory; originals are never modified.
