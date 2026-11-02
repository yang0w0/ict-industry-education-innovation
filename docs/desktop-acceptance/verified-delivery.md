# Desktop 0.2.0 已验证内部候选

本页提供已受测候选的下载与证据入口。受测源码为 5c07abf3a639e7a68161248c6f6b4878c88a7956，文档补充为 970edd4ddaa3aff29a09a8329159953066c6bf10。main 集成包含主线已有修复，集成后的验证另行记录，不将原候选包冒称为 main 的重建产物。

## 安装包

| 产物 | 大小（字节） | 下载入口 |
|---|---:|---|
| Windows 便携包 | 65,489,963 | [Windows CI 产物](https://github.com/ch15-55/ai-semantic-cache-gateway/actions/runs/41414370260/artifacts/13127351780) |
| Windows 安装器 | 46,530,975 | [Windows CI 产物](https://github.com/ch15-55/ai-semantic-cache-gateway/actions/runs/41414370260/artifacts/13127351780) |
| Linux 服务端 | 17,224,303 | [Linux CI 产物](https://github.com/ch15-55/ai-semantic-cache-gateway/actions/runs/41414370260/artifacts/13127470575) |
| 独立 CPU 引擎 | 13,588,592 | [CPU 引擎 CI 产物](https://github.com/ch15-55/ai-semantic-cache-gateway/actions/runs/41414370205/artifacts/13126254150) |
| 独立 L3 资源 | 301,340,931 | [L3 CI 产物](https://github.com/ch15-55/ai-semantic-cache-gateway/actions/runs/41414370432/artifacts/13126748706) |

完整包名、SHA256 和后续运行验证见 [候选清单](verified-delivery.json)。下载需要相应仓库访问权限，并受 CI 产物保留期限制。大安装包及模型资源不提交到源码 Git。

## 实际验证

- [桌面与安装](https://github.com/ch15-55/ai-semantic-cache-gateway/actions/runs/41414370260)：72 项桌面自检、6 个原生场景、42 张 WPF 控件渲染图，以及 Windows/Linux 安装、历史和卸载流程。
- [本地 CPU 模型](https://github.com/ch15-55/ai-semantic-cache-gateway/actions/runs/41414370205)：8 项检查通过。
- [独立 CPU L3](https://github.com/ch15-55/ai-semantic-cache-gateway/actions/runs/41414370432)：9 项场景通过。
- 本次交付复核的 5 个包和 272 项文件摘要全部匹配。

构建时封存的引擎及资源 manifest 可能标记尚未运行验证；后续成功状态由独立运行回执证明。不能为更改状态而改动包字节或哈希。

## 范围与限制

该版本为内部候选，未发布 release。租赁服务器及真实双机网络尚未部署验证；人工交互、物理屏幕截图和实际 OS 高 DPI 尚未验收。可选 HTTP connector 的鉴权契约缺口保留，失败探测不得标记模型就绪。

正式 D/O runner 与有效准入未部署，默认禁止执行。主动停止场景原有 performance_valid=false 保留。L3 正确性使用显式 15000ms 预算，默认 45ms 的超时安全回源案例不构成性能通过。两条 512-token 的 TPOT 样本是含 logprobs 开销的接收时序估算，不是 50%/30% 性能验收或 GPU 性能证明。

操作入口：[评委操作单](guides/judge-quickstart.md)、[本地模型](guides/local-models.md)、[标准准入](guides/standard-admission.md)。
