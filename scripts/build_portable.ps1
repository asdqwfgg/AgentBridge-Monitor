# Assemble a portable ZIP from an existing Tauri release build.
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$version = (Get-Content (Join-Path $root 'package.json') -Raw | ConvertFrom-Json).version
$release = Join-Path $root 'src-tauri\target\release'
$exe = Join-Path $release 'agentbridge-monitor.exe'
$sidecarDir = Join-Path $root 'src-tauri\binaries\agentbridge-backend'
$sidecar = Join-Path $sidecarDir 'agentbridge-backend.exe'

if (-not (Test-Path $exe)) { throw "missing $exe (run: npm run tauri build)" }
if (-not (Test-Path $sidecar)) { throw "missing sidecar (run: backend/build_backend.ps1)" }

$name = "AgentBridge-Monitor_${version}_x64-portable"
$out = Join-Path $root "dist-portable\$name"
if (Test-Path $out) { Remove-Item -Recurse -Force $out }
New-Item -ItemType Directory -Force (Join-Path $out 'binaries') | Out-Null

Copy-Item $exe (Join-Path $out 'AgentBridge Monitor.exe')
Copy-Item $sidecarDir (Join-Path $out 'binaries\agentbridge-backend') -Recurse
Copy-Item (Join-Path $root 'LICENSE') $out
Copy-Item (Join-Path $root 'README.md') $out
Copy-Item (Join-Path $root 'THIRD_PARTY_NOTICES.md') $out
@"
AgentBridge Monitor v$version - portable build

Run "AgentBridge Monitor.exe". The bundled data service is in binaries\.
No installer, no Python, no admin rights required.
Config and cache live in %APPDATA%\AgentBridgeMonitor (separate from this folder).
"@ | Set-Content -Encoding utf8 (Join-Path $out 'PORTABLE-README.txt')

$zip = Join-Path $root "dist-portable\$name.zip"
if (Test-Path $zip) { Remove-Item -Force $zip }
Compress-Archive -Path (Join-Path $out '*') -DestinationPath $zip
Write-Host "portable -> $zip"
