# 合并前 E2E 功能门

当前阶段：本线 adaptive P1 已封存并完成离线正负例验证，等待双方明确窗口；原生集成实跑 NOT_RUN。原库、缓存主线、路由主线均只读；本目录保存私有副本及证据。原生 Goal 已登记，尚未完成；连续三轮缺少本线明确排他交接，已标记 blocked，见 BLOCKED-AUDIT.json。窗口负责人签发交接并恢复本 Goal 后，直接按既定入口运行。

受测集成源码来自 `evidence/INTEGRATION-v7.json` 的 1234 项输出 map，本线只修改 `tests/p1-routing.ps1`、`docs/interfaces/tests.md`，差异与前后SHA在 `evidence/probe/`。`GO-SHA256.json` 的 495 项 Go/go.mod/go.sum 与已通过的集成构建收据一致；493 个 Go 文件与真实 directed race 收据一致。最终 `FILES-SHA256.json` SHA256 为 `c6c806fb0e7101d59c2f999edf69025587de2835dea07fe3661144ad50bbf4ec`。`inputs/tested-source.zip` 逐文件回读校验，SHA256 为 `ab5f42b906a75d19c7221337e0010454228959046266748f6c827fd8742b008b`。

- Gateway SHA256：`c9e20e944ad8fdcf2fec440e5a4ac5e3e089531f8979692c115f56d482898abe`。
- Mock SHA256：`0d31b83b006b2830c8631bc0b60654cec58813d03de655ce23cbaacc59309490`。
- SDK：CPython3.12 win_amd64，OpenAI1.109.1，17 包/1357 文件。原 ZIP SHA256 `f6af7fa3ef9513ae003f1ab76b3d8c101a120702ee4291c07f54e4d4c8ba003f`；逐文件 map 和真实 import/version 证据在 `evidence/sdk/`、`SDK-VERIFIED.json`。包不安装到共享环境，运行禁写 pyc。

## 已复算与失败归类

`HISTORICAL-MATRIX.json` 直接解析所留原始 RESULT/log；用 `python -B audit.py` 复算。

| 来源 | 退出 | 原始结果 | 结论边界 |
| --- | --- | --- | --- |
| v6 repository-e2e-02 | 1 | 结构/P1/P2/P4/SDK 失败，其余通过 | 归档缺支持文档、可信代理/collector 夹具与 SDK 依赖问题；保留原失败 |
| v7 repository-e2e-03 | 1 | 仅 P1 失败；P2/P4/SDK13 及其余门通过 | 60 BYPASS 通过；固定 A 基线1/20、扰动后1/20，下降判据缺有效暴露 |
| 集成 INTEGRATION-v7 | 复用原收据 | 全量 Go/构建/结构及定向真实 race 通过 | 本线逐文件绑定，尚未实跑集成 run-all |

`evidence/original-e2e-02/`、`original-e2e-03/` 留原失败原件副本；不会把夹具问题定性为已证实产品回归，也不把尚未运行的探针写成通过。

本线另过 Python AST、PowerShell解析、私有副本 `go mod verify` 和 SDK17包真实import/版本/路径核对。`probe_fixture.ps1` 全部拦截 HTTP 和 sleep，用实际P1脚本验证A/B高接流节点两项迁移正例exit0，以及“不迁移”“混入一个HIT”两项负例exit1；60请求、900ms注入目标与恢复目标也核对。证据 `evidence/probe-offline/RESULT.json`，这是离线判据验证，未连接原生服务，不能视为E2E通过。

## 可移植入口

以下从本目录或任意目录均可调用；Python 必须为 CPython3.12 Windows64，Go 为1.27.4。以解释器/Go 的绝对路径传入，不依赖工作目录，不需要联网安装。目录可复制迁移，所有执行路径从脚本位置推导。

```powershell
& $Python -B "$Bundle\gate.py" verify --python $Python
& $Python -B "$Bundle\audit.py"
# 只有两主线明确交接并生成绑定版本的 WINDOW-GRANT.json 后才执行：
& $Python -B "$Bundle\gate.py" run --python $Python --go $Go --grant "$Bundle\WINDOW-GRANT.json" --cache-window $CacheWindow --routing-window $RoutingWindow
```

`prepare.py` 是初次只读归档/集成导入工具（本目录已执行，不得重复覆盖）；`seal_local_probe.py` 已基于原封存v7ZIP验证本线仅两项非Go变化并保留patch。`adopt_probe.py` 是新建私有副本摄入未来外部真实封存件的备选工具，不用于覆盖当前候选；要求 QUALIFIED、EXPORT、ZIP 及两项 delta 全部吻合。`gate.py verify` 重新核对源码/Go/模块/二进制/原收据/SDK 字节，`freeze` 已生成受测源码 ZIP 并逐项回读校验。

实跑入口在 `WINDOW-REQUEST.md`。授权收据须记录两主线明确交接，或项目协调方明确签发给本线thread ID的交接文件及其SHA，并绑定同一 source map/binary、请求 SHA 及有效期。只看到 RELEASED 或 ETA 不足以运行；其他已登记专线的窗口也通过 `--peer-window` 或grant的peer_windows加入检查，HELD_BETWEEN_PHASES等未释放状态不能开跑。REQUESTED/WAITING_FOR_GRANTED_HANDOFF为尚未开跑；启动前另读实际CIM编译/服务/发压进程，任一活跃资源进程均阻止启动。每份grant以其SHA独占创建消费收据，不能重复使用。控制器只在自己的 `performance-window.json` 写状态，不写原两线状态。服务只启动本线私有二进制，禁止接管现有实例。

配置沿用 v7 已通过身份/缓存/SDK 的完整夹具，只改本线 Gateway listen48090；L3关闭、trusted proxy仅127.0.0.1/32、普通/管理员key隔离、Mock metric model=mock。原 `run-all.ps1` 及 P2/P4/SDK 脚本字节保持。P1必须保留900ms扰动、严格流量下降和60BYPASS。run-all不加IncludeBenchmark；Go的CGO0降级如实保留，真实race通过来自绑定原收据。

控制器保留完整日志、PID、二进制/完整配置 SHA、run-all 退出码、10套件逐项结果、四服务关闭收据、端口空闲与运行后字节复核。任一套件缺失、退出非零、强杀、端口残留或源码漂移均不通过。超时失败也保留候选。

## 未测与集成下一步

尚待：两主线窗口明确交接、本线唯一一次新集成功能运行与结果交付。L3真实生命周期/启用组合、独立留出、双实例、性能配对与正式准入均不由默认run-all证明，归各负责人继续。

可直接复制给负责人：

> 请只读核验本目录 BINDING/HISTORICAL-MATRIX/SDK-VERIFIED、evidence/probe 和 WINDOW-REQUEST；本线P1修正与离线四例已经封存，所有Go/模块仍与原集成构建一致。两主线在各自目录写明精确版本与排他空窗交接，由本线私有副本跑唯一一次新集成run-all，交付source ZIP/map、二进制/配置SHA、退出与端口收据；复用现有Go/结构/race，保留全部原失败，不重复缓存侧同版本运行。本提示不授予性能或正式准入权限。
