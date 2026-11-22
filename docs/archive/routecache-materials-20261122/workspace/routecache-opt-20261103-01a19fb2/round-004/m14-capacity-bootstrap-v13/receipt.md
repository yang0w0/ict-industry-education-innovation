# M14 capacity fixture v13 回执

仅改 `tools/loadgen/acceptance_capacity_test.go`。v12原文件及其独立 peak202/挂起清理负结果均保留；生产 timer/容量/协议900/120、M8/M11和两份已冻结 token 文件未改。

时限核查：原 client.Timeout=0、Dial=5s、请求=12s、fixture外层=15s，无独立 readiness 截止；独立失败约发生在12.04s。因此不能把 peak202 归因为“12s小于0.5–1.5s TCP尾”，具体原因仍未证。

fixture 改动：同一真实 loadgen client 先用既有 `warmTraceConnections` 在10s内准备300条连接；healthz bootstrap 不进 measured rows/current/peak。随后仍跑原601条、300 workers、10s send window、12s request timeout，并明确等待全部300 handlers或10s readiness失败。fixture外层30s容纳连接准备与回放，非生产时限。

ready成功后幂等release；失败先release并取消受控请求。统一清理先release/cancel，再关闭自有连接和 httptest.Server，避免 Close 等待被屏障扣住的 handler。严格 rows601、身份/一次HTTP尝试、完整归账、server peak==300 和半开区间上限断言保留。

验证：
- 窄测 PASS：真实 measured rows601/peak300；仅1/2 handler到齐的确定性 readiness失败后，重复release、取消、server/client关闭并确认handler归0；六类半开边界全过。
- 修后完整 `go test ./tools/loadgen -count=1 -v -timeout 90s` 只执行一次，PASS 2.885s，101顶层/36子用例，无失败。
- 初次 fixture 参数提取曾有 int64/int 编译错误，已修；原失败日志与修后日志分别保留，没有覆盖。
- `git diff --check` PASS。冻结源码 SHA256 `22399aab94cdf216e0c5f1a3d380aa474c75862105289edc15c36679f2435ae3`；v12增量 patch SHA256 `3cadd322871f1425537c37736fc0c3d03775a97fa28c37f516a36c008f9501ef`；完整身份见 `source-freeze.json`。

未构建 Gateway、未发压或运行原生 AIPerf。fixture准备/截止不是性能达标证据，v12负结果不被本次通过覆盖。

后续执行提示词：基于冻结源码创建 version13 新 Go buildseal，独立单跑原真实300 case与未到齐清理回归，核实rows601/peak300及无遗留handler；保留v12负证据，禁止改生产口径或通过重跑挑绿。
