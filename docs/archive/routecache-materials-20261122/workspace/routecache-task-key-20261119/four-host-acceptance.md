# RouteCache 四机配对验收口径

2026-11-19 · 真机试验前确认

1. **拓扑和配对。** 下一次大实验用四台物理独立回源机，每机一张 GPU、一个 vLLM 副本。逐台绑定主机、GPU UUID、进程 PID 和启动时间、模型及引擎配置、原生槽。直连与网关使用同四个副本和同一发压机，每一对按冻结计划顺序串行发起和排空。四组网关配置先核对 `prefill_cohort` 的双组约束。Mock 的 31/1/31/1 → 16/16/16/16 及 TTFT P99 1,182.49 → 585.54 ms 用于定位开场分流。旧 C128/C256 温态归档中，约 99% 的网关回源解码段与同卡副本重叠。四机需重测步间等待，按新的直连重算 40/30。[同卡重叠对账](../routecache-4030-audit-20261119/REPORT.md) · [分组控制试验](../routecache-4030-audit-20261119/four-host-checks/opening-controlled/summary.json) · 配对入口（原始记录路径 `../routecache-4030-audit-20261119/four_host_pair.py`）
2. **AIPerf 计时与峰值。** 保留同一发压机的单调时钟，以及原导出墙钟。逐请求对齐 credit 发放、实际发起、首个可见正文与终态，并复算峰值和 TTFT。C8 冒烟的 93 条直连有 38 条导出时间早于对应 credit，墙钟峰值 9，单调时钟峰值 8。新窗先确认主计时源和冲突处置，发现不一致时保留两套结果和原门槛判定。旧归档按原口径留存。两套时间线（原始记录路径 `../routecache-4030-audit-20261119/four-host-checks/local-smoke-with-reuse/pair/clock-replay.json`）
3. **温态证据。** 两臂预热覆盖同一模型、输出形态及批次范围，开始前确认空队列。每机按本机时钟封存首个发起至最后一个终态覆盖的 JIT 日志，记录采集域与进程身份。正式 D52 校验入口接收证据包内的 `inference-jit.json`，核对传输哈希、冻结计划、四端以及逐臂发起和排空边界。任一臂出现相交告警则温态项失败，缺观测则缺证据。四机跨主机的窗口关联须随新采集核对。校验器（原始记录路径 `../routecache-d52-latency-loop-20261118/acceptance/accept.py`） · 归档回放（原始记录路径 `warm-integration.json`）
4. **工作负载与结果。** 冻结首遍输入和种子哈希，保留开场、完整发起和排空，核对 50/50 输入与 NEW 误复用。以每对 D 为基线核验 TTFT P99、真回源 TPOT 均值及 P99、含排空成功 RPS 和正确性，点读候选另计实际两次权威读与上游尝试。四档正式结论以同一候选各三组成对记录为准。[40/30 口径](../routecache-d52-latency-loop-20261118/GOAL.md)

答辩用 C32 温态第二组时，回源 TPOT 均值 **17.97 vs 17.70 ms/token，差 0.27（约 1.5%）**，TTFT P99 **603.03 vs 391.52 ms**。**9.12 ms** 是长窗末尾约 18.7 秒的精确回绕段 P99。[四档温态对账](../routecache-4030-audit-20261119/REPORT.md) · [回绕归档](../routecache-d52-latency-loop-20261118/results/c64-pair600-b216-mtp3-20261118-a/c64-600-d9565e3c.md)

D52 观察端可用 `python -B analysis/jit_events.py --local <作业目录> <作业目录>/inference-jit.json` 生成回执，采集后随原 `fetch` 纳入传输哈希。离线读取移机日志时用 `--log-utc-offset-minutes` 指定原日志时区。四机运行器已有本地接线和分臂冒烟记录，四机真机还需这份口径下的逐台证据。日志观察器（原始记录路径 `../routecache-d52-latency-loop-20261118/analysis/jit_events.py`） · [分臂冒烟](../routecache-4030-audit-20261119/four-host-checks/split-arm-smoke/pair/comparison.json)
