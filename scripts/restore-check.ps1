# Prove the newest backups can be restored (Phase 11b). Never touches the real databases.
#
# Run from the project folder (Docker Desktop running), after scripts\backup.ps1:
#   powershell -ExecutionPolicy Bypass -File scripts\restore-check.ps1
#
# For each database: restore its newest dump into <database>_restore_check, compare the row
# count of every table with the live database, then drop the scratch database.
# Exit code 0 = every table restored with the same number of rows.
# (Counts can differ when the app wrote data after the backup: the script says which.)
param([string]$Container = "aidropshippingagent-postgres-1")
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

function Invoke-Psql([string]$db, [string]$sql) {
    $out = & docker exec $Container psql -U $user -d $db -tAc $sql
    if ($LASTEXITCODE -ne 0) { throw "psql failed on $db" }
    return $out
}

function Get-Counts([string]$db) {
    $tables = @(Invoke-Psql $db "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public' AND table_type = 'BASE TABLE' ORDER BY 1")
    $counts = [ordered]@{}
    foreach ($t in $tables) {
        if ($t) { $counts[$t] = [int](Invoke-Psql $db "SELECT count(*) FROM public.""$t""") }
    }
    return $counts
}

function Remove-Scratch([string]$name) {
    # dropdb prints a NOTICE on stderr when there is nothing to drop; in PowerShell 5.1 that
    # would stop the script under "Stop", so this one call continues and discards it.
    $ErrorActionPreference = "Continue"
    & docker exec $Container dropdb -U $user --if-exists $name 2>$null | Out-Null
}

$user = Read-EnvValue "POSTGRES_USER" "dropgenius"
$databases = @((Read-EnvValue "POSTGRES_DB" "dropgenius"), (Read-EnvValue "DROPSHOP_DB_NAME" "dropshop"))
$failed = 0
foreach ($db in $databases) {
    $dump = Get-ChildItem $folder -Filter "$db-*.dump" -ErrorAction SilentlyContinue | Sort-Object Name -Descending | Select-Object -First 1
    if (-not $dump) { Write-Output "No backup of $db in backups\ (run scripts\backup.ps1 first)"; $failed++; continue }
    $scratch = "${db}_restore_check"
    $inside = "/tmp/$($dump.Name)"
    Write-Output "--- $db from backups\$($dump.Name) into $scratch"
    Remove-Scratch $scratch
    & docker exec $Container createdb -U $user $scratch
    if ($LASTEXITCODE -ne 0) { throw "createdb failed" }
    try {
        & docker cp $dump.FullName "${Container}:$inside"
        & docker exec $Container pg_restore -U $user -d $scratch --no-owner --exit-on-error $inside
        if ($LASTEXITCODE -ne 0) { throw "pg_restore failed" }
        $live, $restored = (Get-Counts $db), (Get-Counts $scratch)
        $diff = 0
        foreach ($t in $live.Keys) {
            $r = if ($restored.Contains($t)) { $restored[$t] } else { "missing" }
            $mark = if ("$r" -eq "$($live[$t])") { "ok" } else { $diff++; "DIFFERS" }
            Write-Output ("  {0,-28} live {1,7}  restored {2,7}  {3}" -f $t, $live[$t], $r, $mark)
        }
        if ($diff) { Write-Output "  $diff table(s) differ: data changed since the backup, or the restore is incomplete."; $failed++ }
        else { Write-Output "  All $($live.Count) tables restored with the same row counts." }
    }
    finally {
        & docker exec $Container rm -f $inside | Out-Null
        Remove-Scratch $scratch
    }
}
if ($failed) { Write-Output "Restore check: PROBLEMS ($failed)"; exit 1 }
Write-Output "Restore check: OK"
