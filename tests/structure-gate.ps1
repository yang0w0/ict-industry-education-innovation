# 结构门禁：校验「模块边界 + 接口文档」体系的结构完整性。
#
# 为什么这一步属于回归：本仓库允许"只读自己模块 + 按接口文档调用其他模块"的
# 并行开发，前提是总纲、模块接口文档、源码边界声明头、agent 薄壳这四件事一直
# 齐全。任何一处缺失都会让后来的人失去定位契约的入口，而这种缺失不会让任何
# 功能测试变红——所以必须单独设一道门。
#
# 它同时校验 Markdown 链接与锚点可达（相对层级写错是高频问题，从
# docs/interfaces/x.md 引用仓库根文件要 ../../ 而不是 ../）。
#
# 这是纯静态检查，不需要启动任何服务，因此放在回归最前面。
#
# 用法：
#   pwsh -File tests/structure-gate.ps1
#
# 退出码 0 表示结构完整，1 表示有问题（详细原因由工具打印到 stderr）。

$ErrorActionPreference = 'Stop'

# 原生命令的非零退出码由本脚本自行判断并转成返回值，
# 避免 PowerShell 7.3+ 把它直接变成终止错误、跳过后面的 exit。
if (Test-Path variable:PSNativeCommandUseErrorActionPreference) {
    $PSNativeCommandUseErrorActionPreference = $false
}

# --- 跨设备路径规则（对应 docs/governance/path-and-naming-standard.md）---
# 根目录只从绝对路径来源获得：MAAS_GATEWAY_PROJECT_ROOT（绝对路径），或脚本自身位置。
if ($env:MAAS_GATEWAY_PROJECT_ROOT -and -not [System.IO.Path]::IsPathRooted($env:MAAS_GATEWAY_PROJECT_ROOT)) { throw "MAAS_GATEWAY_PROJECT_ROOT 必须是绝对路径: $env:MAAS_GATEWAY_PROJECT_ROOT" }
$RepoRoot = if ($env:MAAS_GATEWAY_PROJECT_ROOT) {
    [System.IO.Path]::GetFullPath($env:MAAS_GATEWAY_PROJECT_ROOT)
} else {
    Split-Path -Parent $PSScriptRoot
}
if (-not [System.IO.Path]::IsPathRooted($RepoRoot)) { throw "仓库根目录必须是绝对路径: $RepoRoot" }

if ($env:MAAS_GATEWAY_ARTIFACTS_ROOT -and -not [System.IO.Path]::IsPathRooted($env:MAAS_GATEWAY_ARTIFACTS_ROOT)) { throw "MAAS_GATEWAY_ARTIFACTS_ROOT 必须是绝对路径: $env:MAAS_GATEWAY_ARTIFACTS_ROOT" }
$ArtifactsDir = if ($env:MAAS_GATEWAY_ARTIFACTS_ROOT) {
    [System.IO.Path]::GetFullPath($env:MAAS_GATEWAY_ARTIFACTS_ROOT)
} else {
    Join-Path $RepoRoot 'artifacts'
}

# Go 工具链位置：优先 MAAS_GATEWAY_GO_BIN（绝对路径），否则走 PATH。
# 仓库内不写入任何本机绝对路径。
if ($env:MAAS_GATEWAY_GO_BIN -and -not [System.IO.Path]::IsPathRooted($env:MAAS_GATEWAY_GO_BIN)) { throw "MAAS_GATEWAY_GO_BIN 必须是绝对路径: $env:MAAS_GATEWAY_GO_BIN" }
$GoBin = if ($env:MAAS_GATEWAY_GO_BIN) { [System.IO.Path]::GetFullPath($env:MAAS_GATEWAY_GO_BIN) } else { 'go' }
if ($env:MAAS_GATEWAY_GO_BIN -and -not (Test-Path -LiteralPath $GoBin)) {
    throw "MAAS_GATEWAY_GO_BIN 指向的文件不存在: $GoBin"
}
if (-not (Get-Command $GoBin -ErrorAction SilentlyContinue)) {
    throw "找不到 Go 工具链。请把它加入 PATH，或用 MAAS_GATEWAY_GO_BIN 指定绝对路径。"
}

if (-not (Test-Path -LiteralPath $ArtifactsDir)) {
    New-Item -ItemType Directory -Path $ArtifactsDir -Force | Out-Null
}
$ExePath = Join-Path $ArtifactsDir 'structurecheck.exe'

# 先编译再执行，而不是 go run：
#   1. 编译用 -C 指定模块目录，因此不依赖调用者的当前工作目录；
#   2. 执行时把绝对根目录显式传给 -root，校验工具自身也不依赖当前工作目录。
# 两条合起来，本脚本可以从任意目录被调用（对应仓库的跨设备路径要求）。
& $GoBin -C $RepoRoot build -o $ExePath ./tools/structurecheck
if ($LASTEXITCODE -ne 0) {
    Write-Host "structurecheck 编译失败。" -ForegroundColor Red
    exit 1
}

& $ExePath -root $RepoRoot
exit $LASTEXITCODE
