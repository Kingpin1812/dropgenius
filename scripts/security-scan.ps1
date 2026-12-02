# Security scans (Phase 11b). Read-only: reports problems, changes nothing in the app.
#
# Run from the project folder:
#   powershell -ExecutionPolicy Bypass -File scripts\security-scan.ps1
#
# 1. Secret scan of the files git tracks (scripts\secret_scan.py).
# 2. Known vulnerabilities in Python packages (pip-audit) for the backend and DropShop.
# 3. Known vulnerabilities in npm packages used at run time, high and critical only
#    (npm audit) for the dashboard and the DropShop website.
# pip-audit lives in its own folder (.tools-venv, not committed), so the app's packages are
# never changed. Exit code 0 = nothing found.
# -Root points at a checkout whose virtual environments and node_modules are installed
# (default: this script's own project folder).
param([string]$Root = (Split-Path -Parent $PSScriptRoot))
$ErrorActionPreference = "Stop"
$repo = $Root
$backendPy = Join-Path $repo "backend\.venv\Scripts\python.exe"
$tools = Join-Path (Split-Path -Parent $PSScriptRoot) ".tools-venv"
$toolsPy = Join-Path $tools "Scripts\python.exe"
$env:NODE_OPTIONS = "--use-system-ca"
$problems = 0

function Step([string]$name, [scriptblock]$run) {
    Write-Output "==> $name"
    & $run
    if ($LASTEXITCODE -ne 0) { $script:problems++; Write-Output "    (findings above)" } else { Write-Output "    ok" }
}

Step "Secret scan" { & $backendPy (Join-Path $PSScriptRoot "secret_scan.py") }

if (-not (Test-Path $toolsPy)) {
    Write-Output "==> Installing pip-audit into .tools-venv (first run only)"
    & $backendPy -m venv $tools
    # The backend venv's pip installs into the tools venv (a brand-new venv's old pip can
    # fail on HTTPS-inspecting antivirus).
    # truststore: verify HTTPS with the Windows certificate store (as the backend does), never
    # by turning verification off.
    & $backendPy -m pip --python $toolsPy install --quiet "pip-audit==2.9.0" "truststore==0.10.5"
    if ($LASTEXITCODE -ne 0) { throw "Could not install pip-audit" }
}
# pip-audit, with the Windows trust store injected into Python's ssl module first.
$audit = "import sys, truststore; truststore.inject_into_ssl(); from pip_audit._cli import audit; sys.argv[0] = 'pip-audit'; audit()"
$lock = Join-Path $repo "backend\requirements-lock.txt"
Step "Python packages: backend (requirements-lock.txt)" {
    & $toolsPy -c $audit -r $lock --disable-pip --no-deps --progress-spinner off
}
$shopSite = Join-Path $repo "shop\api\.venv\Lib\site-packages"
if (Test-Path $shopSite) {
    Step "Python packages: DropShop (installed)" {
        & $toolsPy -c $audit --path $shopSite --progress-spinner off
    }
}
foreach ($app in @("frontend", "shop\web")) {
    Step "npm packages: $app (run time, high and critical)" {
        Push-Location (Join-Path $repo $app)
        try { & npm audit --omit=dev --audit-level=high } finally { Pop-Location }
    }
}
if ($problems) { Write-Output "Security scan: $problems step(s) with findings"; exit 1 }
Write-Output "Security scan: nothing found"
