# Back up the DropGenius and DropShop databases (Phase 11b).
#
# Run from the project folder (Docker Desktop running):
#   powershell -ExecutionPolicy Bypass -File scripts\backup.ps1
#
# Each run writes backups\<database>-<UTC time>.dump (pg_dump custom format) and keeps the
# newest -Keep files per database. Credentials come from .env and are never printed.
# The dumps hold customer orders and password hashes: keep copies encrypted (see the runbook).
param(
    [ValidateRange(1, 365)][int]$Keep = 14,
    [string]$Container = "aidropshippingagent-postgres-1"
)
$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
$folder = Join-Path $repo "backups"

function Read-EnvValue([string]$name, [string]$default) {
    $file = Join-Path $repo ".env"
    if (Test-Path $file) {
        foreach ($line in Get-Content $file) {
            if ($line -match "^\s*$name\s*=\s*(.*)$") { return $Matches[1].Trim().Trim('"').Trim("'") }
        }
    }
    return $default
}

function Invoke-Docker([string[]]$arguments) {
    & docker @arguments
    if ($LASTEXITCODE -ne 0) { throw "docker $($arguments[0]) failed (exit $LASTEXITCODE)" }
}

$user = Read-EnvValue "POSTGRES_USER" "dropgenius"
$databases = @((Read-EnvValue "POSTGRES_DB" "dropgenius"), (Read-EnvValue "DROPSHOP_DB_NAME" "dropshop"))
New-Item -ItemType Directory -Force $folder | Out-Null
$stamp = (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssZ")

foreach ($db in $databases) {
    $name = "$db-$stamp.dump"
    $inside = "/tmp/$name"
    # Dump inside the container, then copy the file out: piping binary data through
    # PowerShell 5.1 would corrupt it.
    $target = Join-Path $folder $name
    try {
        Invoke-Docker @("exec", $Container, "pg_dump", "-U", $user, "-Fc", "-f", $inside, $db)
        Invoke-Docker @("cp", "${Container}:$inside", $target)
    }
    catch {
        # A half-written file must never look like a backup.
        if (Test-Path $target) { Remove-Item $target }
        throw
    }
    finally {
        try { & docker exec $Container rm -f $inside 2>$null | Out-Null } catch { }
    }
    $size = (Get-Item (Join-Path $folder $name)).Length
    Write-Output ("Backed up {0} -> backups\{1} ({2:N0} KB)" -f $db, $name, ($size / 1KB))

    $old = @(Get-ChildItem $folder -Filter "$db-*.dump" | Sort-Object Name -Descending | Select-Object -Skip $Keep)
    foreach ($file in $old) {
        Remove-Item $file.FullName
        Write-Output "Removed old backup backups\$($file.Name)"
    }
}
Write-Output "Done. Check it can be restored: powershell -ExecutionPolicy Bypass -File scripts\restore-check.ps1"
