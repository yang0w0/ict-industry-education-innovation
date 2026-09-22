# 跨设备路径合规审计记录

| 项目 | 内容 |
| --- | --- |
| 文档标题 | 跨设备路径合规审计记录（RouteCache Gateway 集成） |
| 版本 | v1.1 |
| 作者角色 | 仓库维护者 |
| 日期 | 2026-09-22 |
| 来源 | RouteCache Gateway 完整实现的合规化整改 |
| 审批状态 | 待维护者审阅 |

本记录说明本次集成中「路径与摆放合规化」的判定规则、问题清单、处置方式与可复现的验证方法。**新增任何源码、脚本、配置或编排文件前，请先阅读本记录与 `path-and-naming-standard.md`。**

---

## 1. 判定规则

依据 `path-and-naming-standard.md`，以下写法一律不合格：

| 类别 | 不合格写法 | 合格写法 |
| --- | --- | --- |
| 本机盘符绝对路径 | `F:\赛道7\.tools\...` | 仓库内用仓库相对路径；项目外资源由环境变量提供 |
| 无稳定基准的相对路径 | `.\bin\gateway.exe`、直接对 `artifacts/` 做 I/O | 先确定项目根，再以仓库相对路径解析 |
| 依赖当前工作目录 | `Get-Location`、裸 `gateway.exe` | `$RepoRoot` / `$BinDir` 派生 |
| 用户名 / 家目录 | `C:\Users\<name>\...`、`/home/<name>/...` | 环境变量或脚本自身位置推导 |

项目根的合法来源为 `MAAS_GATEWAY_PROJECT_ROOT`（若设置则须为绝对路径）或源文件自身位置（`$PSScriptRoot`、`BASH_SOURCE`、`__file__`）。项目内资源可以使用仓库相对路径，但必须相对这个项目根解析。`MAAS_GATEWAY_ARTIFACTS_ROOT`、`MAAS_GATEWAY_LLAMA_EXE`、`MAAS_GATEWAY_LLAMA_MODEL`、`MAAS_GATEWAY_GO_BIN` 等项目外位置一旦设置则必须是绝对路径。

## 2. 语义上不是宿主文件系统路径的写法

| 位置 | 写法 | 说明 |
| --- | --- | --- |
| `deploy/Dockerfile` 的 `COPY` 源路径 | 构建上下文相对路径 | Docker 规范强制，无法绝对化；但构建上下文本身以绝对路径传入，整体仍与磁盘位置无关 |
| `deploy/docker-compose.yml` 的 `build.context` 与挂载源 | `..`、`./prometheus/...`、`./grafana/...` | 由 Compose 按 Compose 文件位置解析，不依赖调用者当前目录，也不要求每台设备设置仓库绝对路径 |
| `deploy/docker-compose.yml` 的具名卷 | `prometheus-data:/prometheus` | 容器内路径，非宿主路径 |

## 3. 问题清单与处置

### 3.1 本机硬编码绝对路径（11 个文件、约 30 处）

| 文件 | 原值 | 处置 |
| --- | --- | --- |
| `config/config.real.yaml`、`config/config.real.replica.yaml` | `F:\赛道7\.tools\downloads\qwen2.5-1.5b-q4km.gguf` | 改为 `${MAAS_GATEWAY_LLAMA_MODEL}` |
| `deploy/start.ps1`、`deploy/start.sh` | `F:\赛道7\.tools\go\...` | 根目录由 `MAAS_GATEWAY_PROJECT_ROOT` 或脚本自身位置推导并校验绝对 |
| `tests/*.ps1`（多处） | `F:\赛道7\RouteCache-Gateway\bin\gateway.exe` | 改为 `(Join-Path $BinDir 'gateway.exe')` |
| `tests/p5-strict-campaign.ps1` | Llama 推理器与模型路径 | 改为 `MAAS_GATEWAY_LLAMA_EXE` / `MAAS_GATEWAY_LLAMA_MODEL` 提供并校验 |

### 3.2 相对路径 / 依赖当前工作目录

| 位置 | 处置 |
| --- | --- |
| `cmd/gateway/main.go` 的 `-config` 默认值 | 保持仓库相对默认值；新增稳定根目录解析：优先使用显式的绝对 `MAAS_GATEWAY_PROJECT_ROOT`，否则从可执行文件所在目录或其父目录发现项目根；仅内部规范化为绝对路径，不依赖调用时的当前目录 |
| `tools/loadgen/main.go` 的产物目录 | 新增 `-out-dir` 与 `resolveArtifactsDir`：优先 `-out-dir` → `MAAS_GATEWAY_ARTIFACTS_ROOT` → 可执行文件同级 `artifacts`；`-csv/-trace/-trace-out` 的相对值改为相对产物目录展开，不再写入当前工作目录 |
| `tests/*.ps1` 中的 `.\bin\`、`artifacts/`、`configs/`、`Get-Location` | 统一在脚本头部解析 `$RepoRoot` / `$BinDir` / `$ConfigDir` / `$ArtifactsDir`，其余引用全部改用这些变量 |
| `deploy/docker-compose.yml` 的构建上下文和挂载源 | 改为相对 Compose 文件位置的仓库路径，移除必填项目根环境变量 |

### 3.3 目录与命名

| 原位置 / 原名称 | 现位置 / 现名称 | 依据 |
| --- | --- | --- |
| `configs/*.yaml`（10 份） | `config/` | 配置目录统一为 `config/` |
| 原基线 `config/config.example.yaml` | `docs/architecture/config-schema-planned-v0.yaml` | 与当前 schema 不兼容，移出运行配置目录并明确标记为历史资料 |
| `cmd/mock-backend/main.go` | `services/mock-backend/main.go` | `cmd` 仅放入口，独立服务放 `services` |
| `deploy/grafana-dashboard.json` | `deploy/grafana/dashboards/routecache-dashboard.json` | 编排资源按目录归类 |
| `tests/preliminary_report_template.html` | `tools/documents/templates/preliminary-report-template.html` | `tests` 不放交付物模板 |
| `tests/` 下 21 个 `snake_case.ps1` | 同名 kebab-case（如 `run-all.ps1`） | 目录/资源统一小写 kebab-case |

### 3.4 其他

- `go.mod`：`go 1.27.1` → `go 1.27`，避免补丁版本更低的工具链拒绝编译。
- `services/mock-backend/main.go`：按 `gofmt` 重排（原文件 map 键字面量对齐不合法）。
- `tests/p5-tpot-sweep.ps1`：正则字面量 `...instance:\s*\d+...` 中的 `e:\` 会被第 5 节的 CI 守卫误判为盘符路径，已把正则与替换串拆成片段拼接，语义不变。
- 删除 `tools/documents/__pycache__/` 与 `services/.gitkeep`。

## 4. 强制守卫（CI）

`.github/workflows/repository-hygiene.yml` 在 `main` 的 push / PR 上执行两步校验：

1. **必需文件清单**：逐项断言 18 个治理与入口文件存在（含 `services/mock-backend/main.go`、`config/config.dev.yaml`、`tests/run-all.ps1`、`tools/documents/templates/preliminary-report-template.html`），并对 `tools/documents/*.py` 执行 `py_compile`。
2. **拒绝本机专属绝对路径**：扫描 `cmd`、`internal`、`services`、`tools`、`tests`、`deploy`、`config` 下的 `.go/.py/.ps1/.sh/.yml/.yaml/.json`，命中 `[A-Za-z]:\` 或 `/Users/`、`/home/<name>/` 即失败。`*.example.*` 与示例文档不在扫描范围内。

> **写正则/字符串时的注意**：源码里出现「字母 + `:` + `\`」的连续字面量（例如正则 `[:\s]` 组合、JSON 转义片段）会被守卫误判，请拆成片段拼接规避。

## 5. 可复现的验证方法

前两组 Go 命令从仓库根执行；路径专项命令可从任意工作目录执行。

```bash
# 1) 编译与测试
go build ./...
go test ./...

# 2) 格式与静态检查
gofmt -l cmd internal services tools      # 期望输出为空
go vet ./...

# 3) 网关配置路径：仓库相对路径以项目根为基准，绝不以当前目录为基准
MAAS_GATEWAY_PROJECT_ROOT="/abs/path/to/repo" /abs/path/to/repo/bin/gateway -config config/config.dev.yaml  # 期望：解析后启动
/abs/path/to/repo/bin/gateway -config config/config.dev.yaml                                               # 期望：从可执行文件位置发现项目根并启动
/abs/path/to/repo/bin/gateway -config "/abs/path/to/repo/config/config.dev.yaml"                            # 期望：绝对值兼容通过

# 4) loadgen 产物目录：在任意工作目录运行都必须落到绝对路径
cd / && /abs/path/to/loadgen -url http://127.0.0.1:9 -model m -duration 1s -warmup 0s
# 期望首行：[loadgen] 产物目录（绝对路径）: <绝对路径>
/abs/path/to/loadgen -out-dir out ...    # 期望：-out-dir 必须是绝对路径
```

PowerShell 脚本另需做语法解析校验（本机 PowerShell 5.1 下读取文件时必须显式指定 UTF-8，否则中文会被按 GBK 解码而误报语法错误）：

```powershell
$text = [System.IO.File]::ReadAllText($p, [System.Text.Encoding]::UTF8)
[void][System.Management.Automation.Language.Parser]::ParseInput($text, [ref]$tokens, [ref]$errors)
```

## 6. 审计结论与剩余风险

| 检查项 | 结果 |
| --- | --- |
| `go build ./...` | 0 错误 |
| `go test ./...` | 全部通过 |
| `go vet ./...` / `gofmt -l` | 0 |
| PowerShell 脚本语法解析 | 24 / 24 通过 |
| CI 跨设备路径守卫（本地模拟） | 0 命中 |
| CI 必需文件清单 | 18 / 18 存在 |
| 网关路径端到端 | 无项目根环境变量时，仓库相对值经可执行文件位置解析通过；显式项目根与绝对配置值也通过 |
| 产物目录端到端 | 从任意非项目目录运行仍落到解析后的绝对位置；相对 `-out-dir` 被拒 |

**剩余风险（需人工确认，未自动处置）**：

1. 当前工作区最外层目录名含中文、空格和括号，不符合仓库建议名 `maas-smart-gateway`；不影响脚本运行，但该目录由当前工作区管理，本次不在运行中强制改名。
2. 脚本已做语法与路径定向校验；未运行需要真实 llama.cpp 模型的长时间压测用例。
