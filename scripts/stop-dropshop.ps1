# Stop DropShop: only the processes scripts\start-dropshop.ps1 started.
#   powershell -ExecutionPolicy Bypass -File scripts\stop-dropshop.ps1
$repo = Split-Path -Parent $PSScriptRoot
$pidFile = Join-Path $repo "shop\.dropshop-pids"
if (-not (Test-Path $pidFile)) {
    Write-Host "DropShop is not running (nothing was started by start-dropshop.ps1)."
    exit 0
}
$stopped = 0
foreach ($line in Get-Content $pidFile) {
    if ($line -notmatch '^(\d+) (\d+)$') { continue }
    $id = [int]$Matches[1]; $ticks = [long]$Matches[2]
    $proc = Get-Process -Id $id -ErrorAction SilentlyContinue
    # Same id AND same start time: it is the process we started, not a later one that
    # happens to reuse the id (for example after a reboot).
    # (Protected system processes hide their start time: those never match.)
    if ($proc -and $proc.StartTime -and $proc.StartTime.ToUniversalTime().Ticks -eq $ticks) {
        # The venv's python.exe and node start the real server as a child: stop the tree.
        & taskkill.exe /PID $id /T /F 2>&1 | Out-Null
        $stopped += 1
    }
}
Remove-Item $pidFile
if ($stopped -gt 0) { Write-Host "DropShop stopped." } else { Write-Host "DropShop was not running (old record removed)." }
