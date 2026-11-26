# Stop DropShop: only the two processes scripts\start-dropshop.ps1 started.
#   powershell -ExecutionPolicy Bypass -File scripts\stop-dropshop.ps1
$repo = Split-Path -Parent $PSScriptRoot
$pidFile = Join-Path $repo "shop\.dropshop-pids"
if (-not (Test-Path $pidFile)) {
    Write-Host "DropShop is not running (nothing was started by start-dropshop.ps1)."
    exit 0
}
# Each recorded process starts the real server as a child (the venv's python.exe is a
# small launcher), so stop the whole tree of each one.
foreach ($id in (Get-Content $pidFile) -split " ") {
    if ($id -match '^\d+$') { & taskkill.exe /PID $id /T /F 2>&1 | Out-Null }
}
Remove-Item $pidFile
Write-Host "DropShop stopped."
