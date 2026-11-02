# 独立 CI 执行与审阅交接

状态：工作流和命令已准备，尚未执行。当前压测机器不可运行本页构建、打包、截图或端到端命令。候选只用于内部审阅，不自动发布或合并。

首次工作流尚未进入默认分支时，不能依赖 `workflow_dispatch` 在 Actions 页面可见。由主控统一将本次**完整工作树**提交并 push 到已授权的 `feat/desktop-acceptance*` 功能分支，即触发 “Desktop acceptance candidate packages”；同名前缀 head 的相关路径 PR 也触发。已有工作流可见后再用手动入口。没有授权推送 main、发布 release、自动合并或部署现环境。

所有作业固定 GitHub hosted Windows/Linux，一律 `contents: read`，不传 secrets、不用 `pull_request_target` 或 self-hosted runner。fork PR 按不可信源码处理，产物不自动成为可信正式交付。不要只打 `git archive HEAD`：新增 WPF、管理服务、工作流、脚本及原 loadgen 工作树快照都须纳入；原共享源码和冻结证据只读。

默认不要求交互桌面截图。具备 Windows 交互会话时将 `capture_ui` 设为 true；截图失败保留原错误。最初截图脚本只覆盖初始连接页，不能代替七页实际操作和高 DPI 矩阵；真实 UI runner 补齐前对应项保持 pending。工作流不访问当前压测服务。Windows/Linux 大包与小型证据各自独立 artifacts，保留 14 天；包版本/大小/SHA额外打印到日志和 step summary，可先查看小回执而不在压测机器下载大包。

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

CI 运行谱系篡改用例，并从实际 ZIP 无 `.git` 重建 Linux 四程序，对比各二进制 SHA；归档 tar/ZIP 整体字节复现不自动主张。当前这些测试源码已经编排，执行结果仍以实际日志为准。

交给下一位独立审阅者的可复制提示词：

```text
请只读审阅 RouteCache 0.2.0 桌面验收候选源码和实际 CI artifacts。先核对源码清单、原 loadgen 来源、完整diff（包含新增文件）、包版本/平台/大小/SHA256及CI原始日志；缺失和失败必须保留。确认没有修改原压测目录、协议或证据，没有占用当前模型/GPU/向量库/端口。检查 WPF 原生产品流程、真实指标口径、幂等与恢复、停止排空/封存、独占资源门禁、模型凭据保密、独立Mock四预设及安装升级卸载归属。只在已确认的独立主机执行必要针对性验证；不得在当前压测机编译/预览/打包。实际走双机连接→输入→Mock/真实任务→图表→停止排空→导出→重启历史，出具逐项证据和未验证列表。自定义/Mock/回放不自动给正式D/O PASS。缺少实际包/截图/运行回执时直接标未交付，不能因脚本齐全判通过。本轮不合并，不部署现压测环境，不发布release。审阅后给出最小修复清单和下一步执行提示词。
```
