# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/) and the project uses SemVer.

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
