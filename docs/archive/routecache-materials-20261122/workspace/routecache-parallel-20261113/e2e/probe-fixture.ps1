# Offline oracle validation of the archived P1 script; all HTTP/sleep calls are intercepted.
param([ValidateSet('a-shift','b-shift','no-shift','cache-hit')][string]$Case)
$ErrorActionPreference = 'Stop'
$global:E2EFixture = @{ count = 0; injected = @(); restored = @() }
function Start-Sleep { param([int]$Seconds) }
function Invoke-RestMethod {
    param([string]$Uri, [string]$Method, [int]$TimeoutSec)
    if ($Uri -notmatch '^http://127\.0\.0\.1:(9001|9002)/admin/config\?') { throw "Unexpected offline admin URI" }
    $port = [uri]$Uri
    if ($Uri -match 'baseLatencyMs=900') { $global:E2EFixture.injected += $port.Port }
    if ($Uri -match 'baseLatencyMs=120$') { $global:E2EFixture.restored += $port.Port }
    return @{}
}
function Invoke-WebRequest {
    param([string]$Uri, [string]$Method, [hashtable]$Headers, [string]$ContentType, [string]$Body, [int]$TimeoutSec)
    if ($Uri -notmatch '/v1/chat/completions$' -or $Headers['X-Cache-Control'] -ne 'no-cache') { throw "Unexpected offline request" }
    $i = $global:E2EFixture.count
    $global:E2EFixture.count++
    $phase = [int][math]::Floor($i / 20)
    $offset = $i % 20
    $aDominates = ($Case -eq 'a-shift')
    if ($phase -eq 1 -and $Case -ne 'no-shift') { $aDominates = -not $aDominates }
    $backend = if (($offset -lt 19) -eq $aDominates) { 'mock-a' } else { 'mock-b' }
    $status = if ($Case -eq 'cache-hit' -and $i -eq 59) { 'HIT' } else { 'BYPASS' }
    return [pscustomobject]@{ Headers = @{ 'X-Backend-Id' = $backend; 'X-Cache-Status' = $status } }
}
& (Join-Path $PSScriptRoot 'source/tests/p1-routing.ps1')
$code = $LASTEXITCODE
$expectedPort = if ($Case -eq 'a-shift') { 9001 } else { 9002 }
if ($global:E2EFixture.count -ne 60 -or $global:E2EFixture.injected.Count -ne 1 -or
    $global:E2EFixture.injected[0] -ne $expectedPort -or
    $global:E2EFixture.restored.Count -ne 1 -or $global:E2EFixture.restored[0] -ne $expectedPort) {
    throw "Offline probe did not exercise the expected target and all 60 requests"
}
Write-Output ("OFFLINE_FIXTURE case={0} requests=60 target={1} exit={2}; no network or elapsed latency measured" -f $Case,$expectedPort,$code)
exit $code
