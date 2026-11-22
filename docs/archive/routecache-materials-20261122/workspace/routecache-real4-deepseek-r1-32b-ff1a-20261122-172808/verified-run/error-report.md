# 阶段 0 停止报告

全角冒号模板已通过定向核验 9/9。四个 DeepSeek 副本对 `seed-01`、`hard_entity` 锚点和负样本分别逐字匹配 4/4。Gateway 负样本完成向量检索，经 `slot_conflict` 拦截并以 `MISS` 正确回源。

## 阶段 0 失败

阶段 0 通过 12/18，失败 1 项，未执行 5 项。测试在第 13 项 `hard_attribute` 停止。阶段 1–2C 未启动，正式 AIPerf 请求为 0。

| 负样本 | 锚点逐字校验 | 负样本向量查询 | 语义结果 | 负样本回源逐字校验 |
| --- | --- | --- | --- | --- |
| hard_entity | 通过 | 完成 | slot_conflict | 通过 |
| hard_version | 通过 | 完成 | slot_conflict | 通过 |
| hard_unit | 通过 | 完成 | slot_conflict | 通过 |
| hard_polarity | 通过 | 完成 | negation_conflict | 通过 |
| hard_attribute | 失败 | 未发起 | no_fence_entries | 通过 |

属性锚点期望含「登记签章。复核时」，实测为「登记签章复核时」。逐字比对仅缺少第 25 个字符句号「。」（U+3002）。锚点和负样本均为 HTTP 200，已收到 `stop` 与 `[DONE]`。

锚点逐字校验失败后，预检跳过等待该锚点 L3 写入完成的步骤。日志中的锚点写回为 `queued`。属性负样本随后记录 `no_fence_entries`，未发出向量查询，且回源答案逐字正确。同一组锚点、负样本的请求哈希和期望答案与上一轮 Qwen 一致。Qwen 的两条都逐字正确，负样本完成向量检索，语义结果为 `target_mismatch`。

## 核验证据

第一次定向执行因脚本将 Redis 向量日志未填的 `rpc_started`、`rpc_done` 当成了必填字段而提前结束。日志的 `vector.status` 实际已是 `completed`，且查询有耗时并以 `slot_conflict` 正确回源。对照原有阶段 0 的字段口径修正该观测断言后，定向核验完整通过。 首轮日志字段复核（原始记录路径 `checker-correction.json`）

本轮模板明确要求数字后紧跟全角「：」（U+FF1A）。网关三件套、正式门禁脚本与原 150,000 条请求及 72 个锚点均通过一致性校验。测试服务均已退出，四卡已回到 1 MiB 空闲基线。

[阶段 0 凭据](preflight.json) · [定向核验凭据](targeted-preflight.json) · 原始 SSE 与 Gateway 日志归档（原始记录路径 `preflight-raw.tar.gz`）
