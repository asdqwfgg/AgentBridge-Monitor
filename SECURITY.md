# Security policy

## Reporting a vulnerability

Please open a private security advisory on GitHub
(`Security → Advisories → Report a vulnerability`) or contact the maintainers
through the repository. Do not open a public issue with exploit details.

We aim to acknowledge reports within 7 days. Please include the app version,
Windows version, reproduction steps and whether any local data was exposed.

## Threat model

AgentBridge Monitor is a **local read-only observer**:

* the bundled data service binds `127.0.0.1` only and requires a random
  per-instance token (`X-Monitor-Token`);
* `Host` and `Origin` are pinned to loopback / the Tauri webview origin;
* only fixed read routes exist; no path parameter reaches the filesystem;
* the only write endpoint stores the app's own settings file;
* SQLite is opened with `mode=ro`;
* API keys and browser tokens are never read;
* no telemetry and no runtime outbound network requests.

## Out of scope

* Reading data that the local user can already read with normal file access.
* Windows SmartScreen warnings for unsigned builds (documented limitation).
* Attacks that already require code execution as the logged-in user.

## Release verification

Release artifacts are built by GitHub Actions from the tagged source. There is
no code-signing certificate at this time; compare the SHA-256 digest published in
the release notes with the downloaded file.
