# Path and Naming Standard

## 跨设备路径政策

这是项目的强制性跨设备规则：**仓库内路径一律相对优先，禁止把某台机器的绝对路径写进仓库。**脚本必须从自身位置或显式项目根确定解析基准，不得偷偷依赖调用者的当前工作目录。运行时内部将路径正规化为绝对值，不等于在仓库中硬编码绝对路径。

### 1. 仓库内引用

- 文档链接、配置文件名、Docker 构建上下文内的 `COPY` 源、Go 包/模块路径等，应使用**仓库相对的可移植表示**。
- 用户面向的默认命令、配置项和脚本参数应优先接受仓库相对路径，不要求用户在每台设备上重写完整项目绝对路径。
- 文档中的命令可使用 `<project-root>` 占位符，不写盘符、用户名或某个人的克隆位置。
- 禁止提交例如本机盘符路径、`/Users/<name>/...`、`/home/<name>/...` 或网盘专有挂载点。

### 2. 运行时根目录

项目根只能来自两类稳定来源：

1. 显式提供且校验为绝对路径的 `MAAS_GATEWAY_PROJECT_ROOT`。
2. 从脚本或源文件自身位置推导出的项目根，例如 `$PSScriptRoot`、`BASH_SOURCE`、`__file__`。

不得以 `Get-Location`、`Path.cwd()`、裸 `pwd` 或进程的隐式工作目录作为项目根。

### 3. 输入路径与解析

- **项目内路径**可接受仓库相对值；必须以已确定的项目根为基准解析，不得相对当前工作目录解析。
- **项目外路径**（如产物根、Go 可执行文件、llama.cpp 与模型）如由环境变量指定，必须是绝对路径，因为它们没有唯一可靠的仓库内基准。
- 在真正读写文件、传给子进程或挂载容器之前，必须将路径正规化为绝对路径，必要时检查是否越出预期根目录。
- 含空格、中文或非 ASCII 字符的路径必须正常工作；调用子进程时要使用结构化参数列表或正确引号，不得手工拼接未转义命令字符串。

程序应拒绝空的必填值、不可访问值和非法越界值。日志只在排障需要时输出解析后路径，不把个人目录当作持久化配置或文档内容。

## 环境变量

| 变量 | 用途 | 要求 |
| --- | --- | --- |
| `MAAS_GATEWAY_PROJECT_ROOT` | 仓库根目录 | 可选（脚本可自推导）；一旦设置必须是可访问的绝对路径 |
| `MAAS_GATEWAY_CONFIG_PATH` | 本机私有配置文件 | 可选；可为绝对路径，或以项目根为基准的仓库相对路径 |
| `MAAS_GATEWAY_ARTIFACTS_ROOT` | 日志、报告和生成结果根目录 | 可选、绝对路径、仓库外优先 |

## 命名规则

- 新增目录和跨语言资源文件：小写 ASCII kebab-case，例如 `semantic-cache`。
- Go 包目录：小写单词，例如 `scheduler`；导出标识符采用 Go 规范。
- Python 模块：小写 snake_case；类采用 PascalCase。
- 配置键：小写 snake_case；环境变量：大写 snake case。
- 文档：`topic-purpose-vX.Y.md` 或 `yyyy-mm-dd-topic.md`；不要使用“最终版”“新建文件”“测试”等模糊名称。
- 实验：`exp-YYYYMMDD-NN-short-name`，汇总结果必须对应实验编号。
- 例外（只适用于**既有**内容）：`README.md`、`AGENTS.md`、`INTERFACES.md`、`CLAUDE.md` 等社区惯用名，以及已存在并已被报告或索引引用的目录（例如 `experiments/` 下早期的大写实验目录 `MOCK-*`、`ROUTING-*`、`ROUTECACHE-*`）保留原名；**不为统一大小写批量重命名既有文件与目录**。以上规则只约束新建。

## 路径实现示例

PowerShell：

```powershell
$projectRoot = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$configPath = [System.IO.Path]::GetFullPath((Join-Path $projectRoot 'config/config.dev.yaml'))
```

Python：

```python
project_root = Path(__file__).resolve().parents[1]
config_path = (project_root / 'config' / 'config.dev.yaml').resolve()
```

Go：

```go
configPath := userValue
if !filepath.IsAbs(configPath) {
    configPath = filepath.Join(projectRoot, configPath)
}
configPath = filepath.Clean(configPath)
```
