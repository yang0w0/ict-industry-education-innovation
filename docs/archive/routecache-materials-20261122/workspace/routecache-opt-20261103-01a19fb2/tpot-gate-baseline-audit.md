# M14 TPOT gate 基线审计与最小修复

- HEAD：`2c4bdebb1a6efdbe46070e05ae35f86b4d6475ac`。原 `tools/loadgen/token_observation.go` 与 HEAD 原字节完全一致：9464B，SHA256 `bb25d09faf42f02092b9c1940d786fe505f78951e73fdcc033f50b689cc068be`，Git blob `6560fd9726088e6cd80fcb0c3878db2985873d54`；开工时两功能文件均无 dirty。
- `m11-head-static-gate-result2.log` 已复核：原 Guard 扫描干净 HEAD 生产 Go，exit 1，同样拒绝 M14 的 usage N−1 分母。此证据是既有测试 binary 的静态扫描，不能宣称完整 HEAD 编译/全测。首轮参数调用失败日志仍保留。
- M11 owner 确认 Join/Rel 都用原生 Windows 路径，无斜杠 bug；测试明确扫描全仓非测试 Go。`api.md:883–909` 要求唯一构造点，`tooling.md:47–49` 的后加观测公式造成既存冲突，责任属于 M14，非本轮 M11 标量变更。
- 无可跨模块复用的 `canonicalTPOT` helper；M11 `decodeMSFloor` 是私有实现。M14 已有 `Sample.TPOTMS`：`main.go:2687–2728` 由同一首末正文时钟和 usage 得出，`main.go:2408` 在测量完成后才调用 observer，`live.go:60–62` 已直接投影此值。
- 修复仅让 observer 在原严格 profile 资格门后校验 Sample/usage 计数一致并投影 `Sample.TPOTMS`，保留有限正值校验、缺测原因及原输出字段。未新增公式、未改 Guard/阈值/请求/默认开关或统计定义。旧手工 fixture 补齐真实调用已提供的测量值。
- 原源码 overlay 与修后源码均通过真实 SSE 确定时钟验证：正常 4 token 为 20ms/token，缺 usage/单正文均 unavailable。修后窄测 10 个顶层、25 个子用例通过，覆盖既有 stream/live 口径与无测量/计数冲突拒绝。原 Guard binary 扫描修后源码 exit 0：分母 2（唯一 1+白名单 1）、helper 引用 3、违规 0。
- 归档/patch/冻结 SHA/日志：`round-004/m14-tpot-projection-v1/`。source SHA256 `9cf6d628326081e23d6f940a484304cfab58d893ee073b67313e6ea283a2da1e`；test SHA256 `b72cc6c3122f4c91df56870a402e671897577cb2e692b44aae538f9aebb774ac`。源码已冻结。

未构建 Gateway、未发压、未运行原生 AIPerf；以上不证明性能主指标达标。

后续执行提示词：基于该冻结 patch 合入本轮统一 source/Go buildseal11，保留基线负结果，重新绑定源码与构建产物身份后再运行已授权验收；不改变原生 AIPerf 主指标或口径。
