# Start DropShop (your own shop): the API on http://127.0.0.1:8020 and the website on
# http://127.0.0.1:3100. Run from the project folder in PowerShell:
#   powershell -ExecutionPolicy Bypass -File scripts\start-dropshop.ps1
# Stop it again with scripts\stop-dropshop.ps1 (it stops only what this script started).
# Needs: Docker running (docker compose --profile core up -d), shop\api\.venv, and
# `npm ci` once in shop\web. Add -SkipBuild to reuse the last website build.
param([switch]$SkipBuild)

$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
$api = Join-Path $repo "shop\api"
$web = Join-Path $repo "shop\web"
$py = Join-Path $api ".venv\Scripts\python.exe"
$pidFile = Join-Path $repo "shop\.dropshop-pids"
$logs = Join-Path $repo "shop\logs"

foreach ($port in 8020, 3100) {
    if (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue) {
        Write-Host "Port $port is already in use. Is DropShop already running? (scripts\stop-dropshop.ps1)" -ForegroundColor Red
        exit 1
    }
}
New-Item -ItemType Directory -Force $logs | Out-Null

Push-Location $api
try {
    & $py -m dropshop.cli create-db
    if ($LASTEXITCODE -ne 0) { throw "Could not reach PostgreSQL. Start Docker first." }
    & $py -m alembic upgrade head
    if ($LASTEXITCODE -ne 0) { throw "Database upgrade failed" }
} finally { Pop-Location }

if (-not $SkipBuild) {
    Push-Location $web
    try {
        $env:NODE_OPTIONS = "--use-system-ca"; $env:NEXT_TELEMETRY_DISABLED = "1"
        & npm run --silent build
        if ($LASTEXITCODE -ne 0) { throw "Website build failed" }
    } finally { Pop-Location }
}

$apiProc = Start-Process -FilePath $py -WorkingDirectory $api -PassThru -WindowStyle Hidden `
    -ArgumentList "-m", "uvicorn", "dropshop.main:create_app", "--factory", "--host", "127.0.0.1", "--port", "8020" `
    -RedirectStandardOutput (Join-Path $logs "api.out.log") -RedirectStandardError (Join-Path $logs "api.err.log")
$env:DROPSHOP_API_URL = "http://127.0.0.1:8020"; $env:NEXT_TELEMETRY_DISABLED = "1"
$webProc = Start-Process -FilePath "node" -WorkingDirectory $web -PassThru -WindowStyle Hidden `
    -ArgumentList "node_modules/next/dist/bin/next", "start", "-H", "127.0.0.1", "-p", "3100" `
    -RedirectStandardOutput (Join-Path $logs "web.out.log") -RedirectStandardError (Join-Path $logs "web.err.log")
# Each line: process id and its start time. The stop script stops a process only if both
# still match, so a leftover file (after a reboot) can never stop an unrelated program.
@($apiProc, $webProc) | ForEach-Object { "$($_.Id) $($_.StartTime.ToUniversalTime().Ticks)" } |
    Set-Content -Encoding ascii $pidFile

$deadline = (Get-Date).AddSeconds(60)
$up = $false
while ((Get-Date) -lt $deadline -and -not $up) {
    try {
        Invoke-WebRequest "http://127.0.0.1:8020/health" -UseBasicParsing -TimeoutSec 3 | Out-Null
        Invoke-WebRequest "http://127.0.0.1:3100/" -UseBasicParsing -TimeoutSec 5 | Out-Null
        $up = $true
    } catch { Start-Sleep -Milliseconds 700 }
}
if (-not $up) {
    Write-Host "DropShop did not start in time. See shop\logs\." -ForegroundColor Red
    exit 1
}
Write-Host "DropShop API  http://127.0.0.1:8020" -ForegroundColor Green
Write-Host "DropShop      http://127.0.0.1:3100   (admin: http://127.0.0.1:3100/admin)" -ForegroundColor Green
