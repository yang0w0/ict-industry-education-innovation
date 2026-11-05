# M16: behaviour checks for the actual P1 test helpers with simulated HTTP.
$ErrorActionPreference = 'Stop'
$scriptPath = Join-Path $PSScriptRoot 'p1-routing.ps1'
$tokens = $null; $parseErrors = $null
$ast = [System.Management.Automation.Language.Parser]::ParseFile($scriptPath, [ref]$tokens, [ref]$parseErrors)
if ($parseErrors.Count -ne 0) { throw 'Unable to parse P1 routing script' }
foreach ($name in @('Get-HeaderValue', 'Send-Batch', 'Set-Admin')) {
    $definition = $ast.FindAll({ param($node) $node -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -eq $name }, $true) | Select-Object -First 1
    if ($null -eq $definition) { throw "Missing helper $name" }
    . ([scriptblock]::Create($definition.Extent.Text))
}
$Base = 'http://127.0.0.1:1'; $Key = 'test-only'; $Model = 'test'
$script:scenario = 'ok'; $script:lastHeaders = $null
function Invoke-WebRequest {
    param($Uri, $Method, $Headers, $ContentType, $Body, $TimeoutSec)
    $script:lastHeaders = $Headers
    if ($script:scenario -eq 'transport') { throw 'simulated transport failure' }
    $id = if ($script:scenario -eq 'missing') { $null } else { 'mock-a' }
    $cache = if ($script:scenario -eq 'hit') { 'HIT' } else { 'BYPASS' }
    $status = if ($script:scenario -eq 'bad-status') { 503 } else { 200 }
    return [pscustomobject]@{ StatusCode = $status; Headers = @{ 'X-Backend-Id' = $id; 'X-Cache-Status' = $cache } }
}
function Invoke-RestMethod {
    param($Uri, $Method, $TimeoutSec)
    if ($script:adminScenario -eq 'failure') { throw 'simulated admin failure' }
    return [pscustomobject]@{ base_latency_ms = 999 }
}
function Assert-Rejected([scriptblock]$action, [string]$message) {
    $rejected = $false
    try { & $action | Out-Null } catch { $rejected = $true }
    if (-not $rejected) { throw $message }
}
foreach ($scenario in @('missing', 'hit', 'bad-status', 'transport')) {
    $script:scenario = $scenario
    Assert-Rejected { Send-Batch 1 'self-test' } "P1 must reject $scenario"
}
$script:scenario = 'ok'
$batch = Send-Batch 1 'self-test'
if ($batch.total -ne 1 -or $batch.dist['mock-a'] -ne 1) { throw 'A real backend result must be counted' }
if ($script:lastHeaders['X-Cache-Control'] -ne 'no-cache') { throw 'P1 must explicitly bypass cached responses' }
$script:adminScenario = 'failure'
Assert-Rejected { Set-Admin 9001 'baseLatencyMs=120' } 'Admin failures must not be ignored'
$script:adminScenario = 'wrong-value'
Assert-Rejected { Set-Admin 9001 'baseLatencyMs=120' } 'Admin responses must confirm the requested latency'
Write-Host 'P1 routing helper self-test passed'
