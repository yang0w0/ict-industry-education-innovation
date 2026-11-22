# 四卡闭环并发对照

两款模型都未测到 TTFT P99 与配对纯回源 TPOT 均值同时无降幅的并发点。DeepSeek 在 C64 被质量门禁拦住。Qwen 通过 C64，在 C128 触发健康副本摘除门禁。

四张 RTX 4080 SUPER 顺序完成 DeepSeek 再切换 Qwen。两个模型均在阶段 0 通过 18/18。每档用同并发 Direct 四副本与 Gateway 进行对照。TTFT P99 取 AIPerf，TPOT 判定取两臂均真实回源且完整 SSE 的同请求均值。降幅越大越好，负值表示 Gateway 更慢。C64 每组 600 秒，Qwen C128 探针每组目标 120 秒，每臂配置最多 120 秒排空。

| 模型 | 并发 | 成功 RPS | TTFT P99 ms | TTFT 降幅 | 配对纯回源 TPOT ms/token | TPOT 降幅 | 全量 TPOT 均值 ms/token | 配对数 | 门禁 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| DeepSeek-R1-Distill-Qwen-32B AWQ INT4 | C64 | 9.039 → 15.571 | 6,888.53 → 3,232.70 | +53.07% | 91.72 → 116.53 | -27.05% | 91.28 → 60.26 | 2,751 | 失败 |
| Qwen36-27B INT4 | C64 | 5.784 → 11.240 | 5,026.69 → 3,067.62 | +38.97% | 169.86 → 178.62 | -5.16% | 167.73 → 89.72 | 1,772 | 通过 |

## DeepSeek C64 停止依据

Gateway 71 条完整生成检查失败均为 HTTP 200 且收到 `[DONE]` 的 `length` 响应，占 0.748%。4,423 条 L3 回放均事实一致，4,410 条逐字匹配指定的落库预热锚点。13 条只差一个标点，均与此前同锚点的真实回源结果逐字匹配。日志缺少实际选中候选的 ID。5 条高温度请求因达到输出上限未通过完整绕过核验，缓存策略违规为 0。健康副本摘除 0 次，Hard Negative 误命中 0 次。DeepSeek 未进入更高闭环档，阶段 2A–2C 未启动。

## Qwen C128 停止依据

Direct 实测 791 条，失败 53 条。其中 52 条超时，1 条连接被重置。TTFT P99 为 20,440.28 ms。
Gateway 门禁触发后停测，留下 1,184 条可诊断记录，失败 47 条。3 个健康副本因 `error_rate_outlier` 从 closed 转为 open，4 个仍存活，1 个仍可调度。原始错误统计记录 5 次已收响应头后的首个 SSE 超时、1 次排队超时和 41 次客户端超时。该组没有形成有效的同并发配对结论。C65–C127 与更高档未测，本轮最高有效实测档为 C64。

## 证据

两次模型服务均已退出。最终独立复核四卡各占用 1 MiB，GPU 计算进程为 0。

- [DeepSeek 四张评测表](../routecache-real4-deepseek-r1-32b-dual-audit-20261122-174236/report.md)
- [DeepSeek 停止报告](../routecache-real4-deepseek-r1-32b-dual-audit-20261122-174236/error-report.md)
- [Qwen 闭环轨迹与诊断数据](qwen/closed-sweep.json)
- [Qwen 并发 CSV](qwen/closed-sweep.csv)
- Qwen 阶段 0（原始记录路径 `qwen/preflight.json`）
- 最终清理（原始记录路径 `qwen/final-cleanup.json`）
