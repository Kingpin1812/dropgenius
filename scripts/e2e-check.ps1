# End-to-end check (Phase 11b): the whole journey across DropGenius and DropShop on this PC.
#
#   powershell -ExecutionPolicy Bypass -File scripts\e2e-check.ps1
#   powershell -ExecutionPolicy Bypass -File scripts\e2e-check.ps1 -SkipMarketing -SkipBackup
#
# product -> supplier offer -> pricing -> validation (approved) -> listing sent to DropShop (approved)
# -> published by the shop admin -> an order placed and paid -> synced back -> analytics revenue
# -> AI marketing drafts (when Ollama runs) -> backup and restore check.
#
# It uses your LOCAL dev databases and leaves clearly named test records behind (SKU "E2E-<time>",
# users "e2e-<time>@example.org"), the same way the earlier phase checks did. Nothing leaves this PC.
# DropGenius runs on port 8010 with shop writes switched on for this process only; your .env is not
# changed. Passwords and the DropShop key are random, live only in memory, and are never printed.
# The DropShop key is revoked at the end. Exit code: 0 = every check passed, 1 = a check failed.
param(
    [string]$Repo = (Split-Path -Parent $PSScriptRoot),
    [switch]$SkipMarketing,
    [switch]$SkipBackup
)
$ErrorActionPreference = "Stop"
$scripts = $PSScriptRoot
$dg = "http://127.0.0.1:8010"; $shop = "http://127.0.0.1:8020"
$json = "application/json; charset=utf-8"
$stamp = Get-Date -Format yyyyMMddHHmmss
$logs = Join-Path $env:TEMP "dropgenius-e2e-$stamp"
New-Item -ItemType Directory -Force $logs | Out-Null
$script:failed = 0
$results = New-Object System.Collections.Generic.List[string]

function Note($text) { $results.Add($text); Write-Output $text }
function Check([string]$name, [bool]$ok, [string]$detail = "") {
    if (-not $ok) { $script:failed++ }
    Note ("{0}  {1}{2}" -f ($(if ($ok) { "PASS" } else { "FAIL" })), $name, $(if ($detail) { " ($detail)" } else { "" }))
}
function New-Secret { $b = New-Object byte[] 24; [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($b); [Convert]::ToBase64String($b) }
function Wait-Http($url, $seconds) {
    $deadline = (Get-Date).AddSeconds($seconds)
    while ((Get-Date) -lt $deadline) {
        try { Invoke-WebRequest $url -UseBasicParsing -TimeoutSec 3 | Out-Null; return $true } catch { Start-Sleep -Milliseconds 700 }
    }
    return $false
}
function Get-ErrorDetail($err) {
    $text = $err.ErrorDetails.Message
    if ($text) { try { return ($text | ConvertFrom-Json).detail } catch { return $text } }
    return $null
}
function Wait-Run($id, $headers, $states) {
    $deadline = (Get-Date).AddSeconds(120)
    do { Start-Sleep -Seconds 2; $r = Invoke-RestMethod "$dg/api/v1/workflows/$id" -Headers $headers }
    while ($r.status -in $states -and (Get-Date) -lt $deadline)
    return $r
}
function Approve($approvalId, $headers, $reason) {
    $ap = Invoke-RestMethod "$dg/api/v1/approvals/$approvalId" -Headers $headers
    $body = @{ decision = "approve"; reason = $reason; payload_hash = $ap.payload_hash } | ConvertTo-Json
    Invoke-RestMethod "$dg/api/v1/approvals/$approvalId/decision" -Method Post -ContentType $json -Headers $headers -Body $body | Out-Null
    return $ap
}

foreach ($port in 8010, 8020, 3100) {
    if (@(Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue).Count -gt 0) {
        Write-Output "Port $port is already in use. Stop whatever runs there first (this script never stops other programs)."
        exit 1
    }
}

$sku = "E2E-$stamp"
$name = "E2E neck fan $stamp"
$env:E2E_SHOP_EMAIL = "e2e-$stamp@example.org"; $env:E2E_SHOP_PW = New-Secret
$env:E2E_DG_EMAIL = "e2e-$stamp@example.org"; $env:E2E_DG_PW = New-Secret
$dgProc = $null; $SH = $null; $keyId = $null
$started = Get-Date
try {
    # --- DropShop: start it, a temporary admin, and a read-and-write key for DropGenius ---
    $starter = Start-Process powershell -ArgumentList "-ExecutionPolicy", "Bypass", "-File", "`"$Repo\scripts\start-dropshop.ps1`"" -NoNewWindow -PassThru -RedirectStandardOutput "$logs\shop-start.log" -RedirectStandardError "$logs\shop-start.err.log"
    $starter.WaitForExit()
    Check "DropShop starts" (Wait-Http "$shop/ready" 60)
    Push-Location "$Repo\shop\api"
    & .\.venv\Scripts\python.exe -c "import os; from dropshop.cli import run_create_admin; from dropshop.config import get_settings; from dropshop.db import make_engine, make_session_factory; db = make_session_factory(make_engine(get_settings().database_url))(); raise SystemExit(run_create_admin(db, os.environ['E2E_SHOP_EMAIL'], os.environ['E2E_SHOP_PW'], os.environ['E2E_SHOP_PW']))" | Out-Null
    Pop-Location
    $login = @{ email = $env:E2E_SHOP_EMAIL; password = $env:E2E_SHOP_PW } | ConvertTo-Json
    $SH = @{ Authorization = "Bearer " + (Invoke-RestMethod "$shop/api/v1/admin/login" -Method Post -ContentType $json -Body $login).token }
    $key = Invoke-RestMethod "$shop/api/v1/admin/api-keys" -Method Post -ContentType $json -Headers $SH -Body (@{ name = "E2E check $stamp"; scope = "read_write" } | ConvertTo-Json)
    $keyId = $key.id
    $env:DROPSHOP_API_KEY = $key.key

    # --- DropGenius on 8010 with shop writes on (this process only) ---
    Push-Location "$Repo\backend"
    & .\.venv\Scripts\python.exe -c "import os; from app.cli import run_create_admin; from app.core.config import get_settings; from app.db.session import make_engine, make_session_factory; db = make_session_factory(make_engine(get_settings().database_url.get_secret_value()))(); raise SystemExit(run_create_admin(db, os.environ['E2E_DG_EMAIL'], os.environ['E2E_DG_PW'], os.environ['E2E_DG_PW']))" | Out-Null
    Pop-Location
    $env:EXTERNAL_WRITES_ENABLED = "true"; $env:DRY_RUN = "false"
    $dgProc = Start-Process -FilePath "$Repo\backend\.venv\Scripts\python.exe" -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8010" -WorkingDirectory "$Repo\backend" -PassThru -WindowStyle Hidden -RedirectStandardOutput "$logs\dropgenius.out.log" -RedirectStandardError "$logs\dropgenius.err.log"
    $env:EXTERNAL_WRITES_ENABLED = $null; $env:DRY_RUN = $null
    Check "DropGenius starts" (Wait-Http "$dg/health" 120)
    $login = @{ email = $env:E2E_DG_EMAIL; password = $env:E2E_DG_PW } | ConvertTo-Json
    $H = @{ Authorization = "Bearer " + (Invoke-RestMethod "$dg/api/v1/auth/login" -Method Post -ContentType $json -Body $login).access_token }
    $st = Invoke-RestMethod "$dg/api/v1/store/status" -Headers $H
    Check "DropGenius reaches DropShop with write access" ($st.reachable -and $st.writes -eq "live") "reachable=$($st.reachable) writes=$($st.writes)"

    # --- 1-2. Product, verified supplier offer, pricing, validation with approval ---
    $prod = Invoke-RestMethod "$dg/api/v1/products" -Method Post -ContentType $json -Headers $H -Body (@{ name = $name } | ConvertTo-Json)
    $quoted = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
    $offerBody = @{ supplier = @{ name = "E2E Supplier $stamp" }; product_match = "USB neck fan"; unit_price = "250.00"; shipping_cost = "60.00"; currency = "INR"; quoted_at = $quoted } | ConvertTo-Json
    $offer = Invoke-RestMethod "$dg/api/v1/products/$($prod.id)/offers" -Method Post -ContentType $json -Headers $H -Body $offerBody
    Invoke-RestMethod "$dg/api/v1/offers/$($offer.id)/prefer" -Method Post -Headers $H | Out-Null
    Invoke-RestMethod "$dg/api/v1/suppliers/$($offer.supplier.id)/verification" -Method Post -ContentType $json -Headers $H -Body (@{ status = "verified"; reason = "E2E check: test supplier" } | ConvertTo-Json) | Out-Null
    $pricing = @{ currency = "INR"; price_includes_tax = $true; tax_rate = "0.18"; duty_rate = "0.10"; return_rate = "0.05"; payment_fee_rate = "0.02"; payment_fee_fixed = "3.00"; store_fee_rate = "0.01"; packaging_cost = "15.00"; fulfillment_cost = "20.00"; ad_cost_per_order = "150.00"; target_margin = "0.15" } | ConvertTo-Json
    Invoke-RestMethod "$dg/api/v1/pricing/assumptions" -Method Put -ContentType $json -Headers $H -Body $pricing | Out-Null
    $run = Invoke-RestMethod "$dg/api/v1/workflows/product-pipeline" -Method Post -ContentType $json -Headers $H -Body (@{ product_id = $prod.id; selling_price = "999.00" } | ConvertTo-Json)
    $run = Wait-Run $run.id $H @("running")
    Check "Validation waits for approval" ($run.status -eq "waiting_approval") "status=$($run.status)"
    Approve $run.approval_id $H "E2E check: numbers ok" | Out-Null
    $run = Wait-Run $run.id $H @("running", "waiting_approval")
    $p = Invoke-RestMethod "$dg/api/v1/products/$($prod.id)" -Headers $H
    Check "Product is ready for listing after approval" ([bool]$p.ready_for_listing_at) "outcome=$($run.outcome)"

    # --- 3. Listing sent to DropShop, only after approval; arrives as a draft ---
    $draft = @{ sku = $sku; title = $name; description = "Quiet USB neck fan (E2E test product)"; price = "999.00"; stock = 20; image_url = $null } | ConvertTo-Json
    Invoke-RestMethod "$dg/api/v1/products/$($prod.id)/listing" -Method Put -ContentType $json -Headers $H -Body $draft | Out-Null
    $pub = Invoke-RestMethod "$dg/api/v1/products/$($prod.id)/listing/publish" -Method Post -Headers $H
    $pub = Wait-Run $pub.id $H @("running")
    $before = @(Invoke-RestMethod "$shop/api/v1/integration/products?sku=$sku" -Headers @{ Authorization = "Bearer $env:DROPSHOP_API_KEY" } | ForEach-Object { $_ })
    Check "Nothing is sent before approval" ($pub.status -eq "waiting_approval" -and $before.Count -eq 0) "status=$($pub.status) in shop=$($before.Count)"
    Approve $pub.approval_id $H "E2E check: send the listing" | Out-Null
    $pub = Wait-Run $pub.id $H @("running", "waiting_approval")
    $listing = (Invoke-RestMethod "$dg/api/v1/products/$($prod.id)/listing" -Headers $H).listing
    $inShop = @(Invoke-RestMethod "$shop/api/v1/integration/products?sku=$sku" -Headers @{ Authorization = "Bearer $env:DROPSHOP_API_KEY" } | ForEach-Object { $_ })
    Check "Listing arrives in DropShop as a draft" ($inShop.Count -eq 1 -and $inShop[0].status -eq "draft" -and $inShop[0].price -eq "999.00") "outcome=$($pub.outcome) listing=$($listing.status) count=$($inShop.Count) status=$($inShop[0].status)"

    # --- 4. The shop admin publishes it ---
    $sp = Invoke-RestMethod "$shop/api/v1/admin/products/$($inShop[0].id)" -Headers $SH
    $edit = @{ sku = $sp.sku; name = $sp.name; description = $sp.description; price = $sp.price; stock = $sp.stock; status = "published"; image_url = $sp.image_url; version = $sp.version } | ConvertTo-Json
    $sp = Invoke-RestMethod "$shop/api/v1/admin/products/$($sp.id)" -Method Put -ContentType $json -Headers $SH -Body $edit
    Check "Shop admin publishes the product" ($sp.status -eq "published")

    # --- 5. A shopper orders 2 and pays (test mode) ---
    $customer = @{ name = "E2E Buyer"; email = "buyer-$stamp@example.org"; address_line = "1 Test Street"; city = "Pune"; postal_code = "411001"; country = "IN" }
    $order = Invoke-RestMethod "$shop/api/v1/store/orders" -Method Post -ContentType $json -Body (@{ items = @(@{ product_id = $sp.id; quantity = 2 }); customer = $customer } | ConvertTo-Json -Depth 4)
    $paid = Invoke-RestMethod "$shop/api/v1/store/orders/$($order.order.id)/pay" -Method Post -Headers @{ "X-Order-Token" = $order.token }
    Check "Order is placed and paid" ($paid.status -eq "paid" -and $paid.total -eq "1998.00") "status=$($paid.status) total=$($paid.total)"

    # --- 6. Sync into DropGenius; analytics shows the revenue ---
    $sync = Invoke-RestMethod "$dg/api/v1/analytics/sync" -Method Post -Headers $H
    Check "Orders sync into DropGenius" ($sync.complete -and ($sync.created + $sync.updated + $sync.unchanged) -ge 1) "fetched=$($sync.fetched) created=$($sync.created)"
    $sum = Invoke-RestMethod "$dg/api/v1/analytics/summary?days=7" -Headers $H
    $row = $sum.summary.products | Where-Object { $_.sku -eq $sku }
    Check "Analytics revenue matches the order (2 x 999.00)" ($row -and $row.revenue -eq "1998.00" -and [int]$row.units -eq 2) "revenue=$($row.revenue) units=$($row.units)"
    $raw = (Invoke-WebRequest "$shop/api/v1/integration/orders?limit=200" -UseBasicParsing -Headers @{ Authorization = "Bearer $env:DROPSHOP_API_KEY" }).Content
    Check "No buyer personal data in the orders DropGenius reads" (-not ($raw.Contains("buyer-$stamp") -or $raw.Contains("E2E Buyer") -or $raw.Contains("1 Test Street")))

    # --- 7. Marketing drafts with the local AI model (optional) ---
    $ollama = $false
    try { Invoke-WebRequest "http://127.0.0.1:11434/api/tags" -UseBasicParsing -TimeoutSec 3 | Out-Null; $ollama = $true } catch { }
    if ($SkipMarketing -or -not $ollama) {
        Note ("SKIP  Marketing drafts (" + $(if ($SkipMarketing) { "-SkipMarketing" } else { "Ollama is not running" }) + ")")
    }
    else {
        $gen = Invoke-RestMethod "$dg/api/v1/products/$($prod.id)/marketing/generate" -Method Post -ContentType $json -Headers $H -TimeoutSec 900 -Body (@{ channels = @("product_copy"); key_facts = @("USB powered") } | ConvertTo-Json)
        $d = $gen.drafts.product_copy
        Check "Marketing draft is written and checked (never posted)" ($null -ne $d -and $d.rules_version) "blocked=$($d.blocked) findings=$(@($d.findings).Count) failed=$(@($gen.failed.PSObject.Properties).Count)"
    }

    # --- 8. Backup and restore check ---
    if ($SkipBackup) { Note "SKIP  Backup and restore check (-SkipBackup)" }
    else {
        & powershell -ExecutionPolicy Bypass -File "$scripts\backup.ps1" *> "$logs\backup.log"
        Check "Backup" ($LASTEXITCODE -eq 0) "log: $logs\backup.log"
        & powershell -ExecutionPolicy Bypass -File "$scripts\restore-check.ps1" *> "$logs\restore-check.log"
        Check "Restore check (row counts match)" ($LASTEXITCODE -eq 0) "log: $logs\restore-check.log"
    }
}
catch {
    Check "Journey finished without an error" $false ($_.Exception.Message + " | " + (Get-ErrorDetail $_))
}
finally {
    if ($SH -and $keyId) {
        try { Invoke-RestMethod "$shop/api/v1/admin/api-keys/$keyId" -Method Delete -Headers $SH | Out-Null; Note "info  temporary DropShop key revoked" }
        catch { Note "WARN  could not revoke the temporary DropShop key: revoke 'E2E check $stamp' in DropShop admin" }
    }
    # Each clean-up step runs even if the one before it fails ("process not found" on stderr
    # would otherwise stop the script under -ErrorAction Stop in PowerShell 5.1).
    $ErrorActionPreference = "Continue"
    if ($dgProc) { try { & taskkill.exe /PID $dgProc.Id /T /F 2>$null | Out-Null } catch { } }
    try { & powershell -ExecutionPolicy Bypass -File "$Repo\scripts\stop-dropshop.ps1" *> $null } catch { }
    $secret = $env:DROPSHOP_API_KEY
    $env:E2E_SHOP_PW = $null; $env:E2E_DG_PW = $null; $env:DROPSHOP_API_KEY = $null
    Start-Sleep -Seconds 1
    $left = @(Get-NetTCPConnection -LocalPort 8010, 8020, 3100 -State Listen -ErrorAction SilentlyContinue).Count
    Check "Servers stopped" ($left -eq 0) "still listening: $left"
    $errors = @(Get-Content "$logs\dropgenius.err.log" -ErrorAction SilentlyContinue | Where-Object { $_ -match "Traceback|\bERROR\b" })
    Check "No server errors in the DropGenius log" ($errors.Count -eq 0) "$($errors.Count) lines"
    # This run's logs and DropShop's own logs must never contain the key itself.
    $logFiles = @(Get-ChildItem $logs -File) + @(Get-ChildItem "$Repo\shop\logs" -File -Filter *.log -ErrorAction SilentlyContinue)
    $leak = 0
    if ($secret) { $leak = @($logFiles | Get-Content -ErrorAction SilentlyContinue | Where-Object { $_.Contains($secret) }).Count }
    $secret = $null
    Check "No DropShop key in any log (this run's and DropShop's)" ($leak -eq 0)
    Note ("Done in {0:N0} s. {1} failed. Logs: {2}" -f ((Get-Date) - $started).TotalSeconds, $script:failed, $logs)
}
if ($script:failed -gt 0) { exit 1 } else { exit 0 }
