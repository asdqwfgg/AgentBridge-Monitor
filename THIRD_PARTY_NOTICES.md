# Third-party notices

AgentBridge Monitor is distributed under the MIT license (see `LICENSE`).
It bundles or depends on the following third-party components. Their licenses
apply to those components; this project claims no ownership over them.

## Runtime dependencies

| Component | Version | License | Copyright / notes |
|---|---|---|---|
| Tauri | 2.x | MIT OR Apache-2.0 | © Tauri Programme within The Commons Conservancy |
| tauri-plugin-single-instance | 2.x | MIT OR Apache-2.0 | © Tauri Programme |
| tauri-plugin-window-state | 2.x | MIT OR Apache-2.0 | © Tauri Programme |
| tauri-plugin-notification | 2.x | MIT OR Apache-2.0 | © Tauri Programme |
| rfd (native file dialog) | 0.15 | MIT | © Polyfloyd |
| serde / serde_json | 1.x | MIT OR Apache-2.0 | © Serde Developers |
| uuid | 1.x | Apache-2.0 OR MIT | © uuid-rs contributors |
| zstandard (Python) | 0.25 | BSD-3-Clause | © Gregory Szorc / Zstandard contributors |
| Zstandard (libzstd, via python-zstandard) | 1.5.x | BSD-3-Clause | © Meta Platforms, Inc. and affiliates |
| PyInstaller (build tool, bootloader) | 6.x | GPL-2.0-or-later WITH Bootloader-exception | © PyInstaller Development Team |
| WebView2 runtime | Evergreen | Microsoft software license | Provided by Microsoft; installed by the installer if missing |

## Design and prior-art references (no source code copied)

The following projects were read for product and interaction design. No source
code, images, fonts or brand assets were copied from them into this repository.

- **Trajectory Viewer** — https://github.com/ZH-TX3/trajectory-viewer
  MIT License, Copyright (c) 2025 DSH Team. Concept reference for session
  timelines and tool-call detail panels. The MIT notice is retained here in
  full:

  ```
  MIT License

  Copyright (c) 2025 DSH Team

  Permission is hereby granted, free of charge, to any person obtaining a copy
  of this software and associated documentation files (the "Software"), to deal
  in the Software without restriction, including without limitation the rights
  to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
  copies of the Software, and to permit persons to whom the Software is
  furnished to do so, subject to the following conditions:

  The above copyright notice and this permission notice shall be included in all
  copies or substantial portions of the Software.

  THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
  IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
  FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
  AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
  LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
  OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
  SOFTWARE.
  ```

- **CC Switch** — https://github.com/farion1231/cc-switch (MIT): desktop layout,
  settings and release conventions reference.
- **SessionHub** — https://github.com/chingleel17/SessionHub: project grouping,
  pinning and unread-state concepts reference.
- **Agents Session Viewer** — https://github.com/catesandrew/agents-session-viewer:
  search and export interaction reference.
- **dsh-ui-usage-billing** — https://github.com/kenz1117/dsh-ui-usage-billing (MIT):
  request-level billing and balance reconciliation concepts. The plugin itself is
  an independent tool and is not bundled here.
- **shadcn/ui**, **Radix UI**, **TanStack Virtual**: interaction and accessibility
  principles. No packages from these projects are included.
- **Agent Monitor** — https://github.com/Hoemr/agent-monitor: only general
  multi-agent status concepts were reviewed; its license was not confirmed, so no
  code, text or assets from it are used.

## Trademarks

Codex, DeepSeek, Windows, and other names are trademarks of their respective
owners. This project is an independent observer and is not affiliated with or
endorsed by OpenAI or DeepSeek.
