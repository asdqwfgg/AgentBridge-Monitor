# Build the bundled Python data service and place it in the Tauri resources.
param(
    [string]$Python = "python"
)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$backend = Join-Path $root 'backend'
$binaries = Join-Path $root 'src-tauri\binaries'

Push-Location $backend
try {
    & $Python -m PyInstaller `
        --noconfirm --onedir --contents-directory _internal --name agentbridge-backend `
        --distpath (Join-Path $root 'dist-backend') `
        --workpath (Join-Path $root 'build\pyi-backend') `
        --specpath (Join-Path $root 'build') `
        --paths . `
        --add-data "$backend\agentbridge_monitor\demo_data.json;agentbridge_monitor" `
        --hidden-import zstandard --collect-submodules zstandard `
        run_backend.py
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed ($LASTEXITCODE)" }
} finally {
    Pop-Location
}

New-Item -ItemType Directory -Force $binaries | Out-Null
$target = Join-Path $binaries 'agentbridge-backend'
if (Test-Path $target) { Remove-Item -Recurse -Force $target }
Copy-Item (Join-Path $root 'dist-backend\agentbridge-backend') $target -Recurse -Force
Write-Host "sidecar -> $target\agentbridge-backend.exe"
