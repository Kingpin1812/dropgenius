# Export the certificates Windows trusts into a PEM bundle for Docker services.
# Why: antivirus "HTTPS scanning" (e.g. AVG Web/Mail Shield) re-signs secure traffic with
# its own root certificate, which Windows trusts but Linux containers do not. Containers
# that use this bundle trust exactly what Windows trusts; certificate checking stays ON.
# Usage (project folder):  powershell -ExecutionPolicy Bypass -File scripts\export-ca-bundle.ps1
# Re-run it if your antivirus or Windows certificates change.

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
$outDir = Join-Path $repoRoot "infra\certs"
New-Item -ItemType Directory -Force -Path $outDir | Out-Null
$outFile = Join-Path $outDir "ca-bundle.pem"

$certs = @(Get-ChildItem Cert:\LocalMachine\Root) + @(Get-ChildItem Cert:\CurrentUser\Root)
$seen = @{}
$sb = New-Object System.Text.StringBuilder
foreach ($c in $certs) {
    if ($seen.ContainsKey($c.Thumbprint)) { continue }
    $seen[$c.Thumbprint] = $true
    $b64 = [Convert]::ToBase64String($c.RawData, [Base64FormattingOptions]::InsertLineBreaks)
    [void]$sb.AppendLine("# " + $c.Subject)
    [void]$sb.AppendLine("-----BEGIN CERTIFICATE-----")
    [void]$sb.AppendLine($b64)
    [void]$sb.AppendLine("-----END CERTIFICATE-----")
}
# Linux tools expect LF line endings and no BOM.
[IO.File]::WriteAllText($outFile, ($sb.ToString() -replace "`r`n", "`n"), (New-Object System.Text.UTF8Encoding($false)))
Write-Host "Wrote $($seen.Count) trusted root certificates to $outFile"
