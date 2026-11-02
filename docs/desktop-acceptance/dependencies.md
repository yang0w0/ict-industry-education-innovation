# 依赖、资源与许可证说明

候选版本 0.2.0；此文件不是对外再分发授权证明。独立 checkout 根未发现项目 LICENSE/COPYING 文件，项目代码及继承资源的再分发许可仍需维护者确认；在此之前产物标为内部审阅候选，不自动发布正式 release。

| 组件 | 固定版本/来源 | 用途与随包情况 |
|---|---|---|
| .NET SDK | 10.0.403 | 仅构建机；不要求评委安装 SDK |
| .NET / Windows Desktop runtime | 10.0.14，win-x64 | 自包含随桌面包，不裁剪 WPF，包含原生 WPF 依赖 |
| WPF / Windows 控件 | .NET 10 对应版本 | 原生窗口、MVVM、原生绘图；无浏览器、WebView、Electron或第三方图表包 |
| Inno Setup | 6.5.3，下载文件 SHA256 `9345ee029faa0b7aed0818c3d5b227699ef9a496cce79e20c19eb9d6ef2e2c2d` | 仅隔离构建机生成桌面安装器；安装器含其标准安装/卸载代码，许可文本随包保留 |
| Go | 1.27.1 | 仅构建机；CGO_ENABLED=0 编译 Linux x64 四程序，无 Go 运行时安装要求 |
| Gateway 原有 Go 模块 | 根 `go.mod` + `go.sum` | 原版本不升级。实际下载模块的版本、许可全文及摘要由 CI 收集到 `licenses/` |
| Acceptance manager | 标准库模块，`services/acceptance-manager/go.mod` | 不增加数据库/Node/Python运行依赖 |
| Linux 平台组件 | Ubuntu 22.04/24.04 x64 的 Bash/systemd/coreutils/tar/find/OpenSSL/curl/CA 证书 | 系统前提，安装器检查。没有在包内伪称捆绑整套操作系统 |
| OpenSSH | 可用的服务端 SSH 与 Windows OpenSSH 客户端 | 双机连接的安全隧道前提；本包不修改 SSH 服务或系统安全策略 |

桌面发布目录保留所用固定 SDK 的 `LICENSE.txt` 与 `ThirdPartyNotices.txt`、Inno Setup 的 `license.txt`；服务端保留实际 Go 分发 LICENSE 及锁定模块根目录的 LICENSE/NOTICE/COPYING 类文件。某模块没有可识别许可文件时构建脚本停止并要求补齐许可证审计，不凭包名猜测许可。

新增 RouteCache 图标由 `deploy/acceptance/create-icon.py` 的原创几何绘图生成，不使用第三方图片、在线图标库或模型生成素材。没有私有字体、Web 字体或额外原生图表库。

上游官方来源：

- [.NET 10 官方发布元数据](https://builds.dotnet.microsoft.com/dotnet/release-metadata/10.0/releases.json) 与[自包含发布说明](https://learn.microsoft.com/en-us/dotnet/core/deploying/single-file/overview)。本包使用自包含目录以清晰保留运行库及原生依赖。
- [.NET runtime v10.0.14 许可](https://github.com/dotnet/runtime/blob/v10.0.14/LICENSE.TXT)、[第三方声明](https://github.com/dotnet/runtime/blob/v10.0.14/THIRD-PARTY-NOTICES.TXT)、[WPF 对应许可](https://github.com/dotnet/wpf/blob/v10.0.14/LICENSE.TXT)。
- [Inno Setup 官方历史下载](https://jrsoftware.org/isdl-old.php)、[不可变 6.5.3 release](https://github.com/jrsoftware/issrc/releases/tag/is-6_5_3)、[Microsoft winget 6.5.3 安装器摘要记录](https://github.com/microsoft/winget-pkgs/blob/master/manifests/j/JRSoftware/InnoSetup/6.5.3/JRSoftware.InnoSetup.installer.yaml)。
- [Go 官方下载](https://go.dev/dl/)；包内实际源码/二进制版本及来源摘要以构建清单为准。

未捆绑 Redis、Qdrant、Embedding、Reranker 或模型权重；轻量演示明确使用进程内 L1/L2 和关闭的 L3，不主张分布式缓存或语义缓存已接入。需要这些能力的正式环境应另按原项目批准的部署和资源准入流程安装，不能借该候选包绕过。
