# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/) and the project uses SemVer.

## [2.2.0] — 2026-12-08

Codex v26 moved supervisor conversations from rollout JSONL files into a paginated
SQLite history. The Codex adapter now reads that store, so the "who dispatched the
task / how the supervisor reviewed it" stage is populated again.

### Added
- `codex_history` adapter: reads `thread_history_1.sqlite` (`thread_turns`,
  `thread_items`) plus `state_5.sqlite` thread metadata with `mode=ro` and
  `PRAGMA query_only`. Records are cached by database size/mtime, so the ~2 s first
  scan does not repeat on every refresh.
- `mcpToolCall` extraction for the delegation MCP server (`submit_task`,
  `review_task`, `resume_task`, `cancel_task`, …): `task_id`, `stage`, `decision`,
  `objective` and review `findings`.
- `codex.summary()` now reports `history_threads`, `history_calls` and a nested
  `history` block next to the legacy rollout counters.
- Data-source discovery reports the Codex history database, its thread count and
  the combined detail line; `sessions` still counts legacy rollouts.

### Changed
- The chain's review step shows a findings excerpt next to the verdict.
- The chain's "Codex stage missing" note explains that an in-progress Codex turn is
  persisted only when the turn completes.

### Compatibility
- Legacy `sessions/YYYY/MM/DD/rollout-*.jsonl` parsing is unchanged; both stores are
  merged, and a missing history database degrades to the previous behaviour.

## [2.1.1] — 2026-12-08

Patch release fixing the task timeline endpoint on real bridge data.

### Fixed
- `GET /api/stream/<task>` answered 500 whenever a bridge NDJSON execution log was
  present: the log reader referenced a `MAX_FIELD_CHARS` constant that never
  existed. The cap is now defined (`config.MAX_FIELD_CHARS = 12000`) and applied
  to every rendered field.
- Added a regression test that parses real NDJSON log lines, including an
  over-long field, so the reader can no longer fail silently.

### Notes
- No data-model, config-schema or UI changes. Portable ZIP and NSIS installer are
  rebuilt for this version; the v2.1.0 binaries are superseded.

## [2.1.0] — 2026-12-08

First public release.

### Added
- Native Windows desktop app (Tauri 2) with a two-pane collaboration view.
- Data-source adapters: Codex rollouts, DSH `session.v4` sessions, optional
  AgentBridge SQLite/NDJSON collaboration source, optional compute roots.
- Three explicit modes: collaboration, standalone, demo (synthetic data).
- First-run discovery wizard and settings for custom source paths.
- Revision-aware message stream: instruction → execution → tool nodes →
  review, with per-run cost attribution.
- Tool call/result merging by call id, exit code extraction, expandable
  arguments and results.
- Global search (`Ctrl+K`) with a local index; in-task search (`Ctrl+F`).
- Markdown / JSON export with redaction via a native save dialog.
- Light, dark and system themes; Simplified Chinese and English UI.
- System tray (open / settings / notifications / quit), optional minimize to
  tray on close, native notifications for review / acceptance / failure.
- Session-scoped random token, Host/Origin validation, read-only SQLite and
  loopback-only binding.
- Bundled Python data service (PyInstaller sidecar) — no Python needed on the
  user machine.
- NSIS installer and portable ZIP release artifacts; GitHub Actions CI and
  release workflow.
- MIT license, third-party notices, security and privacy documentation.

### Known limitations
- Windows x64 only in this release; other platforms are untested.
- Unsigned binaries (SmartScreen warning possible).
- A hard crash may leave the sidecar running; the next launch reattaches to it.
- Very old Codex rollouts may be missing, so some task instructions are shown
  from the task record with an explicit provenance note.
- NDJSON lines carry no timestamps; such rows show “time not recorded”.
- The compute panel only reads small metadata files, not training logs or
  tensors that were never written.
