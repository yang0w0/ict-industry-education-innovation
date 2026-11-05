# P1 动态调度验证：证明"慢节点自动降权"确实生效。
#
# 实验设计（对照实验的基本要求：只改一个变量）：
#   阶段 1 基线   : mock-a 与 mock-b 参数互换使两者接近，观察流量是否均衡
#   阶段 2 扰动   : 通过 admin 接口把 mock-a 变成慢节点（延迟 × 6）
#   阶段 3 观察   : 继续发相同请求，统计流量是否自动从 mock-a 转移到 mock-b
#   阶段 4 恢复   : 把 mock-a 恢复正常，观察流量是否自动回流
#
# 判据不是"延迟变好了"（那是压测的判据），而是**流量分布的迁移**——
# 这直接对应任务书 FR-06「决策日志可解释选中原因」与验收项「慢节点自动降权」。

$ErrorActionPreference = 'Stop'
$Base = if ($env:GATEWAY_BASE) { $env:GATEWAY_BASE } else { 'http://127.0.0.1:8080' }
$Key = if ($env:GATEWAY_KEY) { $env:GATEWAY_KEY } else { 'sk-dev-local-only' }
$Model = 'qwen2.5-14b-instruct'

function Get-HeaderValue($headers, [string]$name) {
    if ($null -eq $headers) { return $null }
    $v = $headers[$name]
    if ($null -eq $v) { return $null }
    if ($v -is [array]) { return [string]$v[0] }
    return [string]$v
}

function Send-Batch([int]$count, [string]$label) {
    $dist = @{}
    $latencies = @()
    for ($i = 0; $i -lt $count; $i++) {
        $body = @{
            model = $Model
            messages = @(@{ role = 'user'; content = "调度验证请求 #$i" })
            temperature = 0
            max_tokens = 8
        } | ConvertTo-Json -Depth 6 -Compress
        $sw = [System.Diagnostics.Stopwatch]::StartNew()
        try {
            $r = Invoke-WebRequest -Uri "$Base/v1/chat/completions" -Method POST `
                -Headers @{ Authorization = "Bearer $Key"; 'X-Cache-Control' = 'no-cache' } -ContentType 'application/json' `
                -Body $body -TimeoutSec 60
            $sw.Stop()
            if ($r.StatusCode -ne 200) { throw "HTTP $($r.StatusCode)" }
            $bid = Get-HeaderValue $r.Headers 'X-Backend-Id'
            if ($bid -notin @('mock-a', 'mock-b')) { throw "missing or unexpected backend ID: $bid" }
            $cache = Get-HeaderValue $r.Headers 'X-Cache-Status'
            if ($cache -notin @('BYPASS', 'DISABLED')) { throw "request did not bypass cache: $cache" }
            $dist[$bid] = ($dist[$bid] + 1)
            $latencies += $sw.Elapsed.TotalMilliseconds
        } catch {
            $sw.Stop()
            throw "Batch '$label' request $($i + 1) failed: $($_.Exception.Message)"
        }
    }
    $sorted = $latencies | Sort-Object
    $p50 = if ($sorted.Count -gt 0) { $sorted[[int]($sorted.Count * 0.5)] } else { 0 }
    $total = ($dist.Values | Measure-Object -Sum).Sum
    Write-Host ("  [{0}] 共 {1} 次" -f $label, $total)
    foreach ($k in ($dist.Keys | Sort-Object)) {
        $pct = if ($total -gt 0) { [math]::Round($dist[$k] * 100.0 / $total, 1) } else { 0 }
        Write-Host ("      {0,-10} {1,3} 次  ({2}%)" -f $k, $dist[$k], $pct)
    }
    Write-Host ("      延迟 P50 ≈ {0:N0} ms" -f $p50)
    return @{ dist = $dist; p50 = $p50; total = $total }
}

function Set-Admin([int]$port, [string]$query) {
    try {
        if ($query -notmatch '^baseLatencyMs=(\d+)$') { throw 'invalid latency update' }
        $expected = [int]$Matches[1]
        $result = Invoke-RestMethod -Uri "http://127.0.0.1:$port/admin/config?$query" -Method POST -TimeoutSec 10
        if ($null -eq $result.base_latency_ms -or [int]$result.base_latency_ms -ne $expected) {
            throw "latency update was not confirmed"
        }
    } catch { throw "admin port $port failed: $($_.Exception.Message)" }
}

Write-Host "`n===== P1 动态调度验证：慢节点自动降权 =====" -ForegroundColor Cyan
Write-Host "等采集器建立信号基线（健康 3s / 指标 5s，等 7s）..."
Start-Sleep -Seconds 7

$originalLatency = @{}
$restoreFailed = $false
try {
    # Preserve the actual initial latencies, including when the test fails.
    foreach ($port in @(9001, 9002)) {
        $status = Invoke-RestMethod -Uri "http://127.0.0.1:$port/admin/status" -TimeoutSec 10
        if ($null -eq $status.base_latency_ms -or [int]$status.base_latency_ms -lt 0) {
            throw "admin port $port did not provide a valid original latency"
        }
        $originalLatency[$port] = [int]$status.base_latency_ms
    }
# --- 阶段 1：基线，两节点参数接近 ---
Write-Host "`n[阶段 1] 基线：两节点参数接近，预期流量大致均衡" -ForegroundColor Yellow
Set-Admin 9001 "baseLatencyMs=120"
Set-Admin 9002 "baseLatencyMs=120"
Start-Sleep -Seconds 8
$r1 = Send-Batch 20 '基线'

# --- 阶段 2：把 mock-a 变成慢节点 ---
Write-Host "`n[阶段 2] 扰动：把 mock-a 的首 Token 延迟从 120ms 提到 900ms（×7.5）" -ForegroundColor Yellow
Set-Admin 9001 "baseLatencyMs=900"
Write-Host "  已注入。等待 EWMA 收敛与采集器刷新（10s）..."
Start-Sleep -Seconds 10
$r2 = Send-Batch 20 'mock-a 变慢后'

# --- 阶段 3：判定 ---
Write-Host "`n[阶段 3] 判定：流量是否从 mock-a 转移到 mock-b" -ForegroundColor Yellow
$a1 = if ($r1.dist.ContainsKey('mock-a')) { $r1.dist['mock-a'] } else { 0 }
$a2 = if ($r2.dist.ContainsKey('mock-a')) { $r2.dist['mock-a'] } else { 0 }
$b2 = if ($r2.dist.ContainsKey('mock-b')) { $r2.dist['mock-b'] } else { 0 }

$shifted = ($a2 -lt $a1)
$dominated = ($b2 -gt $a2)

Write-Host ("      mock-a 请求数: {0} -> {1}" -f $a1, $a2)
Write-Host ("      扰动后 mock-b 请求数: {0}" -f $b2)

$pass = 0; $fail = 0
if ($shifted) { Write-Host "  [PASS] 慢节点流量下降" -ForegroundColor Green; $pass++ }
else { Write-Host "  [FAIL] 慢节点流量未下降" -ForegroundColor Red; $fail++ }

if ($dominated) { Write-Host "  [PASS] 健康节点承接了更多流量" -ForegroundColor Green; $pass++ }
else { Write-Host "  [FAIL] 健康节点未承接更多流量" -ForegroundColor Red; $fail++ }

# --- 阶段 4：恢复 ---
Write-Host "`n[阶段 4] 恢复：把 mock-a 改回快节点，观察流量回流" -ForegroundColor Yellow
Set-Admin 9001 "baseLatencyMs=120"
Start-Sleep -Seconds 10
$r3 = Send-Batch 20 'mock-a 恢复后'
$a3 = if ($r3.dist.ContainsKey('mock-a')) { $r3.dist['mock-a'] } else { 0 }
Write-Host ("      mock-a 请求数: {0} -> {1}（恢复后）" -f $a2, $a3)
if ($a3 -gt $a2) { Write-Host "  [PASS] 恢复后流量回流" -ForegroundColor Green; $pass++ }
else { Write-Host "  [FAIL] 恢复后流量未回流" -ForegroundColor Red; $fail++ }

Write-Host "`n===== 汇总：通过 $pass 项 =====" -ForegroundColor Cyan
if ($fail -gt 0) { throw "P1 routing validation failed: $fail assertions" }
} finally {
    foreach ($port in $originalLatency.Keys) {
        try { Set-Admin $port "baseLatencyMs=$($originalLatency[$port])" }
        catch { $restoreFailed = $true; Write-Warning "Failed to restore mock port $port`: $($_.Exception.Message)" }
    }
}
if ($restoreFailed) { throw 'P1 routing validation could not restore mock latencies' }
