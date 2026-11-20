# P1 验证真实回源流量是否随慢节点扰动而迁移。
# 先让两节点采用同一时延参数，再对基线接流量最多的节点注入延迟。
# 三个窗口发送同一组流式请求，核对完整 SSE、缓存状态和实际后端归因。
# 扰动后快速节点至少接收 14/20 次，且慢节点至少减少 6 次。恢复后的回流另作观察。

$ErrorActionPreference = 'Stop'
$Base = if ($env:GATEWAY_BASE) { $env:GATEWAY_BASE } else { 'http://127.0.0.1:8080' }
$Key = if ($env:GATEWAY_KEY) { $env:GATEWAY_KEY } else { 'sk-dev-local-only' }
$Model = 'qwen2.5-14b-instruct'
$MockPorts = @{ 'mock-a' = 9001; 'mock-b' = 9002 }
$SamplesPerWindow = 20
$MinPeerRequests = 14
$MinSlowDrop = 6

function Get-HeaderValue($headers, [string]$name) {
    if ($null -eq $headers) { return $null }
    $v = $headers[$name]
    if ($null -eq $v) { return $null }
    if ($v -is [array]) { return [string]$v[0] }
    return [string]$v
}

function Assert-CompleteStream($response, [string]$sample) {
    $payload = [string]$response.Content
    if ((Get-HeaderValue $response.Headers 'Content-Type') -notlike 'text/event-stream*' -or
        $payload -cnotmatch '(?m)^data:[ \t]*\[DONE\][ \t]*\r?\n\r?\n\s*\z') {
        throw "$sample 未收到以 [DONE] 结束的完整 SSE 响应。"
    }
    foreach ($line in ($payload -split '\r?\n')) {
        if ($line -cnotmatch '^data:[ \t]*(.+)$') { continue }
        $data = $Matches[1].Trim()
        if ($data -ceq '[DONE]') { break }
        try {
            $chunk = ConvertFrom-Json -InputObject $data
        } catch {
            throw "$sample 收到无效的 SSE JSON 数据。"
        }
        foreach ($choice in $chunk.choices) {
            if (-not [string]::IsNullOrWhiteSpace($choice.delta.content)) { return }
        }
    }
    throw "$sample 流式响应没有可见内容。"
}

function Send-Batch([int]$count, [string]$label) {
    $dist = @{ 'mock-a' = 0; 'mock-b' = 0 }
    $latencies = @()
    for ($i = 0; $i -lt $count; $i++) {
        $body = @{
            model = $Model
            messages = @(@{ role = 'user'; content = "调度验证请求 #$i" })
            temperature = 0.5
            max_tokens = 8
            stream = $true
        } | ConvertTo-Json -Depth 6 -Compress
        $sw = [System.Diagnostics.Stopwatch]::StartNew()
        $sample = "[$label] 第 $($i + 1)/$count 次"
        try {
            $r = Invoke-WebRequest -Uri "$Base/v1/chat/completions" -Method POST `
                -Headers @{ Authorization = "Bearer $Key" } -ContentType 'application/json' `
                -Body $body -TimeoutSec 60 -SkipHttpErrorCheck
        } catch {
            throw "$sample 请求失败（$($_.Exception.Message)）"
        }
        $sw.Stop()
        if ($r.StatusCode -ne 200) {
            throw "$sample 期望 HTTP 200，实际为 $($r.StatusCode)。"
        }
        $cacheStatus = Get-HeaderValue $r.Headers 'X-Cache-Status'
        $bid = Get-HeaderValue $r.Headers 'X-Backend-Id'
        if ($cacheStatus -cnotin @('BYPASS', 'DISABLED') -or $bid -cnotin $MockPorts.Keys) {
            throw "$sample 无有效回源归因（X-Cache-Status='$cacheStatus'，X-Backend-Id='$bid'），期望绕过缓存并由 mock-a 或 mock-b 处理。"
        }
        Assert-CompleteStream $r $sample
        $dist[$bid]++
        $latencies += $sw.Elapsed.TotalMilliseconds
    }
    $sorted = $latencies | Sort-Object
    $p50 = $sorted[[int]($sorted.Count * 0.5)]
    Write-Host ("  [{0}] 共 {1} 次有效回源" -f $label, $count)
    foreach ($id in ($dist.Keys | Sort-Object)) {
        $pct = [math]::Round($dist[$id] * 100.0 / $count, 1)
        Write-Host ("      {0,-10} {1,3} 次  ({2}%)" -f $id, $dist[$id], $pct)
    }
    Write-Host ("      完整流耗时 P50 ≈ {0:N0} ms" -f $p50)
    return $dist
}

function Set-Admin([string]$backendId, [int]$baseLatencyMs, [int]$tpotMs = -1) {
    $query = "baseLatencyMs=$baseLatencyMs"
    if ($tpotMs -ge 0) { $query += "&tpotMs=$tpotMs" }
    $port = $MockPorts[$backendId]
    try {
        $actual = Invoke-RestMethod -Uri "http://127.0.0.1:$port/admin/config?$query" -Method POST -TimeoutSec 10
    } catch {
        throw "$backendId 更新 $query 失败（$($_.Exception.Message)）"
    }
    if ($actual.base_latency_ms -ne $baseLatencyMs -or ($tpotMs -ge 0 -and $actual.tpot_ms -ne $tpotMs)) {
        throw "$backendId 未确认 $query 生效（base_latency_ms=$($actual.base_latency_ms)，tpot_ms=$($actual.tpot_ms)）。"
    }
}

Write-Host "`n===== P1 动态调度验证：慢节点自动降权 =====" -ForegroundColor Cyan
Write-Host "等采集器建立信号基线（健康 3s / 指标 5s，等 7s）..."
Start-Sleep -Seconds 7

Write-Host "`n[阶段 1] 基线：两节点使用相同时延参数" -ForegroundColor Yellow
Set-Admin 'mock-a' 120 8
Set-Admin 'mock-b' 120 8
Start-Sleep -Seconds 8
$baseline = Send-Batch $SamplesPerWindow '基线'
if ($baseline['mock-a'] -eq 0 -or $baseline['mock-b'] -eq 0) {
    throw '基线未在两个实例上都取得完整流式样本，无法比较已观测实例的避慢效果。'
}

$slowNode = 'mock-a'
$peerNode = 'mock-b'
if ($baseline[$peerNode] -gt $baseline[$slowNode]) {
    $slowNode = 'mock-b'
    $peerNode = 'mock-a'
}
$slowBaseline = $baseline[$slowNode]

Write-Host "`n[阶段 2] 扰动：基线接收 $slowBaseline 次请求的 $slowNode 从 120ms 调至 900ms" -ForegroundColor Yellow
try {
    Set-Admin $slowNode 900
    Write-Host "  已注入。等待采集器刷新（10s）..."
    Start-Sleep -Seconds 10
    $perturbed = Send-Batch $SamplesPerWindow "$slowNode 变慢后"
} finally {
    Set-Admin $slowNode 120
}

Write-Host "`n[阶段 3] 判定：流量是否从 $slowNode 转移到 $peerNode" -ForegroundColor Yellow
$slowPerturbed = $perturbed[$slowNode]
$peerPerturbed = $perturbed[$peerNode]
$slowDrop = $slowBaseline - $slowPerturbed
$shifted = $peerPerturbed -ge $MinPeerRequests -and $slowDrop -ge $MinSlowDrop
Write-Host ("      {0} 请求数从 {1} 变为 {2}（基线减扰动为 {3}）" -f $slowNode, $slowBaseline, $slowPerturbed, $slowDrop)
Write-Host ("      扰动后 {0} 承接 {1}/{2} 次" -f $peerNode, $peerPerturbed, $SamplesPerWindow)

$pass = 0; $fail = 0
if ($shifted) {
    Write-Host "  [PASS] 扰动后流量明显转向快速节点" -ForegroundColor Green
    $pass++
} else {
    Write-Host "  [FAIL] 要求快速节点至少承接 $MinPeerRequests/$SamplesPerWindow 次，且慢节点至少减少 $MinSlowDrop 次。" -ForegroundColor Red
    $fail++
}

Write-Host "`n[阶段 4] 恢复：$slowNode 已恢复至 120ms，观察流量回流" -ForegroundColor Yellow
Start-Sleep -Seconds 10
$recovered = Send-Batch $SamplesPerWindow "$slowNode 恢复后"
$slowRecovered = $recovered[$slowNode]
Write-Host ("      {0} 请求数：{1} -> {2}（恢复后）" -f $slowNode, $slowPerturbed, $slowRecovered)
if ($slowRecovered -gt $slowPerturbed) { Write-Host "  [PASS] 恢复后流量回流" -ForegroundColor Green; $pass++ }
else { Write-Host "  [WARN] 恢复后流量未明显回流（EWMA 需要更多样本才能收敛）" -ForegroundColor Yellow }

Write-Host "`n===== 汇总：通过 $pass 项 =====" -ForegroundColor Cyan
if ($fail -gt 0) { exit 1 }
exit 0
