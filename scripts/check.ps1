# Run all local quality gates: backend lint, format, types, tests; frontend lint, types, tests.
# Usage (from the repository root, PowerShell):
#   powershell -ExecutionPolicy Bypass -File scripts\check.ps1
# Integration tests need `docker compose --profile core up -d`; without it they are SKIPPED.
# Run only integration tests:
#   cd backend; .\.venv\Scripts\python.exe -m pytest -m integration

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
Set-Location (Join-Path $repoRoot "backend")
$py = ".\.venv\Scripts\python.exe"

$steps = @(
    @{ Name = "ruff lint";    Args = @("-m", "ruff", "check", ".") },
    @{ Name = "ruff format";  Args = @("-m", "ruff", "format", "--check", ".") },
    @{ Name = "mypy";         Args = @("-m", "mypy", "app") },
    # All tests. Integration tests skip (shown as SKIPPED) when Docker services are down.
    @{ Name = "pytest";       Args = @("-m", "pytest", "-q", "-rfs") }
)

foreach ($step in $steps) {
    Write-Host "==> $($step.Name)" -ForegroundColor Cyan
    & $py @($step.Args)
    if ($LASTEXITCODE -ne 0) {
        Write-Host "FAILED: $($step.Name)" -ForegroundColor Red
        exit 1
    }
}
# DropShop API (shop\api). Needs its venv once: see README "DropShop".
Set-Location (Join-Path $repoRoot "shop\api")
$py = ".\.venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
    Write-Host "FAILED: shop\api\.venv missing. See README (DropShop setup)." -ForegroundColor Red
    exit 1
}
$shopSteps = @(
    @{ Name = "shop ruff lint";   Args = @("-m", "ruff", "check", ".") },
    @{ Name = "shop ruff format"; Args = @("-m", "ruff", "format", "--check", ".") },
    @{ Name = "shop mypy";        Args = @("-m", "mypy", "dropshop") },
    @{ Name = "shop pytest";      Args = @("-m", "pytest", "-q", "-rfs") }
)
foreach ($step in $shopSteps) {
    Write-Host "==> $($step.Name)" -ForegroundColor Cyan
    & $py @($step.Args)
    if ($LASTEXITCODE -ne 0) {
        Write-Host "FAILED: $($step.Name)" -ForegroundColor Red
        exit 1
    }
}
# Frontend (dashboard). Needs `npm ci` in frontend\ once.
Set-Location (Join-Path $repoRoot "frontend")
if (-not (Test-Path "node_modules")) {
    Write-Host "FAILED: frontend dependencies missing. Run: cd frontend; npm ci" -ForegroundColor Red
    exit 1
}
foreach ($script in @("lint", "typecheck", "test")) {
    Write-Host "==> frontend $script" -ForegroundColor Cyan
    & npm run --silent $script
    if ($LASTEXITCODE -ne 0) {
        Write-Host "FAILED: frontend $script" -ForegroundColor Red
        exit 1
    }
}
# DropShop website (shop\web). Needs `npm ci` in shop\web once.
Set-Location (Join-Path $repoRoot "shop\web")
if (-not (Test-Path "node_modules")) {
    Write-Host "FAILED: shop website dependencies missing. Run: cd shop\web; npm ci" -ForegroundColor Red
    exit 1
}
foreach ($script in @("lint", "typecheck", "test")) {
    Write-Host "==> shop web $script" -ForegroundColor Cyan
    & npm run --silent $script
    if ($LASTEXITCODE -ne 0) {
        Write-Host "FAILED: shop web $script" -ForegroundColor Red
        exit 1
    }
}
Write-Host "All checks passed." -ForegroundColor Green
