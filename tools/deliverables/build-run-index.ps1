<#
  Builds a comparison page over every run under <artifacts>/ab/ and prints the
  canonical deliverable location for each run.

  ASCII-only source (same reason as tools/deliverables/gateway-ab-test.ps1): the
  Chinese UI text is stored as '\uXXXX' escapes and decoded at load time so the file
  survives any console codepage.

  Usage:
    pwsh -File tools/deliverables/build-run-index.ps1
    pwsh -File tools/deliverables/build-run-index.ps1 -Open
#>
[CmdletBinding()]
param(
    # Open the generated page in the default browser.
    [switch]$Open
)

$ErrorActionPreference = 'Stop'

if ($PSVersionTable.PSVersion.Major -lt 7) {
    throw 'PowerShell 7+ (pwsh) is required: Windows PowerShell 5.1 reads BOM-less UTF-8 as ANSI, which corrupts any non-ASCII path (including this repository path) in the generated page.'
}

function ConvertFrom-UnicodeEscape {
    param([string]$Text)
    return [regex]::Replace($Text, '\\u([0-9a-fA-F]{4})', {
            param($m)
            [char][Convert]::ToInt32($m.Groups[1].Value, 16)
        })
}

if ($env:MAAS_GATEWAY_PROJECT_ROOT -and -not [System.IO.Path]::IsPathRooted($env:MAAS_GATEWAY_PROJECT_ROOT)) {
    throw "MAAS_GATEWAY_PROJECT_ROOT must be absolute: $env:MAAS_GATEWAY_PROJECT_ROOT"
}
$Root = if ($env:MAAS_GATEWAY_PROJECT_ROOT) {
    [System.IO.Path]::GetFullPath($env:MAAS_GATEWAY_PROJECT_ROOT)
} else {
    Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
}
if (-not (Test-Path -LiteralPath (Join-Path $Root 'go.mod'))) {
    throw "Derived project root has no go.mod: $Root"
}
$ArtifactsRoot = if ($env:MAAS_GATEWAY_ARTIFACTS_ROOT) {
    [System.IO.Path]::GetFullPath($env:MAAS_GATEWAY_ARTIFACTS_ROOT)
} else {
    Join-Path $Root 'artifacts'
}
$AbRoot = Join-Path $ArtifactsRoot 'ab'
if (-not (Test-Path -LiteralPath $AbRoot)) { throw "No run directory found: $AbRoot" }

function Get-MedianValue([double[]]$Values) {
    $clean = @($Values | Where-Object { $null -ne $_ })
    if ($clean.Count -eq 0) { return $null }
    $sorted = @($clean | Sort-Object)
    $mid = [math]::Floor($sorted.Count / 2)
    if ($sorted.Count % 2 -eq 1) { return [double]$sorted[[int]$mid] }
    return ([double]$sorted[[int]$mid - 1] + [double]$sorted[[int]$mid]) / 2.0
}

$runs = @()
foreach ($dir in (Get-ChildItem -LiteralPath $AbRoot -Directory | Sort-Object LastWriteTime -Descending)) {
    $manifestPath = Join-Path $dir.FullName 'environment_manifest.json'
    $reportPath = Join-Path $dir.FullName 'ab_report.html'
    if (-not (Test-Path -LiteralPath $manifestPath)) { continue }
    # Read explicitly as UTF-8: the repository path contains non-ASCII characters,
    # and a codepage-dependent read would corrupt every path written into the page.
    $m = [System.IO.File]::ReadAllText($manifestPath, [System.Text.Encoding]::UTF8) | ConvertFrom-Json
    $pairedPath = Join-Path $dir.FullName 'paired_comparison.json'
    $paired = if (Test-Path -LiteralPath $pairedPath) { [System.IO.File]::ReadAllText($pairedPath, [System.Text.Encoding]::UTF8) | ConvertFrom-Json } else { $null }
    $gatewaySummaryPath = Join-Path $dir.FullName 'gateway_summary.json'
    $gwHitRates = @()
    if (Test-Path -LiteralPath $gatewaySummaryPath) {
        $gs = [System.IO.File]::ReadAllText($gatewaySummaryPath, [System.Text.Encoding]::UTF8) | ConvertFrom-Json
        $gwHitRates = @($gs.rounds | ForEach-Object { $_.cache_hit_rate_pct })
    }
    $gwTtftMiss = @()
    if (Test-Path -LiteralPath $gatewaySummaryPath) {
        $gs2 = [System.IO.File]::ReadAllText($gatewaySummaryPath, [System.Text.Encoding]::UTF8) | ConvertFrom-Json
        $gwTtftMiss = @($gs2.rounds | ForEach-Object { $_.ttft_miss_p99 })
    }

    $runs += [pscustomobject]@{
        run_id          = $m.run_id
        dir             = $dir.FullName
        report          = $reportPath
        report_exists   = (Test-Path -LiteralPath $reportPath)
        time            = $m.test_time_local
        model           = $m.model_name
        rate            = $m.rate_qps
        concurrency     = $m.concurrency
        rounds          = $m.round_count
        order           = ($m.round_execution_order -join ' | ')
        max_tokens      = $m.fixed_max_tokens
        length_mix      = $m.length_mix
        metered         = $m.trace_metered_records
        warmup          = $m.trace_warmup_records
        trace_sha       = $m.trace_sha256
        trace_len       = $m.trace_total_records
        tiers           = $m.trace_tier_distribution
        ttft_reduction  = $paired.aggregate.ttft_all_p99_reduction_pct
        ttft_miss_red   = $paired.aggregate.ttft_miss_only_p99_reduction_pct
        tpot_reduction  = $paired.aggregate.tpot_all_mean_reduction_pct
        tpot_miss_red   = $paired.aggregate.tpot_miss_only_mean_reduction_pct
        hit_rate        = Get-MedianValue $gwHitRates
        gw_miss_p99     = Get-MedianValue $gwTtftMiss
        disposition     = $m.disposition
        backend_kind    = $m.backend_kind
        limitations     = $m.known_limitations
        gateway_sha     = $m.gateway_binary_sha256
        config_sha      = $m.gateway_config_sha256
    }
}

if ($runs.Count -eq 0) { throw "No run with environment_manifest.json under $AbRoot" }

# -Compress keeps the payload on ONE line: a multi-line pretty-printed object would
# make `const RUNS = {...}` a syntax error and the whole page would render empty.
$json = ($runs | ConvertTo-Json -Depth 8 -Compress)

$page = @'
<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>RouteCache 网关 A/B 测试运行索引</title>
<style>
  :root { color-scheme: light; --bg:#eef1f5; --surface:#fff; --ink:#16202b; --muted:#5f6d7c; --line:#dde3e9; --accent:#2f5fd0; --ok:#0f766e; --bad:#b42318; --warn:#b45309; }
  * { box-sizing:border-box; }
  body { margin:0; background:var(--bg); color:var(--ink); font-family:"Microsoft YaHei UI","Segoe UI",sans-serif; font-size:14px; line-height:1.6; }
  header { background:linear-gradient(135deg,#16202b,#223140 60%,#2c4a52); color:#fff; padding:26px max(20px,calc((100% - 1180px)/2)); }
  header h1 { margin:0 0 6px; font-size:24px; }
  header p { margin:0; color:#c5d0da; font-size:13px; }
  main { width:min(1180px,calc(100% - 32px)); margin:20px auto 48px; }
  .banner { border:1px solid #f0c48a; background:#fff8ec; color:#6b4413; border-radius:10px; padding:14px 18px; margin-bottom:18px; font-size:13.5px; }
  .cards { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:16px; }
  .run { background:var(--surface); border:1px solid var(--line); border-radius:10px; padding:16px 18px; }
  .run h2 { margin:0 0 4px; font-size:16px; }
  .run .sub { color:var(--muted); font-size:12.5px; margin-bottom:12px; overflow-wrap:anywhere; }
  .metrics { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:10px; margin:12px 0 14px; }
  .metric { background:#f7f9fb; border:1px solid var(--line); border-radius:8px; padding:10px 12px; }
  .metric .k { color:var(--muted); font-size:12px; }
  .metric .v { font-size:20px; font-weight:600; font-variant-numeric:tabular-nums; }
  .v.good { color:var(--ok); } .v.bad { color:var(--bad); } .v.flat { color:var(--muted); }
  dl.kv { display:grid; grid-template-columns:150px 1fr; gap:2px 12px; margin:0; font-size:12.5px; }
  dl.kv dt { color:var(--muted); } dl.kv dd { margin:0; overflow-wrap:anywhere; }
  code { font-family:Consolas,"Cascadia Mono",monospace; font-size:12px; }
  ul.limits { margin:8px 0 0 18px; padding:0; color:var(--muted); font-size:12.5px; }
  a.btn { display:inline-block; margin-top:12px; background:var(--accent); color:#fff; text-decoration:none; border-radius:7px; padding:7px 14px; font-size:13px; }
  a.btn:hover { background:#2550b4; }
  section { margin-top:26px; }
  h2.sec { font-size:17px; margin:0 0 10px; }
  .panel { background:var(--surface); border:1px solid var(--line); border-radius:10px; padding:14px 18px; font-size:13px; color:#3b4754; }
  @media (max-width:900px) { .cards { grid-template-columns:1fr; } }
</style>
</head>
<body>
<header>
  <h1>RouteCache 网关 TTFT / TPOT 对照测试 · 运行索引</h1>
  <p>每次运行都是一次完整的「直连基线 vs 经网关」固定轨迹对照。点开任一运行查看完整可视化报告。</p>
</header>
<main>
  <div class="banner">
    <strong>口径声明：</strong>本页所有运行的后端都是仓库自带的<strong>仿真后端（mock-backend）</strong>，不是真实模型。
    所有 TTFT / TPOT 数字只能标注为「Mock 演示」，<strong>不得当作 DeepSeek 或任何真实推理引擎的实测结论</strong>。
    本次测试未对任何真实 DeepSeek / 生产推理服务发起请求。真实结论需换用真实 endpoint 重跑。
  </div>
  <div class="cards" id="cards"></div>
  <section>
    <h2 class="sec">怎么读这两次运行</h2>
    <div class="panel">
      <p><strong>变长档位运行（四档 96/192/384/1024）</strong>回答的是「赛题要求的长短档混合负载下，网关与直连基线的差距」。
      注意：网关缓存键包含 <code>max_tokens</code>，因此同一条重复 prompt 只要档位不同就是不同缓存条目，命中率会被系统性压低；
      这是缓存键的设计事实，不是缺陷。</p>
      <p><strong>定长运行（每条都是 256）</strong>把 <code>max_tokens</code> 固定，从而让重复 prompt 真正复用同一条缓存条目，
      用来隔离并展示 L1/L2 精确缓存路径的收益。两次运行的后端参数、并发、速率与轨迹生成参数完全一致，只有 <code>max_tokens</code> 的构造方式不同。</p>
      <p><strong>不得</strong>把定长运行的命中率外推到变长档位运行，也不得把任一运行的 Mock 数字外推为真实模型结论。</p>
    </div>
  </section>
</main>
<script>
const RUNS = __RUN_DATA__;
const esc = (s) => String(s === null || s === undefined ? '' : s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
const num = (v, d) => (v === null || v === undefined) ? '—' : Number(v).toFixed(d === undefined ? 1 : d);
const drop = (v) => v === null || v === undefined ? '—' : (Number(v) >= 0 ? '↓ ' : '↑ ') + Math.abs(Number(v)).toFixed(2) + '%';
const cls = (v) => v === null || v === undefined ? 'flat' : (Number(v) >= 0 ? 'good' : 'bad');

document.getElementById('cards').innerHTML = RUNS.map(r => {
  const title = (r.max_tokens ? '定长运行（每条 max_tokens=' + r.max_tokens + '）' : '变长档位运行（96/192/384/1024）');
  const tiers = Object.keys(r.tiers || {}).map(k => k + '=' + r.tiers[k]).join('，');
  const limits = (r.limitations || []).map(x => '<li>' + esc(x) + '</li>').join('');
  return '<div class="run">'
    + '<h2>' + esc(title) + '</h2>'
    + '<div class="sub">' + esc(r.run_id) + '　·　' + esc(new Date(r.time).toLocaleString('zh-CN')) + '</div>'
    + '<div class="metrics">'
    + '<div class="metric"><div class="k">TTFT P99 降幅（全部请求）</div><div class="v ' + cls(r.ttft_reduction) + '">' + drop(r.ttft_reduction) + '</div></div>'
    + '<div class="metric"><div class="k">TTFT P99 降幅（网关未命中）</div><div class="v ' + cls(r.ttft_miss_red) + '">' + drop(r.ttft_miss_red) + '</div></div>'
    + '<div class="metric"><div class="k">TPOT 均值降幅（真实解码样本）</div><div class="v ' + cls(r.tpot_reduction) + '">' + drop(r.tpot_reduction) + '</div></div>'
    + '<div class="metric"><div class="k">网关缓存命中率（轮次中位数）</div><div class="v flat">' + num(r.hit_rate, 2) + '%</div></div>'
    + '</div>'
    + '<dl class="kv">'
    + '<dt>模型</dt><dd>' + esc(r.model) + '</dd>'
    + '<dt>速率 / 并发</dt><dd>' + num(r.rate, 0) + ' req/s / ' + esc(r.concurrency) + '</dd>'
    + '<dt>轮数 / 顺序</dt><dd>' + esc(r.rounds) + ' 轮：' + esc(r.order) + '</dd>'
    + '<dt>轨迹</dt><dd>' + esc(r.trace_len) + ' 行（预热 ' + esc(r.warmup) + ' + 计量 ' + esc(r.metered) + '）</dd>'
    + '<dt>档位分布</dt><dd>' + esc(tiers) + '</dd>'
    + '<dt>轨迹 SHA256</dt><dd><code>' + esc((r.trace_sha || '').substring(0, 32)) + '…</code></dd>'
    + '<dt>网关二进制 SHA256</dt><dd><code>' + esc((r.gateway_sha || '').substring(0, 32)) + '…</code></dd>'
    + '<dt>产物目录</dt><dd>' + esc(r.dir) + '</dd>'
    + '</dl>'
    + '<ul class="limits">' + limits + '</ul>'
    + (r.report_exists ? '<a class="btn" href="' + esc(r.run_id) + '/ab_report.html">打开可视化报告</a>' : '<div class="sub">报告未生成</div>')
    + '</div>';
}).join('');
</script>
</body>
</html>
'@

$html = $page.Replace('__RUN_DATA__', $json)
$outPath = Join-Path $AbRoot 'index.html'
[System.IO.File]::WriteAllText($outPath, $html, (New-Object System.Text.UTF8Encoding($false)))

Write-Host "Runs found: $($runs.Count)"
foreach ($r in $runs) {
    Write-Host ("  {0}  report={1}  dir={2}" -f $r.run_id, $r.report, $r.dir)
}
Write-Host "Index page: $outPath"

if ($Open) { Start-Process $outPath | Out-Null }
