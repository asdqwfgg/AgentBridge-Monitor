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

Two stores are read, newest layout first:

| Layout | Path | What it holds |
|---|---|---|
| Paginated history (Codex v26+) | `<CODEX_HOME>/thread_history_1.sqlite` | `thread_turns` (turn status/timing) and `thread_items` (one JSON row per turn item) |
| Thread metadata | `<CODEX_HOME>/state_5.sqlite` | `threads`: title, cwd, model, token counter, first user message |
| Legacy rollouts | `<CODEX_HOME>/sessions/YYYY/MM/DD/rollout-*.jsonl` | older installs; still supported for compatibility |

Both SQLite stores are opened with `mode=ro` plus `PRAGMA query_only`; nothing is
written, no WAL is checkpointed, and no lock outlives one query batch. The first
read of the history store takes about two seconds (a full `thread_items` scan for
`mcpToolCall` rows), so the parsed records are cached by database size/mtime and
re-parsed only when Codex writes.

What the adapter extracts from `thread_items`:

* `userMessage` / `agentMessage` — supervisor and user text, for titles, search
  and the standalone Codex thread view;
* `mcpToolCall` with a `deepseek_worker` (or any `deepseek`/`bridge`/`worker`)
  server — `submit_task`, `review_task`, `resume_task`, `cancel_task` and the rest
  of the delegation surface, including `task_id`, `stage`, `decision`,
  `objective` and review `findings`.

The chain view links a task to its Codex turn when those call arguments carry the
same `task_id`; the review step then shows the verdict and a findings excerpt.
An in-progress turn is not yet in the history store — Codex persists turn items
when the turn completes, so a running supervisor turn appears only after it ends
(the task view says so instead of guessing).

Token counters from `state_5.sqlite` stay separate from local API cost: a Codex
subscription is not an API bill.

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

Search uses a background in-memory index of task records, Codex history and
rollouts, and the most recent DSH sessions (bounded). It is built once per process
and stored only in memory; originals are never modified.
