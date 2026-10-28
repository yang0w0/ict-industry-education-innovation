param(
    [int]$Rps = 200,
    [int]$Seconds = 30,
    [int]$Port = 23880,
    [ValidateSet('both','exact','semantic')][string]$Workload = 'both',
    [string]$Go = $env:MAAS_GATEWAY_GO_BIN,
    [string]$Python = $env:MAAS_GATEWAY_PYTHON_BIN,
    [string]$L3Tools = '',
    [string]$BinariesDir = '',
    [int]$ModelThreads = 12,
    [int]$L3Concurrency = 2,
    [int]$QueryBudgetMs = 75,
    [ValidateRange(0,64)][int]$VectorSearchConcurrency,
    [ValidateRange(512,16384)][int]$ReplayConcurrency = 4096,
    [ValidateRange(1,64)][int]$QdrantSearchThreads = 8,
    [ValidateRange(1,1024)][int]$RoutingConcurrency = 64,
    [ValidateRange(0,3600000)][int]$IndexRefreshMs = 120000,
    [string]$TuningProfile = '',
    [switch]$NoBrowser,
    [switch]$NoAutoRun
)
$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../..')).Path
$showcase = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'showcase.json') -Raw | ConvertFrom-Json
if (-not $PSBoundParameters.ContainsKey('Rps')) { $Rps = $showcase.rps }
if (-not $PSBoundParameters.ContainsKey('Seconds')) { $Seconds = $showcase.seconds }
if (-not $PSBoundParameters.ContainsKey('Workload')) { $Workload = $showcase.workload }
if (-not $PSBoundParameters.ContainsKey('VectorSearchConcurrency')) { $VectorSearchConcurrency = $showcase.vector_search_concurrency }
if (-not $PSBoundParameters.ContainsKey('ReplayConcurrency')) { $ReplayConcurrency = $showcase.replay_concurrency }
if (-not $PSBoundParameters.ContainsKey('QueryBudgetMs') -and $showcase.query_budget_ms) { $QueryBudgetMs = $showcase.query_budget_ms }
if (-not $PSBoundParameters.ContainsKey('QdrantSearchThreads') -and $showcase.qdrant_search_threads) { $QdrantSearchThreads = $showcase.qdrant_search_threads }
if (-not $PSBoundParameters.ContainsKey('RoutingConcurrency') -and $showcase.routing_concurrency) { $RoutingConcurrency = $showcase.routing_concurrency }
if (-not $PSBoundParameters.ContainsKey('IndexRefreshMs') -and $showcase.index_refresh_ms) { $IndexRefreshMs = $showcase.index_refresh_ms }
$candidatePorts = [System.Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners() |
    ForEach-Object { $_.Port } | Where-Object { $_ -ge $Port -and $_ -le 65000 -and ($_ - $Port) % 200 -eq 0 } |
    Sort-Object -Unique
foreach ($candidatePort in $candidatePorts) {
    $demoUrl = "http://127.0.0.1:$candidatePort"
    try { $existingDemo = Invoke-RestMethod -Uri "$demoUrl/api/state" -TimeoutSec 2 }
    catch { continue }
    # Recognize the original demo schema as well as newer explicit identity.
    if (-not ($existingDemo -and ($existingDemo.application -eq 'routecache-live-demo' -or
        ($existingDemo.variants.baseline -and $existingDemo.variants.gateway -and
         $existingDemo.variants.l3 -and $existingDemo.settings -and $existingDemo.phase)))) { continue }
    if ($existingDemo.browser_lifecycle.version -eq 1 -and $existingDemo.status -ne 'failed' -and
        $existingDemo.showcase.version -eq $showcase.version -and $existingDemo.showcase.rps -eq $showcase.rps -and
        $existingDemo.showcase.seconds -eq $showcase.seconds -and
        $existingDemo.showcase.replay_concurrency -eq $showcase.replay_concurrency -and
        $existingDemo.showcase.vector_search_concurrency -eq $showcase.vector_search_concurrency) {
        Write-Host "Demo is already running: $demoUrl"
        if (-not $NoBrowser) { Start-Process -FilePath $demoUrl }
        exit 0
    }
    Write-Host 'Restarting the outdated or failed demo with automatic port selection...'
    $null = Invoke-RestMethod -Uri "$demoUrl/api/shutdown" -Method Post -ContentType 'application/json' -Body '{}' -TimeoutSec 5
    $stopDeadline = (Get-Date).AddSeconds(60)
    do {
        Start-Sleep -Milliseconds 200
        try {
            $null = Invoke-RestMethod -Uri "$demoUrl/api/state" -TimeoutSec 2
            $stillRunning = $true
        } catch { $stillRunning = $false }
    } while ($stillRunning -and (Get-Date) -lt $stopDeadline)
    if ($stillRunning) { throw 'The previous demo has not stopped. Wait for its cleanup before restarting.' }
}
if (-not $Python) {
    $bundledPython = Join-Path $repo '../runtime/python/python.exe'
    if (Test-Path -LiteralPath $bundledPython) { $Python = (Resolve-Path -LiteralPath $bundledPython).Path }
}
if (-not $Python) {
    $cmd = Get-Command python -ErrorAction SilentlyContinue
    if ($cmd) { $Python = $cmd.Source }
    elseif (Get-Command py -ErrorAction SilentlyContinue) { $Python = (& py -3 -c 'import sys; print(sys.executable)').Trim() }
    else { throw 'Python 3.10+ is required. Set MAAS_GATEWAY_PYTHON_BIN to python.exe.' }
}
# Resolve the bundled required L3 dependencies relative to the packaged project.
if (-not $L3Tools) {
    $bundledL3 = Join-Path $repo '../runtime/l3/l3'
    if (Test-Path -LiteralPath $bundledL3) { $L3Tools = (Resolve-Path -LiteralPath $bundledL3).Path }
}
$demoArgs = @((Join-Path $PSScriptRoot 'server.py'), '--rps', "$Rps", '--seconds', "$Seconds", '--port', "$Port", '--workload', $Workload)
$demoArgs += @('--model-threads', "$ModelThreads", '--l3-concurrency', "$L3Concurrency", '--query-budget-ms', "$QueryBudgetMs")
$demoArgs += @('--vector-search-concurrency', "$VectorSearchConcurrency", '--replay-concurrency', "$ReplayConcurrency")
$demoArgs += @('--qdrant-search-threads', "$QdrantSearchThreads", '--routing-concurrency', "$RoutingConcurrency")
$demoArgs += @('--index-refresh-ms', "$IndexRefreshMs")
if (-not $BinariesDir -and (Test-Path -LiteralPath (Join-Path $repo '../runtime/bin/gateway.exe'))) { $BinariesDir = (Resolve-Path -LiteralPath (Join-Path $repo '../runtime/bin')).Path }
if ($BinariesDir) { $demoArgs += @('--binaries-dir', $BinariesDir) }
if ($TuningProfile) { $demoArgs += @('--tuning-profile', $TuningProfile) }
if ($Go) { $demoArgs += @('--go', $Go) }
if ($L3Tools) { $demoArgs += @('--l3-tools', $L3Tools) }
if ($NoBrowser) { $demoArgs += '--no-browser' }
if ($NoAutoRun) { $demoArgs += '--no-auto-run' }
$env:PYTHONIOENCODING = 'utf-8'
& $Python @demoArgs
exit $LASTEXITCODE
