# Run all local quality gates: lint, format check, type check, unit tests.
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
    @{ Name = "pytest";       Args = @("-m", "pytest", "-q", "-rs") }
)

foreach ($step in $steps) {
    Write-Host "==> $($step.Name)" -ForegroundColor Cyan
    & $py @($step.Args)
    if ($LASTEXITCODE -ne 0) {
        Write-Host "FAILED: $($step.Name)" -ForegroundColor Red
        exit 1
    }
}
Write-Host "All checks passed." -ForegroundColor Green
