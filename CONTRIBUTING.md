# Contributing

Thanks for helping improve AgentBridge Monitor.

## Ground rules

1. **Read-only by design.** No feature may create/cancel agent tasks, trigger
   reviews, execute shells, or write to a source database/session.
2. **No fabricated data.** Unknown must stay unknown. Do not replace missing
   values with zero or invented samples.
3. **Provenance matters.** A link between records must be backed by a real id
   (`task_id`, `session_id`, call id) or an explicit unknown label — never by
   timestamp proximity.
4. **No secrets.** Never commit sessions, credentials, real account balances,
   personal paths or research data.

## Development

```powershell
# backend (Python 3.11+)
cd backend
pip install -r requirements.txt
$env:PYTHONPATH = (Get-Location)
python -m agentbridge_monitor.server --port 8899 --token dev --owner dev

# desktop (Node 20+, Rust stable, WebView2)
cd ..
npm install
npm run tauri dev
```

See [docs/BUILD.md](docs/BUILD.md) for the sidecar and release builds.

## Tests

```powershell
python -m unittest discover -s tests/python -v
node --check src/app.js
cargo check --manifest-path src-tauri/Cargo.toml
```

## Pull requests

* Keep changes focused; describe the user-visible effect and the data source.
* Add or update tests for adapter, pricing or stream logic.
* Do not reformat unrelated files.
* UI changes: include a screenshot using **synthetic demo data** only.

## License

By contributing you agree that your contribution is licensed under the MIT
license of this repository.
