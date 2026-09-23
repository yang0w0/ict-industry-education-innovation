# 一键启动：Mock 后端 ×2 + 网关
#
# 用途：评审或本地演示时，一条命令拉起完整可验证环境。
# 用法：
#   pwsh -File deploy/start.ps1
#   pwsh -File deploy/start.ps1 -GatewayPort 8080 -SkipBuild
#
# 按 Ctrl+C 停止全部进程。
#
# 跨设备规则：仓库内路径相对项目根解析；不得写入本机盘符或用户名。
# 仓库根目录只从 MAAS_GATEWAY_PROJECT_ROOT（绝对路径）或脚本自身位置推导，
# 因此在任意机器、任意盘符下行为一致。

[CmdletBinding()]
param(
    [int]$GatewayPort = 8080,
    [int]$MockAPort = 9001,
    [int]$MockBPort = 9002,
    [string]$Config = '',
    [switch]$SkipBuild
)

$ErrorActionPreference = 'Stop'

# --- 0. 解析绝对根目录（拒绝相对值）---
if ($env:MAAS_GATEWAY_PROJECT_ROOT -and -not [System.IO.Path]::IsPathRooted($env:MAAS_GATEWAY_PROJECT_ROOT)) {
    throw "MAAS_GATEWAY_PROJECT_ROOT 必须是绝对路径，实际为: $env:MAAS_GATEWAY_PROJECT_ROOT"
}
$root = if ($env:MAAS_GATEWAY_PROJECT_ROOT) {
    [System.IO.Path]::GetFullPath($env:MAAS_GATEWAY_PROJECT_ROOT)
} else {
    Split-Path -Parent $PSScriptRoot
}
if (-not [System.IO.Path]::IsPathRooted($root)) {
    throw "仓库根目录必须是绝对路径，实际为: $root"
}
Set-Location $root

$binDir = Join-Path $root 'bin'
if (-not $Config) { $Config = Join-Path $root 'config/config.dev.yaml' }
$configWasRelative = -not [System.IO.Path]::IsPathRooted($Config)
if ($configWasRelative) { $Config = Join-Path $root $Config }
$Config = [System.IO.Path]::GetFullPath($Config)
if ($configWasRelative) {
    $relativeConfig = [System.IO.Path]::GetRelativePath($root, $Config)
    if ($relativeConfig -eq '..' -or $relativeConfig.StartsWith("..$([System.IO.Path]::DirectorySeparatorChar)")) {
        throw "仓库相对的 Config 不得越出项目根目录: $relativeConfig"
    }
}

Write-Host "=== RouteCache Gateway 一键启动 ===" -ForegroundColor Cyan
Write-Host "仓库根目录: $root"
Write-Host "配置文件:   $Config"

# --- 1. 检查 Go 工具链 ---
$goExe = Get-Command go -ErrorAction SilentlyContinue
if (-not $goExe -and $env:MAAS_GATEWAY_GO_BIN) {
    # 可选的显式 Go 路径：只允许由环境变量提供，仓库内不写入任何本机绝对路径。
    if (-not [System.IO.Path]::IsPathRooted($env:MAAS_GATEWAY_GO_BIN)) { throw "MAAS_GATEWAY_GO_BIN 必须是绝对路径: $env:MAAS_GATEWAY_GO_BIN" }
    $candidate = [System.IO.Path]::GetFullPath($env:MAAS_GATEWAY_GO_BIN)
    if (Test-Path $candidate) {
        $env:Path = (Split-Path $candidate) + ';' + $env:Path
        $goExe = Get-Command go
        Write-Host "已临时加入 PATH: $(Split-Path $candidate)" -ForegroundColor Yellow
    }
}
if (-not $goExe) {
    throw "未找到 go 命令。请安装 Go 1.24+，或设置环境变量 MAAS_GATEWAY_GO_BIN 指向 go.exe 的绝对路径。"
}
Write-Host "Go: $(& go version)"

# --- 2. 构建 ---
New-Item -ItemType Directory -Force -Path $binDir | Out-Null

if (-not $SkipBuild) {
    # 国内网络访问 proxy.golang.org 会超时，默认走镜像；已设置则不覆盖。
    if (-not $env:GOPROXY) { $env:GOPROXY = 'https://goproxy.cn,direct' }
    Write-Host "`n[构建] 编译 gateway 与 mock-backend ..." -ForegroundColor Yellow
    # 使用 Go 模块导入路径而不是依赖当前目录的文件系统相对路径。
    & go build -o (Join-Path $binDir 'gateway.exe') maas-smart-gateway/cmd/gateway
    if ($LASTEXITCODE -ne 0) { throw "gateway 构建失败" }
    & go build -o (Join-Path $binDir 'mock-backend.exe') maas-smart-gateway/services/mock-backend
    if ($LASTEXITCODE -ne 0) { throw "mock-backend 构建失败" }
    Write-Host "构建完成" -ForegroundColor Green
} else {
    foreach ($f in 'gateway.exe', 'mock-backend.exe') {
        if (-not (Test-Path (Join-Path $binDir $f))) { throw "缺少 $f，请去掉 -SkipBuild 重新构建" }
    }
}

if (-not (Test-Path $Config)) { throw "配置文件不存在: $Config" }

# --- 3. 启动进程 ---
$procs = @()

function Start-Node([string]$name, [string]$exe, [string[]]$arguments) {
    Write-Host "  启动 $name ..." -ForegroundColor DarkGray
    $startInfo = [System.Diagnostics.ProcessStartInfo]::new()
    $startInfo.FileName = $exe
    $startInfo.WorkingDirectory = $root
    $startInfo.UseShellExecute = $false
    foreach ($argument in $arguments) {
        [void]$startInfo.ArgumentList.Add($argument)
    }
    $p = [System.Diagnostics.Process]::Start($startInfo)
    $script:procs += $p
    return $p
}

Write-Host "`n[启动] Mock 后端 ×2 ..." -ForegroundColor Yellow
Start-Node 'mock-a(快节点)' (Join-Path $binDir 'mock-backend.exe') @(
    '-addr', "127.0.0.1:$MockAPort", '-node-id', 'mock-a',
    '-base-latency-ms', '120', '-tpot-ms', '8',
    '-queue-threshold', '16', '-queue-slope-ms', '40', '-max-inflight', '200'
) | Out-Null

Start-Node 'mock-b(慢节点)' (Join-Path $binDir 'mock-backend.exe') @(
    '-addr', "127.0.0.1:$MockBPort", '-node-id', 'mock-b',
    '-base-latency-ms', '260', '-tpot-ms', '14',
    '-queue-threshold', '16', '-queue-slope-ms', '40', '-max-inflight', '200'
) | Out-Null

Start-Sleep -Milliseconds 800

Write-Host "[启动] 网关 ..." -ForegroundColor Yellow
Start-Node 'gateway' (Join-Path $binDir 'gateway.exe') @(
    '-config', $Config, '-listen', "127.0.0.1:$GatewayPort"
) | Out-Null

Start-Sleep -Seconds 2

# --- 4. 健康确认 ---
Write-Host "`n[检查] 服务健康状态 ..." -ForegroundColor Yellow
$ok = $true
foreach ($p in $MockAPort, $MockBPort) {
    try {
        $r = Invoke-RestMethod "http://127.0.0.1:$p/health" -TimeoutSec 5
        Write-Host ("  mock :{0} -> {1}" -f $p, $r.status) -ForegroundColor Green
    } catch {
        Write-Host ("  mock :{0} -> 无响应" -f $p) -ForegroundColor Red; $ok = $false
    }
}
try {
    $r = Invoke-RestMethod "http://127.0.0.1:$GatewayPort/healthz" -TimeoutSec 5
    Write-Host ("  gateway :{0} -> {1}" -f $GatewayPort, $r.status) -ForegroundColor Green
} catch {
    Write-Host ("  gateway :{0} -> 无响应" -f $GatewayPort) -ForegroundColor Red; $ok = $false
}

if (-not $ok) {
    Write-Host "`n部分服务未就绪，请检查上方日志。" -ForegroundColor Red
} else {
    Write-Host "`n全部就绪。验证命令：" -ForegroundColor Cyan
    $smokeScript = Join-Path $root 'tests/smoke-p0.ps1'
    $contractScript = Join-Path $root 'tests/contract_openai_sdk.py'
    Write-Host "  pwsh -File `"$smokeScript`"" -ForegroundColor White
    Write-Host "  python `"$contractScript`"" -ForegroundColor White
}

Write-Host "`n按 Ctrl+C 停止全部服务 ..." -ForegroundColor Yellow
try {
    while ($true) {
        Start-Sleep -Seconds 1
        # 任一进程退出则整体收尾，避免留下孤儿进程。
        foreach ($p in $procs) {
            if ($p.HasExited) {
                Write-Host "`n进程 $($p.Id) 已退出，正在停止其余服务 ..." -ForegroundColor Yellow
                throw 'child exited'
            }
        }
    }
} finally {
    Write-Host "`n[停止] 关闭全部服务 ..." -ForegroundColor Yellow
    foreach ($p in $procs) {
        if (-not $p.HasExited) {
            Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
            Write-Host "  已停止 PID $($p.Id)" -ForegroundColor DarkGray
        }
    }
    Write-Host "已全部停止。" -ForegroundColor Green
}
