# 一键跑全部测试。
#
# 前提：deploy/start.ps1 已在另一个终端启动服务（或手动启动 mock + gateway）。
#
# 用法：
#   pwsh -File tests/run_all.ps1                      # 功能回归（快，约 1 分钟）
#   pwsh -File tests/run_all.ps1 -IncludeBenchmark     # 外加压测资产（慢，约 10 分钟）
#
# 为什么压测资产默认不跑：它们会重启网关、改后端参数、清空缓存，
# 属于"有副作用的实验"而不是"功能回归"。混在一起会让
# "跑一遍确认没坏"变得又慢又不可预期。

[CmdletBinding()]
param(
    [switch]$IncludeBenchmark
)

$ErrorActionPreference = 'Continue'
Set-Location (Split-Path -Parent $PSScriptRoot)

$summary = @()

Write-Host "`n################ 1/8 Go 单元测试与静态检查 ################" -ForegroundColor Cyan
if (-not (Get-Command go -ErrorAction SilentlyContinue)) {
    $candidate = 'F:\赛道7\.tools\go\go\bin\go.exe'
    if (Test-Path $candidate) { $env:Path = (Split-Path $candidate) + ';' + $env:Path }
}
if (-not $env:GOPROXY) { $env:GOPROXY = 'https://goproxy.cn,direct' }

Write-Host "`n--- go vet ---" -ForegroundColor Yellow
go vet ./...
$vetOk = ($LASTEXITCODE -eq 0)
$summary += [pscustomobject]@{ suite = 'go vet'; ok = $vetOk }

# -race 需要 CGO 与可用的 C 工具链。Windows 上若 mingw 版本过旧（例如 8.1），
# Go 自带的 race 运行时会因 DLL 入口点缺失而直接崩溃（exit code 0xc0000139），
# 这不是代码问题而是本机工具链问题。这里先探测一次，不可用就自动降级，
# 避免把环境限制误报成测试失败。Linux/CI 上通常可以直接跑 -race。
Write-Host "`n--- 探测 -race 可用性 ---" -ForegroundColor Yellow
$raceFlag = @('-race')
go test -race -count=1 -run TestNothingMatchesThisPattern ./internal/routing *> $null
if ($LASTEXITCODE -ne 0) {
    Write-Host "  本机 -race 不可用（通常是 CGO 工具链版本过旧），已降级为不带竞态检测运行。" -ForegroundColor Yellow
    $raceFlag = @()
} else {
    Write-Host "  -race 可用。" -ForegroundColor Green
}

Write-Host "`n--- go test ---" -ForegroundColor Yellow
$testArgs = @('test', '-count=1') + $raceFlag + @('./...')
go @testArgs
$testOk = ($LASTEXITCODE -eq 0)
$label = if ($raceFlag.Count -gt 0) { 'go test -race' } else { 'go test（本机不支持 -race）' }
$summary += [pscustomobject]@{ suite = $label; ok = $testOk }

Write-Host "`n################ 2/8 网关冒烟测试 ################" -ForegroundColor Cyan
pwsh -NoProfile -File tests\smoke_p0.ps1
$smokeOk = ($LASTEXITCODE -eq 0)
$summary += [pscustomobject]@{ suite = 'smoke_p0.ps1'; ok = $smokeOk }

Write-Host "`n################ 3/8 P1 动态调度验证 ################" -ForegroundColor Cyan
pwsh -NoProfile -File tests\p1_routing.ps1
$p1Ok = ($LASTEXITCODE -eq 0)
$summary += [pscustomobject]@{ suite = 'p1_routing.ps1'; ok = $p1Ok }

Write-Host "`n################ 4/8 P2 多级缓存验证 ################" -ForegroundColor Cyan
pwsh -NoProfile -File tests\p2_cache.ps1
$p2Ok = ($LASTEXITCODE -eq 0)
$summary += [pscustomobject]@{ suite = 'p2_cache.ps1'; ok = $p2Ok }

Write-Host "`n################ 5/8 P3 前缀亲和验证 ################" -ForegroundColor Cyan
pwsh -NoProfile -File tests\p3_prefix.ps1
$p3Ok = ($LASTEXITCODE -eq 0)
$summary += [pscustomobject]@{ suite = 'p3_prefix.ps1'; ok = $p3Ok }

Write-Host "`n################ 6/8 P2 防击穿（并发）验证 ################" -ForegroundColor Cyan
python tests\p2_singleflight.py
$p2sfOk = ($LASTEXITCODE -eq 0)
$summary += [pscustomobject]@{ suite = 'p2_singleflight.py'; ok = $p2sfOk }

Write-Host "`n################ 7/8 P4 可观测与可靠性验证 ################" -ForegroundColor Cyan
pwsh -NoProfile -File tests\p4_reliability.ps1
$p4Ok = ($LASTEXITCODE -eq 0)
$summary += [pscustomobject]@{ suite = 'p4_reliability.ps1'; ok = $p4Ok }

Write-Host "`n################ 8/8 OpenAI SDK 契约测试 ################" -ForegroundColor Cyan
python tests\contract_openai_sdk.py
$sdkOk = ($LASTEXITCODE -eq 0)
$summary += [pscustomobject]@{ suite = 'contract_openai_sdk.py'; ok = $sdkOk }

# ---- 以下三项是"压测资产"，不属于功能回归，默认不在一键回归里跑 ----
#
# 为什么单独列出而不是直接执行：它们各自要跑几分钟到十几分钟，
# 而且**会重启网关、改后端参数、清空缓存**——在功能回归里混入这类
# 有副作用的套件，会让"跑一遍 run_all 确认没坏"变得又慢又不可预期。
# 需要时显式加 -IncludeBenchmark 执行。
if ($IncludeBenchmark) {
    Write-Host "`n################ 9/11 负载扫描（找饱和拐点）################" -ForegroundColor Cyan
    pwsh -NoProfile -File tests\p5_loadcurve.ps1 -Rates "30,40,50,60" -Duration 15s -Repeats 1
    $summary += [pscustomobject]@{ suite = 'p5_loadcurve.ps1'; ok = ($LASTEXITCODE -eq 0) }

    Write-Host "`n################ 10/11 主对照 A/B ################" -ForegroundColor Cyan
    pwsh -NoProfile -File tests\p5_benchmark.ps1 -Rate 60 -Duration 20s -Rounds 2 -Concurrency 160
    $summary += [pscustomobject]@{ suite = 'p5_benchmark.ps1'; ok = ($LASTEXITCODE -eq 0) }

    Write-Host "`n################ 11/11 调度分布稳定性 ################" -ForegroundColor Cyan
    pwsh -NoProfile -File tests\p5_distribution.ps1 -Rate 23 -Duration 15s -Rounds 3
    $summary += [pscustomobject]@{ suite = 'p5_distribution.ps1'; ok = ($LASTEXITCODE -eq 0) }
}

Write-Host "`n################ 汇总 ################" -ForegroundColor Cyan
foreach ($s in $summary) {
    $mark = if ($s.ok) { 'PASS' } else { 'FAIL' }
    $color = if ($s.ok) { 'Green' } else { 'Red' }
    Write-Host ("  [{0}] {1}" -f $mark, $s.suite) -ForegroundColor $color
}

$failed = ($summary | Where-Object { -not $_.ok }).Count
if ($failed -eq 0) {
    Write-Host "`n全部测试通过。" -ForegroundColor Green
    exit 0
}
Write-Host "`n有 $failed 项测试失败。" -ForegroundColor Red
exit 1
