param([switch]$ValidateOnly)
$ErrorActionPreference = 'Stop'
$specPath = Join-Path $PSScriptRoot 'reranker-runtime16.json'
$spec = Get-Content -LiteralPath $specPath -Raw -Encoding UTF8 | ConvertFrom-Json
$launchArgs = @($spec.args | ForEach-Object { [string]$_ })
foreach ($filePath in @($spec.executable, $spec.model)) {
    if (-not (Test-Path -LiteralPath $filePath -PathType Leaf)) {
        throw "Required executable or model is missing: $filePath"
    }
}
$parallelIndex = [Array]::IndexOf($launchArgs, '-np')
$contextIndex = [Array]::IndexOf($launchArgs, '-c')
if ($parallelIndex -lt 0 -or $contextIndex -lt 0) { throw 'Missing parallel or context option' }
if ($launchArgs[$parallelIndex + 1] -ne '16' -or $launchArgs[$contextIndex + 1] -ne '4096') {
    throw 'Expected 16 slots and 4096 total context tokens'
}
$threadIndex = [Array]::IndexOf($launchArgs, '-t')
$batchThreadIndex = [Array]::IndexOf($launchArgs, '-tb')
if ($threadIndex -lt 0 -or $batchThreadIndex -lt 0) { throw 'Missing CPU thread options' }
if ($launchArgs[$threadIndex + 1] -ne '16' -or $launchArgs[$batchThreadIndex + 1] -ne '16' -or
    $spec.cpu_threads -ne 16 -or $spec.cpu_batch_threads -ne 16) {
    throw 'Expected 16 CPU threads and 16 batch threads'
}
if ($ValidateOnly) {
    Write-Output 'PASS: reranker arguments: 16 CPU threads, 16 batch threads, 16 slots, 256 tokens per slot; no service started.'
    return
}
$port = [int]$spec.port
$occupied = @(Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue)
if ($occupied.Count -gt 0) { throw "Port $port is occupied; no process was changed." }
& $spec.executable @launchArgs
if ($LASTEXITCODE -ne 0) { throw "Reranker exited with code $LASTEXITCODE" }
