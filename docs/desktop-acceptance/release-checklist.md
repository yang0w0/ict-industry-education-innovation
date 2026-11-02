# 0.2.0 候选交付与验证清单

已实际执行五轮 hosted CI。第五轮提交 `e06a4cc` 已生成三个包并通过 Windows 非交互安装、自检及 Linux 网关→Mock、停止归账、重启历史、升级卸载；**整轮仍失败**：无 Git 重建的回执目录归属错误，WPF 窗口内容尺寸校验失败。完整七页及美化前后截图尚未取得，不能宣布完整验收通过。详细负结果见 `guides/ci-handoff.md`、`validation-status.json` 和对应 Actions 原始日志。当前压测机器始终只做低资源源码工作。

| 用户交付项 | 当前材料 | 必须取得的实际证据 |
|---|---|---|
| Windows x64 安装包及便携包 | WPF 源码、Inno 脚本、自包含 publish/ZIP 流水线 | `*-setup.exe`、`*-portable.zip` 实际文件 |
| Linux x64 服务端安装包 | 四程序构建、独立安装/启停/健康/升级/卸载脚本 | 实际 `.tar.gz`，解压安装成功且无需源码编译 |
| 版本/平台/大小/SHA256 | 工具版本锁、真实产物清单生成器 | `desktop-packages.json`、`server-packages.json`、外部 SHA256 清单 |
| 界面截图 | 原生 WPF PrintWindow 截图脚本 | 1366×768、1920×1080 的真实窗口 PNG，人工查看实际布局；Mock 实时页须另验 |
| 实际验证回执 | Windows self-check/安装验证、Linux安装与Mock网关链路验证 | 成功或失败的原始日志及 JSON；保留失败，不改写为通过 |
| 一页评委操作说明 | `guides/judge-quickstart.md` | 随实际包复核按钮名称、连接路径和文件名 |
| 服务端/模型接入说明 | `guides/server-install.md` | 独立主机安装、手动模型ID回退、经网关流式验证回执 |
| 指标及报告样例 | `metrics.md`、`sample-report.json` | 实际封存报告；示例标 illustrative_only，不是观测值 |
| 源码diff/来源/依赖许可 | `source-provenance.json`、源码/完整diff打包脚本、`dependencies.md` | 当前树源文件SHA、含新增文件的diff、实际下载依赖许可；项目再分发许可待确认 |
| 独立审阅 | 待另一个审阅者接收候选源码及回执 | 审阅意见和针对性重验；本轮不自动合并、不部署到现压测环境 |

## Hosted CI 已编排范围

工作流 `.github/workflows/desktop-acceptance.yml` 已通过 `feat/desktop-acceptance*` 功能分支 push 实际触发；相关路径 PR 同样支持，无需先合并 main。保留手动入口，不自动部署或发布 release。固定 commit 的 GitHub Actions 在 Windows 和 Linux 独立 hosted runner 上执行，`contents: read`，不传模型密钥。

Windows：restore → WPF build → 自包含 publish → 安装 EXE/便携 ZIP → 53 项 self-check → 安装/同版本升级/卸载 → 独立 Go 网关/Mock 全流程原生 UI 场景及新进程历史。第五轮至安装步骤实际通过，后续 UI 尺寸校验失败；只验证了较早版本的前三页，不能代替七页与高 DPI 验收。

Linux：既有 loadgen/Mock、管理层及结构门禁针对性测试 → 四个静态程序 →服务端包 →独立 Mock 安装 →真实 HTTP 任务、幂等开始/停止、SSE重连、忙碌拒绝、排空/报告 →重启查历史 →保留配置数据的升级与卸载 →源码及完整diff包。每个检查实际执行后才生成成功回执，失败日志也上传。

## 仍须独立验证

- 在评委实际 Windows 环境双击、连接、输入/导入、参数错误反馈、开始、页面切换、真实图表悬停/范围/图例、停止排空、导出和重启查历史。
- 1366×768/1080p、高 DPI、键盘操作、断线恢复、重复点击、关闭活动窗口的各分支与状态恢复。
- 四个 Mock 预设确实改变后端响应时间/工作量，报告记录参数；不把观测差异升级为大模型性能结论。
- 上游发现不支持后手动模型 ID、密钥不泄漏、经网关流式探测、真实模型重启后的路由恢复。
- 中断/超时/丢失终态/写盘失败的封存拒绝、跨进程锁、原任务未知时保留租约并拒绝新负载。
- 新版本升级而非同版本重装、升级失败回滚、用户修改过程序/服务文件的保留行为、保留数据后的重新安装。
- 已批准标准 D/O 对照的准入集成；未集成时保持关闭，不伪造冻结验收结论。

## 外部阻塞

已有合法 Git 凭据确认仓库及 Actions HTTP200，并已实际运行独立 hosted CI；较早 GitHub App404 不代表仓库不存在。当前机器仍在正式压测，不允许本机编译、UI预览、打包或端到端执行。真实系统高 DPI、人工键鼠/安装交互、跨 Windows/Linux 双机及外部真实模型环境尚未验证。当前真实 token TPOT 未实现，Mock 默认仅 L1/L2，L3 依赖未安装；标准 D/O 与共享资源真实启动保持禁用。项目根许可文件缺失，公开再分发资格尚待维护者确认。
