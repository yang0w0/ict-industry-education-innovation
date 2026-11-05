# 独立 CI 执行与审阅交接

状态：候选 `5c07abf` 的桌面/安装 [CI41414370260](https://github.com/ch15-55/ai-semantic-cache-gateway/actions/runs/41414370260)、真实 CPU 模型 [CI41414370205](https://github.com/ch15-55/ai-semantic-cache-gateway/actions/runs/41414370205) 和独立 L3 [CI41414370432](https://github.com/ch15-55/ai-semantic-cache-gateway/actions/runs/41414370432) 均实际成功；72项桌面自检、6个原生场景、42张渲染图、本地模型8项及L3九项场景均绑定该候选。原失败运行保留。当前正式压测机器没有运行本页构建、打包、截图或端到端命令。候选只用于内部审阅，不发布正式 release、不合并或部署原环境。

| 实际轮次 / 源码 | 已观测结果 | 保留的失败与限制 |
|---|---|---|
| 1 / `214326e` | Windows WPF 编译、自包含发布与 Inno 安装器构建成功 | self-check 启动异常且未生成JSON；Linux源谱系11项中10项在基线tree核验失败，其他Go检查被旧fail-fast跳过。原日志保留 |
| 2 / `4e28721` | Windows self-check 50/50、安装/同版本升级/卸载退出码均0；Linux Mock、manager及结构检查实际通过 | Linux源码12项中10项因 `.git` 遍历校验失败；旧loadgen诊断overflow测试暴露时序不确定性。不能宣称此轮服务端交付通过 |
| 3 / `f11f4aa` | Linux源码完整性14/14、loadgen/Mock/manager及结构检查通过；源码ZIP实际生成 | 服务端打包在test-only模块许可源码缺Dir时停止；Windows实际UI暴露只读ProgressBar绑定初始化异常，未获完整场景 |
| 4 / `df82455` | Linux实际安装包构建成功，独立安装及健康成功；Windows真实UI任务创建并生成连接/配置/Mock前三页 | 实际请求全HTTP400、TTFT样本为0，Linux工作流与Windows实时面板均失败；前三张RTB主区透明/黑、实际宽度约1028，不能按requested字段宣称1366通过。未完成源ZIP重建及完整7页流程 |

四轮日志、回执和旧失败图片保留。第 5 轮将验证实际Pascal模型注册与readback、M11真实POST/GET契约、失败取证finally，以及真实窗口背景/outer-client-PNG尺寸/alpha门禁；源码修复存在不代表该轮已运行或通过。Windows早轮成功包不能替下一源码版本的完整回执。

首次工作流尚未进入默认分支时，不能依赖 `workflow_dispatch` 在 Actions 页面可见。由主控统一将本次**完整工作树**提交并 push 到已授权的 `feat/desktop-acceptance*` 功能分支，即触发 “Desktop acceptance candidate packages”；同名前缀 head 的相关路径 PR 也触发。已有工作流可见后再用手动入口。没有授权推送 main、发布 release、自动合并或部署现环境。

所有作业固定 GitHub hosted Windows/Linux，一律 `contents: read`，不传 secrets、不用 `pull_request_target` 或 self-hosted runner。fork PR 按不可信源码处理，产物不自动成为可信正式交付。不要只打 `git archive HEAD`：新增 WPF、管理服务、工作流、脚本及原 loadgen 工作树快照都须纳入；原共享源码和冻结证据只读。

push/PR 默认运行 `before` 原生UI场景，**不依赖** `workflow_dispatch capture_ui=true`。后者只控制另一个初始页Win32截图工具。实际UI场景在Windows hosted上编译并启动本作业独占Go网关/manager/Mock/loadgen，通过真实链路执行配置、参数、实时、请求详情、停止归账、导出与新桌面进程历史；不能把它冒称Linux包与Windows客户端双机验证已完成。

矩阵配置为窗口outer 1366×768 DIP、1920×1080 DIP，以及1366×768 DIP的144 render DPI。应用记录GetWindowRect/GetClientRect、实际窗口DPI、实际viewport DIP及PNG像素；helper独立读取PNG尺寸与全部像素alpha，核outer/client/render换算，透明或尺寸不符即失败。PNG是实际client区域，含原生窗框时不应硬称PNG也等于outer尺寸。144 render DPI不是操作系统150%缩放验收；真实OS高DPI和键鼠操作仍需另验。

RTB图片明确是实际WPF控件渲染，不冒称屏幕截屏。`before`实图由主控查看后才允许美化及`after`；本轮没有预造after图片。UI截图和失败截图分别保留，功能失败时不生成成功界面。工作流不访问当前压测服务。大包、常规小证据和`routecache-windows-ui-before-<run_id>`分别上传，保留14天；包版本/大小/SHA打印到日志及step summary，可先查看小回执。

隔离主机手动构建入口（工具固定版本见 `deploy/acceptance/tools.lock.json`）：

```powershell
# Windows，仅独立构建机；OutputRoot 为源码树之外的新绝对目录。
./deploy/acceptance/build-desktop.ps1 -OutputRoot <absolute-new-output-root> -IsolatedBuildHost
```

```bash
# Linux，仅独立构建机；源码内定位自动基于脚本路径。
ROUTECACHE_ISOLATED_BUILD=1 bash deploy/acceptance/build-server.sh /absolute/new/output-root
python3 deploy/acceptance/package-source.py --source /absolute/source-checkout --output /absolute/output/routecache-source-0.2.0-candidate.zip --isolated-build-host
```

Windows 评委运行不需要上述工具；Linux 评委安装用预构建 tar.gz 的 `install.sh`，不拉源码现场编译。构建日志、包摘要和运行回执须来自同一候选。

## 无 `.git` 的源码 ZIP 重建

源码 ZIP v2 同时包含 `routecache-source/`、`SOURCE-MANIFEST.json`、`SOURCE-DIFF.patch`、`SOURCE-BASELINE.tar`、`SOURCE-BASE-COMMIT.bin`。补丁从原基线到实际候选字节生成，涵盖新增、删除、二进制及真实行尾变化；不让 Git 的 clean 过滤隐藏 CRLF/LF 差异。保留基线只用于核验谱系，构建使用完整候选目录。

先从可信 CI 作业日志/独立传递的 `source-package.json` 获取 **ZIP SHA256 和 source_manifest_sha256**。使用操作系统的 `sha256sum` 或 `Get-FileHash` 校验整个 ZIP，确认后再执行包内代码。不能从同一未经验证的 ZIP 自取摘要并称为可信；manifest SHA不是发布者数字签名，本轮 `publisher_signature=not_provided`。

解压后在隔离 Linux 构建主机执行（需要固定 Go、Python3 与 Git 工具，但不需要源码目录含 `.git`）：

```bash
export ROUTECACHE_SOURCE_MANIFEST_SHA256=<externally-obtained-64-hex-manifest-sha256>
python3 /absolute/extracted/routecache-source/deploy/acceptance/verify-source.py --source /absolute/extracted/routecache-source --receipt /absolute/new-output/source-verification.json --isolated-build-host
ROUTECACHE_ISOLATED_BUILD=1 bash /absolute/extracted/routecache-source/deploy/acceptance/build-server.sh /absolute/new-output/server-build
```

Windows 重建时先 `$env:ROUTECACHE_SOURCE_MANIFEST_SHA256='<external-sha256>'`，再执行解压候选目录的 `build-desktop.ps1`。没有外部锚、源文件/补丁/基线被修改、补丁不能重放或新增未登记源文件时明确失败。校验重新计算原 commit/tree/blob 身份，在新的临时目录实际应用补丁并逐文件比对；不会相信任意 `verified` 字段。普通 Git 构建也实读 dirty/new 文件摘要。

谱系14项已在第3、4轮通过，源码ZIP已实际生成。无 `.git` 重建四个Linux程序及二进制SHA比对已编排，但第4轮因前面的实际HTTP400工作流失败而未执行；仍待后续真实回执，不能由单元测试推断。归档 tar/ZIP整体字节复现和发布者数字签名均不自动主张。

交给下一位独立审阅者的可复制提示词：

```text
请只读审阅 RouteCache 0.2.0 桌面验收候选源码和实际 CI artifacts。先核对源码清单、原 loadgen 来源、完整diff（包含新增文件）、包版本/平台/大小/SHA256及CI原始日志；缺失和失败必须保留。确认没有修改原压测目录、协议或证据，没有占用当前模型/GPU/向量库/端口。检查 WPF 原生产品流程、真实指标口径、幂等与恢复、停止排空/封存、独占资源门禁、模型凭据保密、独立Mock四预设及安装升级卸载归属。只在已确认的独立主机执行必要针对性验证；不得在当前压测机编译/预览/打包。实际走双机连接→输入→Mock/真实任务→图表→停止排空→导出→重启历史，出具逐项证据和未验证列表。自定义/Mock/回放不自动给正式D/O PASS。缺少实际包/截图/运行回执时直接标未交付，不能因脚本齐全判通过。本轮不合并，不部署现压测环境，不发布release。审阅后给出最小修复清单和下一步执行提示词。
```
