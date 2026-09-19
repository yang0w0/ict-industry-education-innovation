# Path and Naming Standard

## 绝对路径政策

这是项目的强制性跨设备规则：仓库中不得出现用于运行、读取、写入、导入、挂载、生成或链接资源的相对路径。禁止的模式包括 `./`、`../`、裸文件名、依赖当前工作目录的 `Path.cwd()`、Shell 当前目录和容器隐式工作目录。

所有路径必须来自以下之一：

1. 已校验为绝对路径的环境变量，例如 `MAAS_GATEWAY_PROJECT_ROOT`。
2. 已校验为绝对路径的配置值。
3. 由上述绝对根路径与固定子目录名组合得出的绝对路径。
4. 语言运行时为当前源文件解析得到的绝对路径，且必须在启动日志中输出最终解析值。

程序启动时必须拒绝空值、相对值、不可访问值和根目录越界值。文档中出现路径时，使用 `<absolute-project-root>` 占位符或平台专用绝对路径示例，绝不假设克隆位置。

## 环境变量

| 变量 | 用途 | 要求 |
| --- | --- | --- |
| `MAAS_GATEWAY_PROJECT_ROOT` | 仓库绝对根目录 | 必填、绝对路径、可访问 |
| `MAAS_GATEWAY_CONFIG_PATH` | 本机私有配置文件 | 可选、绝对路径 |
| `MAAS_GATEWAY_ARTIFACTS_ROOT` | 日志、报告和生成结果根目录 | 可选、绝对路径、仓库外优先 |

## 命名规则

- 新增目录和跨语言资源文件：小写 ASCII kebab-case，例如 `semantic-cache`。
- Go 包目录：小写单词，例如 `scheduler`；导出标识符采用 Go 规范。
- Python 模块：小写 snake_case；类采用 PascalCase。
- 配置键：小写 snake_case；环境变量：大写 snake case。
- 文档：`topic-purpose-vX.Y.md` 或 `yyyy-mm-dd-topic.md`；不要使用“最终版”“新建文件”“测试”等模糊名称。
- 实验：`exp-YYYYMMDD-NN-short-name`，汇总结果必须对应实验编号。

## 路径实现示例

PowerShell：

```powershell
$env:MAAS_GATEWAY_PROJECT_ROOT = (Resolve-Path 'D:\absolute\path\to\maas-smart-gateway').Path
```

Python：

```python
project_root = Path(os.environ['MAAS_GATEWAY_PROJECT_ROOT']).resolve()
if not project_root.is_absolute():
    raise ValueError('MAAS_GATEWAY_PROJECT_ROOT must be absolute')
```

Go：

```go
projectRoot := os.Getenv("MAAS_GATEWAY_PROJECT_ROOT")
if !filepath.IsAbs(projectRoot) {
    return errors.New("MAAS_GATEWAY_PROJECT_ROOT must be absolute")
}
```
