# M14 capacity half-open v12 回执

仅修改 `tools/loadgen/acceptance_capacity_test.go`。原 HEAD 字节与 SHA 已归档；既有两份 token 文件仍与前次冻结 SHA 相同。未修改生产计时、TPOT、请求、默认开关或 AIPerf。

测试 helper 保留全部行和 start/end 边界，显式拒绝 end<start；同时间戳先合并 delta，再检查半开区间占用和上限。零长区间净贡献0，相接不虚增峰值，真实超限仍报错。原601行、worker/HTTP身份、完整归账和服务端 peak==300 断言全部保留。

证据：
- 原重建算法抽为 helper 后，直接 zero-only fixture 确定性 RED：exit1，active=-1；`baseline-zero-red.log` 和对应 baseline-red 源码保留。
- 修后 zero-only/mixed/touching/overlap/invalidreverse/disjoint 六类边界及真实300测试 PASS：`halfopen-boundaries-and-300.log`。
- 修后只执行一次完整 `go test ./tools/loadgen -count=1 -v`，PASS，2.836s，100顶层/36子用例，无失败：`full-loadgen-once.log`。
- `git diff --check` PASS；源码冻结 4413B，SHA256 `714c4f5a0e462d6dd3b63986e89d4c05ca33a47543d7fad247b8bf193f842345`。patch SHA256 `9fb237a47cb85ee745bc88f63638338c7a0a463a944e1ebe1cce3b4c12b10770`，见 `source.patch` / `source-freeze.json`。

candidate11 原失败日志没有逐请求 rows，故本修复不证明上次实际由零长区间触发。candidate11源/二进制/失败日志未改；未构建 Gateway 或发压，本回执不证明性能主指标达标。

后续执行提示词：以本冻结测试文件和已冻结 token/source 输入生成 candidate12 新 buildseal，保留 candidate11 全部身份和负结果；按本轮授权继续验收，主指标保持原生 AIPerf 原口径。
