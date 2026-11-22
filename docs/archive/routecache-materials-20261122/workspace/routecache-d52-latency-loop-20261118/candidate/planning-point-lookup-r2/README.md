# Planning 精确点读 G/G 短窗

本候选从冻结 `7ff7c98d` 构建，`ROUTECACHE_PLANNING_POINT_LOOKUP` 默认关闭。两臂运行同一个 Linux 二进制，使用同一首遍输入、种子和常驻模型。原 `de6b4565` 工件和历史回执继续保留。构建回执（原始记录路径 `local-verified/receipt.json`）

Stage1 只提供同围栏候选 ID。精确读取复用原向量准入，调用 Qdrant 1.15 的 `POST /collections/{collection}/points` 取 payload。要求返回成功状态、请求内唯一 ID、当前 profile 版本、明确空 session/evidence，以及有效存储和到期时间。沿用原任务、来源独立性、答案和租户围栏验证。选择两个来源以后按两 ID 再读，逐一核对原证明、时间和内容，在原 gate 中复检代际、取消、版本及两条期限，通过才发命中。Reset 使旧代际的当前查找结束。普通缺证、准入失败或点读失败回原 lookup，点读所花时间计入同一原截止时间。[Qdrant 1.15 点读规范](https://api.qdrant.tech/v-1-15-x/api-reference/points/get-points)

原报告对未执行 embedding 的 `rpc_started:null` 检查为字段缺失，会漏计快路径。新回执使用明确的 `planning_point_hit` 和实际正确 L3 响应确认命中，单列在网关放弃的查找。`common_correct_l3_ms` 两臂采用同一批有效原生阶段记录，另报应有分母、单侧缺测和完整性。旧 `cpt1` 对照的 804 条 `verified_planning` 中，整数 `semantic_query_ms` P99 为 78.94 ms，全精度 `phase_segments.cache_semantic_ms` 为 79.27 ms，embedding caller 为 58.72 ms。新 G/G 使用全精度原生阶段字段。[旧对照归档](../../results/c64-reranker-cupti/latency-loop-cpt1-control)

```powershell
python -B candidate/planning-point-lookup-r2/trial.py stage latency-loop-pt1
python -B candidate/planning-point-lookup-r2/trial.py preflight latency-loop-pt1
```

实际 G/G 由原置顶「实施」运行。D52 使用同一短目录名，运行器在发压前核对 AIPerf Unix socket 路径字节数。`planning-point-trial.safe.json` 汇报同键正确 L3、时延与 HTTP 重排尝试。重排 `<50 ms` 仍按完整实际调用另行核验。本地夹具不产生 D52 结果。

开关两档的 Go 窄测通过，覆盖 12 个点读子例。7 项 Python 窄测和 21 文件 stage/preflight 通过。Windows `-race` 测试程序在加载时返回 `0xc0000139`，并发结论使用显式 reset、取消和版本切换夹具。
