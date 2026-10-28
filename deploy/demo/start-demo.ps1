[CmdletBinding()]
param([switch]$Smoke)
$ErrorActionPreference = 'Stop'
$demoRoot = $PSScriptRoot
$savedProjectRoot = $env:MAAS_GATEWAY_PROJECT_ROOT
$env:MAAS_GATEWAY_PROJECT_ROOT = $demoRoot
$demoLogs = Join-Path ([System.IO.Path]::GetTempPath()) ('routecache-demo-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $demoLogs | Out-Null
$owned = New-Object 'System.Collections.Generic.List[System.Diagnostics.Process]'
function Start-DemoNode([string]$name, [string[]]$nodeArgs) {
    $exe = Join-Path $demoRoot ($name + '.exe')
    if (-not (Test-Path -LiteralPath $exe)) { throw "Missing binary: $name.exe" }
    $proc = Start-Process -FilePath $exe -ArgumentList $nodeArgs -PassThru -WindowStyle Hidden -WorkingDirectory $demoRoot -RedirectStandardOutput (Join-Path $demoLogs ($name + '-' + $owned.Count + '.out.log')) -RedirectStandardError (Join-Path $demoLogs ($name + '-' + $owned.Count + '.err.log'))
    $owned.Add($proc)
}
function Wait-DemoUrl([string]$url) {
    for ($attempt = 0; $attempt -lt 100; $attempt++) {
        foreach ($proc in $owned) { if ($proc.HasExited) { throw "Child exited. Logs: $demoLogs" } }
        try { $null = Invoke-RestMethod -Uri $url -TimeoutSec 1; return } catch { Start-Sleep -Milliseconds 200 }
    }
    throw "Health timeout: $url. Logs: $demoLogs"
}
try {
    foreach ($port in @(18080, 19001, 19002)) {
        $listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, $port)
        try { $listener.Start() } catch { throw "Port $port is occupied; stop the conflicting service first." } finally { $listener.Stop() }
    }
    $gateway = Join-Path $demoRoot 'gateway.exe'
    & $gateway -config (Join-Path $demoRoot 'config.demo.yaml') -check-config
    if ($LASTEXITCODE -ne 0) { throw 'Demo configuration validation failed.' }
    foreach ($port in @(19001, 19002)) {
        Start-DemoNode 'mock-backend' @('-addr', "127.0.0.1:$port", '-node-id', "submission-$port", '-model-name', 'qwen2.5-14b-instruct', '-base-latency-ms', '120', '-tpot-ms', '8', '-tokens-min', '16', '-tokens-max', '16', '-queue-threshold', '16', '-max-inflight', '200')
        Wait-DemoUrl "http://127.0.0.1:$port/health"
    }
    Start-DemoNode 'gateway' @('-config', 'config.demo.yaml')
    Wait-DemoUrl 'http://127.0.0.1:18080/healthz'
    Start-Sleep -Seconds 2
    $body = @{ model = 'qwen2.5-14b-instruct'; messages = @(@{ role = 'user'; content = ('Explain caching. Demo nonce ' + [guid]::NewGuid().ToString('N')) }); temperature = 0; max_tokens = 16; stream = $false } | ConvertTo-Json -Depth 5 -Compress
    $statuses = @()
    for ($request = 0; $request -lt 2; $request++) {
        $response = Invoke-WebRequest -UseBasicParsing -Uri 'http://127.0.0.1:18080/v1/chat/completions' -Method Post -ContentType 'application/json' -Headers @{ Authorization = 'Bearer sk-dev-local-only' } -Body $body -TimeoutSec 30
        $payload = $response.Content | ConvertFrom-Json
        if (-not $payload.choices[0].message.content) { throw 'Missing response content.' }
        $status = [string]$response.Headers['X-Cache-Status']
        $statuses += $status
        Write-Host ("Request {0}: HTTP {1}, cache={2}" -f ($request + 1), $response.StatusCode, $status)
    }
    if ($statuses[0] -ne 'MISS' -or $statuses[1] -ne 'HIT') { throw ('Expected MISS then HIT; received ' + ($statuses -join ', ')) }
    $metrics = Invoke-WebRequest -UseBasicParsing -Uri 'http://127.0.0.1:18080/metrics' -TimeoutSec 5
    if ($metrics.StatusCode -ne 200) { throw 'Metrics endpoint failed.' }
    Write-Host 'PASS: health, OpenAI request, MISS/HIT and metrics. Mock only; no real model.'
    Write-Host "Logs: $demoLogs"
    if (-not $Smoke) {
        Write-Host 'Gateway: http://127.0.0.1:18080 ; API key: sk-dev-local-only (local demo only).'
        Write-Host 'Press Ctrl+C to stop this demo and its child processes.'
        while ($true) {
            Start-Sleep -Seconds 1
            foreach ($proc in $owned) { if ($proc.HasExited) { throw "Child exited. Logs: $demoLogs" } }
        }
    }
} finally {
    foreach ($proc in $owned) {
        if (-not $proc.HasExited) { Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue }
        $proc.Dispose()
    }
    $env:MAAS_GATEWAY_PROJECT_ROOT = $savedProjectRoot
}
