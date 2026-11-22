# RouteCache Gateway

当前本地工程候选：**DG22＋P / NOT_ACCEPTED**，版本 `routecache-final-dg22p-20261106-pending`。默认构建和启动以 [最终工程入口](deploy/final/README.md)及 `config/config.final.acceptance.yaml` 为准。B24 保留为固定比较与回退基准；`online_epochs` 已排除。两个远端的正式默认版本仍保持 B24，最终发布须等待必需验收通过。

[完整最终验收表](../../../../../deliverables/final-engineering/ACCEPTANCE.md)列明已通过的工程检查、完整历史指标、尚未运行的必需验证及预算/资源阻断；它不把候选当作最终发布。

本源集将冻结源码、未提交差分及 P parser overlay 恢复为直接可构建的完整实现，包含 Go 固定依赖、脱敏配置、真实 CPU L3 与双 Mock 部署入口、源码/配置/二进制绑定以及 [原生 AIPerf 复现入口](tools/final-acceptance/README.md)。所有入口按自身文件定位仓库根，不依赖作者的本机路径或现成二进制。

```sh
python deploy/final/build.py --output output/final-build
python -m unittest discover -s deploy/final -p test_entrypoints.py -v
```

部署、Go1.27.1与外部资产要求、Windows race工具链参数、B24恢复命令均见 [入口文档](deploy/final/README.md)。部署默认只生成计划；正式服务与压测由统一控制入口按冻结的预算和资源条件串行执行。

| 验收对象 | 当前结论 |
| --- | --- |
| 完整源码恢复 | 历史133个生产输入和两个 P overlay 按 SHA256 核对；可构建 |
| 新源码普通单测 | 全包通过；后续夹具与调度验收测试另作对应回归 |
| 核心并发/race | 核心包真实 race 已运行；工具链和夹具修复收据见最终验收证据 |
| 最终 G 的 C32 600秒对照及独立稳定性 | NOT_RUN，不能移植历史成绩 |
| 最终 C64、连续资源容量、真实停止时延 | 待统一计划和资源/预算准入；未通过 |
| 真实 PPU/Qwen27B 生成性能 | 无可用已授权后端，BLOCKED；既定排除的硬件测试不扩展 |
| 最终提交与双仓库推送 | 必需验收尚未全部通过，未发布 |

历史有效证据仅为**一次固定 Mock C32 D→G、每臂600秒**。D不经过网关；G为 DG22＋P 全缓存。它与默认 B24 不是同一实现。

| 历史指标 | 直连 D | 网关 G | G相对D |
| --- | ---: | ---: | ---: |
| TTFT 均值/P50/P95/P99，ms | 553.526373 / 245.786000 / 966.642030 / 990.860688 | 301.456006 / 320.528350 / 481.541585 / 499.496855 | 均值降45.54%；P50退化30.41%；P95降50.18%；P99降49.59% |
| 全请求TPOT 均值/P50/P95/P99，ms/Mock工作单位 | 21.378967 / 12.333480 / 38.910632 / 39.532704 | 13.056022 / 13.607784 / 23.996452 / 24.450757 | 均值降38.93%；P50退化10.33%；P95降38.33%；P99降38.15% |
| 成功 RPS | 19.615442 | 33.298011 | 提高69.75% |
| 原生输出工作单位/s | 977.577335 | 1688.745185 | 提高72.75% |
| 完成/发出请求；错误/超时/取消 | 11807/11807；0/0/0 | 20028/20028；0/0/0 | 完整分母保留 |

TPOT含单帧HIT回放的零值，单位为ms/Mock工作单位，不能解释为真实模型生成速度。P50退化来自快节点MISS真实变慢及分布中位位置变化；guard只在启动fit/cal阶段学习，约61秒后保护过期并正常回退。持续更新候选真实性能专项失败，ABBA未运行，停止控制13/13仅是离线验证。新版本的正式目标仍为相对同期D：TTFT P99降低至少40%、全请求平均TPOT降低至少30%；并非所有延迟分位都改善。

接口与工程契约见 [模块总纲](https://github.com/yang0w0/ict-industry-education-innovation/blob/56ab00493a20b373c959d0f7fc1b95864b3013c5/docs/INTERFACES.md)、[配置](docs/interfaces/config.md)、[缓存](docs/interfaces/cache.md)、[调度](docs/interfaces/routing.md)、[接入](docs/interfaces/api.md)。历史失败和23份归档及恢复映射保留于原证据根；本候选不清理、不改写历史结果。
