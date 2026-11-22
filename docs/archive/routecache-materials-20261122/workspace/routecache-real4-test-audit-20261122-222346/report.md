# RouteCache 四卡真机测试复盘
2026-11-22，时间为北京时间。范围覆盖当天综合预检、Qwen 恢复压测、DeepSeek 模型与模板评估，以及两轮闭环寻优。

**压测已停止。** Qwen C65 Gateway AIPerf 于 22:23:09.435 正常退出，22:23:12.993 收到停测信号时，脚本仍在收尾，原总表保留 running。两臂 120 秒数据已离线对账。300 秒复验和 DeepSeek 开环均未启动。22:23:48.498 独立核验四卡各 1 MiB，无 GPU 计算进程和本轮服务进程。 C65 停测记录（原始记录路径 `<workspace/routecache-real4-closed-boundary-20261122-193714/qwen/stopped-reconciliation.json>`） · 四卡清理证据（原始记录路径 `<workspace/routecache-real4-closed-boundary-20261122-193714/qwen/final-cleanup.json>`）

## 1. 最先值得对照的结果

| 问题位置 | 已确认的证据 |
| --- | --- |
| DeepSeek 闭环截止反转 | C48 短测两项都变差，300 秒复测 TTFT P99 反而改善 14.98%。同一模型 C64 的 120 秒和独立 600 秒也反向，现有数据无法给出稳定截止并发。 |
| Qwen 短测尾部集中在前段 | C65 的 120 秒两项均变差。历史 C64 的整 600 秒有 TTFT 改善，但切到同样的前 120 秒，C64 自身也两项均变差。C64/C65 的长稳分界尚未确认。 |
| 高负载下确有健康副本摘除 | Qwen C128 在 4 台实例仍记为健康时，3 台因 error_rate_outlier 被摘除。恢复轮开环 12.914 RPS 也摘除了 2 台，第一批容量 503 早于摘除。 |
| 脚本红灯与真实服务错误曾混在一起 | DeepSeek 历史 C64 的 Gateway 71 次旧 SSE 错误全部是完整 SSE 的模型 length。反之，旧 Qwen C64 的 36,163 次错误是真实 HTTP 失败。 |
| 预检负样本通过与正式流量覆盖度不同 | 最新两模型阶段 0 各 5/5 完成向量检索并正确回源。正式 Gateway 流量有 10 条 Hard Negative 在 L3 timeout 后 MISS，误命中均为 0。 |

## 2. 闭环所有实测档位

D 为 Direct ×4，G 为 Gateway Full。TPOT 单位为 ms/token。配对 TPOT 按相同 payload SHA 取两臂都纯回源且有有效 TPOT 的请求，降幅为 100% × (1 − G/D)。全量 TPOT 包含缓存回放。闭环两臂同并发、使用同一冻结请求流、逐臂运行，成功较快的一臂可消费更多请求，因此整臂 P99 的样本集合不同。各臂用冻结锚点预热并清理 Prefix Cache，Gateway 臂同时重置网关缓存。表中时长是配置发压时间，排空另计。

### DeepSeek R1 32B AWQ INT4

| 并发 | 每组秒 | 记录 D / G | 成功 RPS D → G | TTFT P99 ms D → G（降幅） | 全量 TPOT 均值 D → G | 配对纯回源 TPOT 均值 D → G（降幅，n） | HTTP/SSE 错误 D / G | 该档判定 | 逐臂 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| C64 | 600 | 5,526 / 9,487 | 9.039 → 15.571 | 6,888.53 → 3,232.70（+53.07%） | 91.28 → 60.26 | 91.72 → 116.53（-27.05%，n=2,751） | 2 / 0 | 旧门禁误计 length，阶段 2 停止 | [D](../routecache-real4-deepseek-r1-32b-dual-audit-20261122-174236/1a-direct-c64/result.json) · [G](../routecache-real4-deepseek-r1-32b-dual-audit-20261122-174236/1b-gateway-c64/result.json) |
| C32 | 120 | 891 / 1,616 | 7.148 → 12.951 | 3,906.26 → 2,787.48（+28.64%） | 58.66 → 34.37 | 58.51 → 73.91（-26.32%，n=445） | 0 / 0 | TTFT 改善 | [D](../routecache-real4-closed-boundary-20261122-193714/deepseek/1a-c032-scout-01-direct/result.json) · [G](../routecache-real4-closed-boundary-20261122-193714/deepseek/1b-c032-scout-01-gateway/result.json) |
| C40 | 120 | 972 / 1,801 | 7.739 → 14.474 | 4,209.56 → 3,531.61（+16.11%） | 67.81 → 39.13 | 68.31 → 83.66（-22.47%，n=486） | 0 / 0 | TTFT 改善 | [D](../routecache-real4-closed-boundary-20261122-193714/deepseek/1a-c040-bisect-01-direct/result.json) · [G](../routecache-real4-closed-boundary-20261122-193714/deepseek/1b-c040-bisect-01-gateway/result.json) |
| C44 | 120 | 984 / 1,838 | 7.900 → 14.818 | 4,227.47 → 4,105.51（+2.88%） | 73.10 → 42.54 | 74.52 → 91.00（-22.11%，n=492） | 0 / 0 | TTFT 改善 | [D](../routecache-real4-closed-boundary-20261122-193714/deepseek/1a-c044-bisect-01-direct/result.json) · [G](../routecache-real4-closed-boundary-20261122-193714/deepseek/1b-c044-bisect-01-gateway/result.json) |
| C46 | 120 | 1,008 / 1,815 | 7.981 → 14.628 | 4,313.96 → 4,284.16（+0.69%） | 75.92 → 45.12 | 76.58 → 96.18（-25.60%，n=508） | 0 / 0 | TTFT 改善 | [D](../routecache-real4-closed-boundary-20261122-193714/deepseek/1a-c046-bisect-01-direct/result.json) · [G](../routecache-real4-closed-boundary-20261122-193714/deepseek/1b-c046-bisect-01-gateway/result.json) |
| C47 | 120 | 1,008 / 1,836 | 8.015 → 14.790 | 4,431.47 → 4,152.83（+6.29%） | 77.46 → 45.53 | 77.61 → 96.93（-24.89%，n=507） | 0 / 0 | TTFT 改善 | [D](../routecache-real4-closed-boundary-20261122-193714/deepseek/1a-c047-bisect-01-direct/result.json) · [G](../routecache-real4-closed-boundary-20261122-193714/deepseek/1b-c047-bisect-01-gateway/result.json) |
| C48 | 120 | 1,014 / 1,874 | 8.114 → 15.064 | 4,228.99 → 4,581.90（-8.35%） | 78.71 → 44.61 | 79.01 → 93.70（-18.59%，n=513） | 1 / 0 | 两项均无降幅 | [D](../routecache-real4-closed-boundary-20261122-193714/deepseek/1a-c048-bisect-01-direct/result.json) · [G](../routecache-real4-closed-boundary-20261122-193714/deepseek/1b-c048-bisect-01-gateway/result.json) |
| C48 | 300 | 2,559 / 4,687 | 8.366 → 15.292 | 3,830.90 → 3,257.05（+14.98%） | 76.42 → 45.69 | 76.66 → 93.43（-21.88%，n=1,279） | 0 / 0 | 复测 TTFT 恢复改善 | [D](../routecache-real4-closed-boundary-20261122-193714/deepseek/1a-c048-confirm-01-direct/result.json) · [G](../routecache-real4-closed-boundary-20261122-193714/deepseek/1b-c048-confirm-01-gateway/result.json) |
| C64 | 120 | 1,114 / 1,961 | 8.585 → 15.678 | 5,666.59 → 6,495.32（-14.62%） | 92.82 → 58.08 | 94.14 → 123.58（-31.27%，n=561） | 1 / 0 | 两项均无降幅 | [D](../routecache-real4-closed-boundary-20261122-193714/deepseek/1a-c064-scout-01-direct/result.json) · [G](../routecache-real4-closed-boundary-20261122-193714/deepseek/1b-c064-scout-01-gateway/result.json) |

C48/120s 的 Gateway 全量 TPOT 均值下降，但配对纯回源 TPOT 均值上升。C48/300s 仍有配对 TPOT 退化，两项同时退化的结论未复现。C47 是短测里与 C48 相邻、TTFT 仍改善的一档。已有测试覆盖到 C64，其 120 秒退化与历史 600 秒阶段结果也反向。 [运行顺序与判定](../routecache-real4-closed-boundary-20261122-193714/deepseek/closed-sweep.json)

### Qwen3.6-27B INT4

| 并发 | 每组秒 | 记录 D / G | 成功 RPS D → G | TTFT P99 ms D → G（降幅） | 全量 TPOT 均值 D → G | 配对纯回源 TPOT 均值 D → G（降幅，n） | HTTP/SSE 错误 D / G | 该档判定 | 逐臂 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| C64 | 600 | 3,425 / 6,772 | 5.615 → 11.079 | 4,536.34 → 2,953.48（+34.89%） | 172.93 → 90.77 | 174.59 → 178.31（-2.13%，n=1,724） | 1 / 0 | 旧恢复轮，Gateway C64 放行 | [D](../routecache-real4-c64-recovery-20261122-133927/1a-direct-c64/result.json) · [G](../routecache-real4-c64-recovery-20261122-133927/1b-gateway-c64/result.json) |
| C64 | 600 | 3,521 / 6,839 | 5.784 → 11.240 | 5,026.69 → 3,067.62（+38.97%） | 167.73 → 89.72 | 169.86 → 178.62（-5.16%，n=1,772） | 0 / 0 | 历史 600 秒，有一项改善 | [D](../routecache-real4-closed-concurrency-20261122-180217/qwen/1a-c064-baseline-600s-direct/result.json) · [G](../routecache-real4-closed-concurrency-20261122-180217/qwen/1b-c064-baseline-600s-gateway/result.json) |
| C65 | 120 | 740 / 1,361 | 5.806 → 10.483 | 6,055.54 → 8,561.72（-41.39%） | 163.32 → 90.64 | 163.74 → 181.19（-10.66%，n=373） | 0 / 0 | 两项均无降幅，离线对账 | [D](../routecache-real4-closed-boundary-20261122-193714/qwen/1a-c065-bisect-01-direct/result.json) · [G](../routecache-real4-closed-boundary-20261122-193714/qwen/1b-c065-bisect-01-gateway/result.json) |
| C66 | 120 | 741 / 1,375 | 5.736 → 10.712 | 6,313.96 → 7,754.34（-22.81%） | 165.31 → 92.09 | 165.09 → 185.00（-12.06%，n=375） | 0 / 0 | 两项均无降幅 | [D](../routecache-real4-closed-boundary-20261122-193714/qwen/1a-c066-bisect-01-direct/result.json) · [G](../routecache-real4-closed-boundary-20261122-193714/qwen/1b-c066-bisect-01-gateway/result.json) |
| C68 | 120 | 730 / 1,372 | 5.619 → 10.566 | 6,353.66 → 8,165.85（-28.52%） | 173.03 → 94.49 | 174.70 → 194.07（-11.08%，n=374） | 0 / 0 | 两项均无降幅 | [D](../routecache-real4-closed-boundary-20261122-193714/qwen/1a-c068-bisect-01-direct/result.json) · [G](../routecache-real4-closed-boundary-20261122-193714/qwen/1b-c068-bisect-01-gateway/result.json) |
| C72 | 120 | 716 / 1,350 | 5.495 → 10.481 | 6,875.84 → 8,952.41（-30.20%） | 181.12 → 101.86 | 181.64 → 208.37（-14.72%，n=360） | 0 / 0 | 两项均无降幅 | [D](../routecache-real4-closed-boundary-20261122-193714/qwen/1a-c072-bisect-01-direct/result.json) · [G](../routecache-real4-closed-boundary-20261122-193714/qwen/1b-c072-bisect-01-gateway/result.json) |
| C80 | 120 | 723 / 1,388 | 5.214 → 10.677 | 13,250.68 → 9,755.86（+26.37%） | 190.24 → 108.67 | 190.53 → 214.75（-12.71%，n=368） | 4 / 0 | 未达门禁 Direct 错误率 | [D](../routecache-real4-closed-boundary-20261122-193714/qwen/1a-c080-bisect-01-direct/result.json) · [G](../routecache-real4-closed-boundary-20261122-193714/qwen/1b-c080-bisect-01-gateway/result.json) |
| C96 | 120 | 758 / 1,360 | 5.019 → 10.563 | 18,807.64 → 12,191.15（+35.18%） | 212.80 → 132.63 | 207.50 → 265.82（-28.10%，n=381） | 26 / 0 | 未达门禁 Direct 错误率、Rerank 超时 | [D](../routecache-real4-closed-boundary-20261122-193714/qwen/1a-c096-bisect-01-direct/result.json) · [G](../routecache-real4-closed-boundary-20261122-193714/qwen/1b-c096-bisect-01-gateway/result.json) |
| C128 | 120 | 791 / 1,184 | 5.154 → 9.469 | 20,440.28 → 13,865.11（+32.17%） | 257.13 → 151.63 | — → — | 53 / 47 | Gateway 原生结果不完整，3 次健康摘除 | [D](../routecache-real4-closed-concurrency-20261122-180217/qwen/1a-c128-scout-direct/result.json) · [G](../routecache-real4-closed-concurrency-20261122-180217/qwen/1b-c128-scout-gateway/result.json) |

最新寻优额外要求两臂 HTTP/SSE 错误均低于 0.5%，并保留 Gateway 健康摘除、缓存和 Rerank 门禁。这是本次比较的筛选口径。C80 Direct 为 4/723（0.55%），C96 为 26/758（3.43%），C96 的 Gateway 另有 4 次重排 deadline。这两档的成功样本延迟仍留存。C128 的 Gateway 原生报告不完整，表中 RPS/P99 仅用于定位。按同并发比较，C65、C66、C68、C72 两项均无降幅。C65 是现有短窗观测，长窗截止仍未确认。 [闭环脚本](../routecache-real4-closed-boundary-20261122-193714/deepseek/closed-sweep.py) · C65 原始判定（原始记录路径 `<workspace/routecache-real4-closed-boundary-20261122-193714/qwen/stopped-reconciliation.json>`）

## 3. TTFT 异常在哪段

整臂采用 AIPerf 原生 P99。前、后半窗由请求开始时间切分，值来自已落盘结果。每臂 CSV 另列六等分窗口的 P99 与样本数。

| 组别 | 整臂 TTFT P99 D → G | 前半窗 ms D → G | 后半窗 ms D → G | 逐臂 |
| --- | --- | --- | --- | --- |
| DeepSeek C48 120 s | 4,228.99 → 4,581.90 | 5,134.31 → 6,587.16 | 3,424.14 → 2,518.45 | [D](../routecache-real4-closed-boundary-20261122-193714/deepseek/1a-c048-bisect-01-direct/result.json) · [G](../routecache-real4-closed-boundary-20261122-193714/deepseek/1b-c048-bisect-01-gateway/result.json) |
| DeepSeek C48 300 s | 3,830.90 → 3,257.05 | 4,349.64 → 4,042.61 | 3,474.50 → 2,817.82 | [D](../routecache-real4-closed-boundary-20261122-193714/deepseek/1a-c048-confirm-01-direct/result.json) · [G](../routecache-real4-closed-boundary-20261122-193714/deepseek/1b-c048-confirm-01-gateway/result.json) |
| DeepSeek C64 120 s | 5,666.59 → 6,495.32 | 5,632.83 → 8,214.72 | 6,088.04 → 2,577.69 | [D](../routecache-real4-closed-boundary-20261122-193714/deepseek/1a-c064-scout-01-direct/result.json) · [G](../routecache-real4-closed-boundary-20261122-193714/deepseek/1b-c064-scout-01-gateway/result.json) |
| DeepSeek C64 600 s | 6,888.53 → 3,232.70 | 7,375.61 → 3,490.79 | 4,614.32 → 2,890.27 | [D](../routecache-real4-deepseek-r1-32b-dual-audit-20261122-174236/1a-direct-c64/result.json) · [G](../routecache-real4-deepseek-r1-32b-dual-audit-20261122-174236/1b-gateway-c64/result.json) |
| Qwen C64 600 s | 5,026.69 → 3,067.62 | 5,395.48 → 5,598.46 | 4,804.95 → 2,579.22 | [D](../routecache-real4-closed-concurrency-20261122-180217/qwen/1a-c064-baseline-600s-direct/result.json) · [G](../routecache-real4-closed-concurrency-20261122-180217/qwen/1b-c064-baseline-600s-gateway/result.json) |
| Qwen C65 120 s | 6,055.54 → 8,561.72 | 6,823.68 → 9,616.19 | 3,850.28 → 2,505.80 | [D](../routecache-real4-closed-boundary-20261122-193714/qwen/1a-c065-bisect-01-direct/result.json) · [G](../routecache-real4-closed-boundary-20261122-193714/qwen/1b-c065-bisect-01-gateway/result.json) |
| Qwen C72 120 s | 6,875.84 → 8,952.41 | 6,980.90 → 10,616.14 | 5,939.01 → 2,757.18 | [D](../routecache-real4-closed-boundary-20261122-193714/qwen/1a-c072-bisect-01-direct/result.json) · [G](../routecache-real4-closed-boundary-20261122-193714/qwen/1b-c072-bisect-01-gateway/result.json) |

DeepSeek C48 短测中，Gateway 前半窗 6.59 秒，后半窗 2.52 秒。Qwen C65 前半窗 9.62 秒，后半窗 2.51 秒。这两档的后半窗均低于同档 Direct。Qwen 历史 C64 的 600 秒样本也有前半窗 Gateway 略慢、后半窗改善的现象。启动阶段在哪一臂及持续多久会影响短测结果。各臂预热至 AIPerf 启动的实测间隔 DeepSeek 约 102–111 秒，Qwen 约 179–191 秒。独立重置和预热都发生过，现有数据未隔离闭环起跑队列、不同时间段负载与观测开销各自的影响。 DeepSeek 运行时间线（原始记录路径 `<workspace/routecache-real4-closed-boundary-20261122-193714/deepseek/progress.jsonl>`） · Qwen 运行时间线（原始记录路径 `<workspace/routecache-real4-closed-boundary-20261122-193714/qwen/progress.jsonl>`）

为检查请求构成差异，离线用请求 ID 与 payload SHA256 同时匹配。下表重算两臂都通过当轮 SSE 校验的 P99，再单列两臂都纯回源的子集。两边各自计算 P99，子集结果用于定位尾部，不替换上表整臂 P99。

| 组别 | 共同请求 n | 共同请求 P99 D → G | 共同纯回源 n | 共同纯回源 P99 D → G | 逐请求来源 |
| --- | --- | --- | --- | --- | --- |
| DeepSeek C48 120 s | 1,013 | 4,228.99 → 6,500.26 | 513 | 4,228.99 → 7,121.23 | D CSV（原始记录路径 `<workspace/routecache-real4-closed-boundary-20261122-193714/deepseek/1A-C048-bisect-01-direct/requests-verified.csv>`） · G CSV（原始记录路径 `<workspace/routecache-real4-closed-boundary-20261122-193714/deepseek/1B-C048-bisect-01-gateway/requests-verified.csv>`） |
| DeepSeek C48 300 s | 2,559 | 3,830.90 → 3,877.95 | 1,279 | 3,988.10 → 5,214.10 | D CSV（原始记录路径 `<workspace/routecache-real4-closed-boundary-20261122-193714/deepseek/1A-C048-confirm-01-direct/requests-verified.csv>`） · G CSV（原始记录路径 `<workspace/routecache-real4-closed-boundary-20261122-193714/deepseek/1B-C048-confirm-01-gateway/requests-verified.csv>`） |
| DeepSeek C64 120 s | 1,113 | 5,666.59 → 8,038.54 | 561 | 6,013.90 → 8,450.85 | D CSV（原始记录路径 `<workspace/routecache-real4-closed-boundary-20261122-193714/deepseek/1A-C064-scout-01-direct/requests-verified.csv>`） · G CSV（原始记录路径 `<workspace/routecache-real4-closed-boundary-20261122-193714/deepseek/1B-C064-scout-01-gateway/requests-verified.csv>`） |
| DeepSeek C64 600 s | 5,474 | 6,877.48 → 3,423.79 | 2,751 | 6,817.11 → 5,438.25 | D CSV（原始记录路径 `<workspace/routecache-real4-deepseek-r1-32b-dual-audit-20261122-174236/1A-direct-c64/requests-verified.csv>`） · G CSV（原始记录路径 `<workspace/routecache-real4-deepseek-r1-32b-dual-audit-20261122-174236/1B-gateway-c64/requests-verified.csv>`） |
| Qwen C64 600 s | 3,521 | 5,026.69 → 5,597.95 | 1,772 | 5,184.12 → 6,400.54 | D CSV（原始记录路径 `<workspace/routecache-real4-closed-concurrency-20261122-180217/qwen/1A-C064-baseline_600s-direct/requests-verified.csv>`） · G CSV（原始记录路径 `<workspace/routecache-real4-closed-concurrency-20261122-180217/qwen/1B-C064-baseline_600s-gateway/requests-verified.csv>`） |
| Qwen C65 120 s | 740 | 6,055.54 → 9,575.64 | 373 | 5,932.41 → 10,177.05 | D CSV（原始记录路径 `<workspace/routecache-real4-closed-boundary-20261122-193714/qwen/1A-C065-bisect-01-direct/requests-verified.csv>`） · G CSV（原始记录路径 `<workspace/routecache-real4-closed-boundary-20261122-193714/qwen/1B-C065-bisect-01-gateway/requests-verified.csv>`） |
| Qwen C72 120 s | 716 | 6,875.84 → 10,442.00 | 360 | 6,909.74 → 11,870.97 | D CSV（原始记录路径 `<workspace/routecache-real4-closed-boundary-20261122-193714/qwen/1A-C072-bisect-01-direct/requests-verified.csv>`） · G CSV（原始记录路径 `<workspace/routecache-real4-closed-boundary-20261122-193714/qwen/1B-C072-bisect-01-gateway/requests-verified.csv>`） |

### 把已经跑完的组都取相同的起跑窗口

下表以原生聚合的阶段起点和请求开始时间重算，只取同样长的起跑阶段。两个窗口的统计均由已落盘 CSV 计算。

| 原组 | 前 20 秒 TTFT P99 D → G | 前 120 秒 TTFT 样本 D / G | 前 120 秒 TTFT P99 D → G | 前 120 秒配对纯回源 TPOT 均值 D → G |
| --- | --- | --- | --- | --- |
| DeepSeek C48 120 s | 5,262.73 → 7,250.05 | 1,013 / 1,874 | 4,228.99 → 4,581.90 | 79.01 → 93.70（n=513） |
| DeepSeek C48 300 s | 5,288.21 → 6,903.34 | 1,011 / 1,871 | 4,743.48 → 4,121.39 | 80.11 → 98.50（n=506） |
| DeepSeek C64 120 s | 6,742.46 → 8,457.83 | 1,113 / 1,961 | 5,666.59 → 6,495.32 | 94.14 → 123.58（n=561） |
| DeepSeek C64 600 s | 5,726.86 → 9,023.81 | 1,111 / 1,939 | 5,738.13 → 6,313.01 | 95.76 → 119.91（n=577） |
| Qwen C64 600 s | 6,812.94 → 7,897.66 | 747 / 1,390 | 6,335.91 → 6,857.75 | 162.23 → 176.38（n=386） |
| Qwen C65 120 s | 7,288.06 → 10,322.30 | 740 / 1,361 | 6,055.54 → 8,561.72 | 163.74 → 181.19（n=373） |

历史 Qwen C64 取前 120 秒后，TTFT P99 从 6,335.91 升至 6,857.75 ms，配对纯回源 TPOT 从 162.23 升至 176.38 ms/token。历史 DeepSeek C64 取前 120 秒后的两项也都变差。两模型历史 C64 的改善均出现在整段 600 秒统计。DeepSeek C48 的独立 300 秒复测取前 120 秒仍看到 TTFT 改善，说明同样时长的两次运行也有波动。

在共同请求子集上，Qwen 历史 C64 的整臂 TTFT 改善 38.97%，共同请求 P99 却从 5,026.69 升至 5,597.95 ms。DeepSeek C48/300s 的整臂改善 14.98%，共同请求 P99 从 3,830.90 升至 3,877.95 ms。两臂完成量差异显著，且短窗大尾部集中于开跑阶段。两个口径均保留，配对重算只针对共同样本，无法把吞吐、起跑流量和运行时段各自的贡献分离出来。

## 4. Qwen 过载与健康副本摘除

### P0 修复前的 C64 雪崩

| 并发 | 每组秒 | 记录 D / G | 成功 RPS D → G | TTFT P99 ms D → G（降幅） | 全量 TPOT 均值 D → G | 配对纯回源 TPOT 均值 D → G（降幅，n） | HTTP/SSE 错误 D / G | 该档判定 | 逐臂 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| C64 | 600 | 3,462 / 51,492 | 5.690 → 25.047 | 5,156.77 → 3,715.79（+27.94%） | 170.62 → 11.59 | 159.00 → 194.56（-22.37%，n=157） | 1 / 36,163 | 真实大量错误 | [D](../routecache-real4-comprehensive-guard-202611-22-113627-fi-f23d7903/1a-direct-c64/result.json) · [G](../routecache-real4-comprehensive-guard-202611-22-113627-fi-f23d7903/1b-gateway-c64/result.json) |

| 首个出现时间 | 类别 | 600 秒累计 |
| --- | --- | --- |
| +3.68 秒 | 首个完整 SSE 事件超时，502 | 4175 |
| +17.73 秒 | 首次半开。整窗半开 71 次，恢复 8 次 | — |
| +19.97 秒 | no_available_backend，502 | 29041 |
| +21.39 秒 | 网关准入或排队过载，503 | 2947 |

Gateway 51,492 条记录中 36,163 条失败，错误率 70.23%。旧首块截止 3,500 ms，超时请求响应头 P50/P99 约 43.88/179.55 ms，首块超时覆盖 4 个副本。2,918 条 503 记为排队超时，等待中位数 2,000 ms，单副本 vLLM waiting 峰值 58。L3 10,509/47,116 次超时，Rerank deadline 10,507 次。网关成功样本的 14,474 次 L3 命中占约 94%，闭环失败后立即补发，成功样本 P99 和成功 RPS 不能代表整轮稳定性。该轮缺少逐时刻实例与探活记录，29,041 次 502 还无法逐一归入探活、被动摘除或无可调度容量。 [错误时间线和原始分类](../routecache-real4-comprehensive-guard-202611-22-113627-fi-f23d7903/error-report.md)

### 恢复构建在更高负载的摘除

Qwen C128 Direct 共有 53/791 条失败，52 次 timeout、1 次连接断开。Gateway 有 47/1,184 条错误，包括 5 次收响应头后首个 SSE 超时、1 次排队 503 和 41 次客户端超时，AIPerf 退出码 1。在网关实例日志中，三个 closed → open 均标记 healthy=true，live_instances 始终为 4，可服务数从 4 降到 1。这些事件与高负载共现。日志未给出触发 error_rate_outlier 的逐请求样本，无法把摘除直接归给这 5 次首块超时。 [C128 热点证据](../routecache-real4-closed-concurrency-20261122-180217/qwen/1b-c128-scout-gateway/c64-live-evidence.json)

| 测试 | 北京时间 | 实例 | 触发原因 | 健康状态 | 已存活 / 可服务 |
| --- | --- | --- | --- | --- | --- |
| 闭环 C128 | 2026-11-22T19:02:31.64584212+08:00 | origin-0 | error_rate_outlier | True | 4 / 3 |
| 闭环 C128 | 2026-11-22T19:02:32.034109659+08:00 | origin-1 | error_rate_outlier | True | 4 / 2 |
| 闭环 C128 | 2026-11-22T19:02:32.034148327+08:00 | origin-2 | error_rate_outlier | True | 4 / 1 |
| 开环 12.914 RPS | 2026-11-22T15:36:29.051990093+08:00 | origin-3 | error_rate_outlier | True | 4 / 3 |
| 开环 12.914 RPS | 2026-11-22T15:36:36.651696041+08:00 | origin-2 | error_rate_outlier | True | 4 / 2 |

恢复轮开环崩塌档 309/2,040 条失败（15.15%），日志首个容量 503 为 15:35:02，约 87 秒后才有首次健康摘除。同期最早饱和遥测见四张 GPU 均 100% 且一副本达 32 序列。证据先指向 vLLM/GPU 序列容量与路由余量，Rerank、Embedding、Redis 的首个饱和未获证。 [遥测与过载请求](../routecache-real4-c64-recovery-20261122-133927/break-evidence.json)

## 5. 语义与模型校验问题

最初 Qwen 的单位、极性和查询字段三类负样本发生真实误回放。规则修复后，最新两模型各 18/18，阶段 0 的 5 类负样本全部完成向量检索、未命中缓存并正确回源。实体、版本、单位由 slot_conflict 拦截，极性由 negation_conflict 拦截，属性由 target_mismatch 拦截。 [初版误命中](../routecache-real4-comprehensive-20261122-104550/preflight.json) · DeepSeek 修复后预检（原始记录路径 `<workspace/routecache-real4-closed-boundary-20261122-193714/deepseek/preflight.json>`） · [Qwen 修复后预检](../routecache-real4-closed-boundary-20261122-193714/qwen/preflight.json)

DeepSeek 的三次预检还暴露了测试链路问题。最初锚点正文改写未过逐字校验。逐字模板阶段停在半角与全角冒号。全角模板首跑中，Redis 向量日志已有 status=completed，脚本因 rpc_started/rpc_done 不存在判失败。修正日志断言后，属性锚点偶发少一个句号，脚本跳过等待 L3 写回，下一条负样本看到 no_fence_entries。后续以 HTTP 200、SSE 完整、stop、无思考或拒答、正文满足单标点容差作为锚点有效条件，仍等待落库，属性负样本才实测 target_mismatch。 向量观测断言（原始记录路径 `<workspace/routecache-real4-deepseek-r1-32b-ff1a-20261122-172808/checker-correction.json>`） · [写回等待失败](../routecache-real4-deepseek-r1-32b-ff1a-20261122-172808/verified-run/error-report.md) · [修正后的 18 项](../routecache-real4-deepseek-r1-32b-dual-audit-20261122-174236/preflight.json)

历史 DeepSeek 600 秒按更严的完成定义报告 D 48、G 71 条失败。逐条归因后，Direct 46 条正常 length、2 条连接断开，Gateway 71 条正常 length、真实传输错误 0。5 条高温度 length 被旧脚本判绕过不合规，实际绕过违规 0。两臂 72 条预热锚点均事实一致，逐字为 69/72。Gateway 4,423 条 L3 命中均通过事实校验，其中 4,410 条逐字等于预热原文，另外 13 条存在标点差异并匹配同家族更早真实回源文本。该历史轮缺少选中落库版本证据，保留为回放来源待证。 [旧门禁分类](../routecache-real4-deepseek-r1-32b-dual-audit-20261122-174236/error-report.md) · 13 条逐例（原始记录路径 `<workspace/routecache-real4-deepseek-r1-32b-dual-audit-20261122-174236/replay-differences.json>`）

最新闭环记录的 L3 回放依据为实际写入 Redis 的锚点文本。脚手架允许同家族更早的落库版本，但本次实际命中全部匹配预热锚点。下表只汇总本轮新跑的 DeepSeek 8 对和 Qwen 6 对，含 C80/C96 的诊断记录。对完整纯回源输出，标准正文校验会要求应答完整，仅允许约定的单个中文标点微差。正常 length 独立计入模型截断。

| 模型 | G L3 命中 | G 逐字等于落库 | G 命中事实正确 | G 负样本向量完成 | G 负样本误命中 | G 绕过合规 | length D / G | D 纯回源正文达标 | G 纯回源正文达标 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| DeepSeek | 8,694 | 8,694 | 8,694 | 1,739/1,743 | 0 | 1,730/1,730 | 56 / 113 | 8,888/9,307 | 7,531/8,302 |
| Qwen | 4,053 | 4,053 | 4,053 | 818/824 | 0 | 814/814 | 0 / 0 | 4,257/4,269 | 3,934/3,949 |

- DeepSeek 未完成向量检索的负样本为 hard_attribute 1 条、hard_polarity 2 条、hard_unit 1 条，全部 timeout 后 MISS。按标准正文判定未通过的纯回源类型中，Direct 主要是 multi/stop 181、new/stop 137、hard_attribute/length 36、temporal/stop 29、hard_unit/length 16，Gateway 主要是 multi/stop 339、new/stop 255、hard_attribute/length 94、temporal/stop 54、hard_unit/length 17。 阶段 0（原始记录路径 `<workspace/routecache-real4-closed-boundary-20261122-193714/deepseek/preflight.json>`）
- Qwen 未完成向量检索的负样本为 hard_attribute 3 条、hard_polarity 1 条、hard_unit 1 条、hard_version 1 条，全部 timeout 后 MISS。按标准正文判定未通过的纯回源类型中，Direct 主要是 semantic/stop 8、multi/stop 4，Gateway 主要是 multi/stop 15。 [阶段 0](../routecache-real4-closed-boundary-20261122-193714/qwen/preflight.json)

例如 DeepSeek 请求 n001-000131 以 stop 返回正确的「40 秒」，却省略了标准答案要求的后续归档说明。部分严格正文失败属于漏句或附加文本，按发生类型逐条留在 CSV。闭环脚本判定本身检查缓存事实与回放一致、负样本误命中和绕过，没有要求全部纯回源输出通过正文标准，也没有要求正式负样本逐条完成向量检索。 漏正文示例（原始记录路径 `<workspace/routecache-real4-closed-boundary-20261122-193714/deepseek/1B-C064-scout-01-gateway/requests-verified.csv>`） · [闭环门禁实现](../routecache-real4-closed-boundary-20261122-193714/deepseek/closed-sweep.py)

## 6. 已跑的开环与未执行项

仅 Qwen 恢复轮取得开环实测。更早一轮 Qwen 在 C64 红灯后只进入 2A 预热，DeepSeek 的独立开环目录是在启动前取消。 DeepSeek 2A、2B、2C 均无在线评测。 [原报告](../routecache-real4-c64-recovery-20261122-133927/report.md) · [旧 Qwen 阶段状态](../routecache-real4-comprehensive-guard-202611-22-113627-fi-f23d7903/summary.json) · DeepSeek 开环准备引用（原始记录路径 `<workspace/routecache-real4-deepseek-r1-32b-open-20261122-193109/c64-reference.json>`）

### Qwen 阶段 2A

| 探针 | 秒 | 目标 RPS | 实际 RPS | HTTP/SSE 错误 | 前后半段平均在途 | 队列判定 | 原始结果 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2A-calibration-01 | 84 | 4.767 | 4.762 | 0 | 28.84 → 41.02 | 发散 | [数据](../routecache-real4-c64-recovery-20261122-133927/2a-calibration-01/result.json) |
| 2A-calibration-02 | 79 | 4.300 | 4.304 | 0 | 27.10 → 33.08 | 发散 | [数据](../routecache-real4-c64-recovery-20261122-133927/2a-calibration-02/result.json) |
| 2A-calibration-03 | 88 | 3.867 | 3.864 | 0 | 23.64 → 27.25 | 通过 | [数据](../routecache-real4-c64-recovery-20261122-133927/2a-calibration-03/result.json) |

| 600 秒同轨迹 | Direct | Gateway | 降幅 |
| --- | --- | --- | --- |
| TTFT P99 ms | 3,417.70 | 2,260.03 | 33.87% |
| 全量 TPOT 均值 | 112.98 | 45.01 | 60.16% |
| 全量 TPOT P99 | 217.37 | 127.37 | 41.40% |
| 纯回源 TPOT 均值 | 112.98 | 90.02 | 20.32% |
| 纯回源 TPOT P99 | 217.37 | 134.67 | 38.05% |
| 派发迟到 P99 ms | 2.838 | 2.890 | -1.81% |
| 配对纯回源 TPOT 均值 | 114.53 | 90.02 | 21.40% |

R₀ 为 3.867 RPS。固定轨迹两臂各 2,320 条、HTTP/SSE 错误 0，配对纯回源 TPOT 有 1,160 个共同请求。该档 TTFT P99 降幅 33.87%、配对纯回源 TPOT 均值降幅 21.40%。 [D](../routecache-real4-c64-recovery-20261122-133927/2a-direct/result.json) · [G](../routecache-real4-c64-recovery-20261122-133927/2a-gateway/result.json)

### Qwen 阶段 2B 和 2C

| 档位 | 秒 | 目标 RPS | 实际 RPS | 窗内完成 RPS | TTFT P99 ms | 错误 | 过载理由 | P99 ≤ 1,000 ms | 原始结果 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2B-step-01 | 146 | 5.615 | 5.616 | 5.534 | 2,286.34 | 0 | — | 否 | [数据](../routecache-real4-c64-recovery-20261122-133927/2b-step-01/result.json) |
| 2B-step-02 | 148 | 7.299 | 7.297 | 7.149 | 2,085.21 | 0 | — | 否 | [数据](../routecache-real4-c64-recovery-20261122-133927/2b-step-02/result.json) |
| 2B-step-03 | 158 | 8.984 | 8.987 | 8.766 | 2,347.19 | 0 | — | 否 | [数据](../routecache-real4-c64-recovery-20261122-133927/2b-step-03/result.json) |
| 2B-step-04 | 164 | 10.107 | 10.122 | 9.848 | 2,508.28 | 0 | — | 否 | [数据](../routecache-real4-c64-recovery-20261122-133927/2b-step-04/result.json) |
| 2B-step-05 | 146 | 11.230 | 11.233 | 10.863 | 3,160.54 | 0 | — | 否 | [数据](../routecache-real4-c64-recovery-20261122-133927/2b-step-05/result.json) |
| 2B-step-06 | 158 | 12.914 | 12.911 | 10.241 | 15,811.84 | 309 | request_timeout、completion_deficit_under_load | 否 | [数据](../routecache-real4-c64-recovery-20261122-133927/2b-step-06/result.json) |

最后未检出过载的实测档为 11.230 RPS，首个已观测崩塌档为 12.914 RPS。六档 P99 全部高于 1,000 ms。恢复轮在安全红线触发后结束，二分次数 0，600 秒上限复验未执行，没有可报告的 R_sla_max。 [原始阶梯表](../routecache-real4-c64-recovery-20261122-133927/ceiling-sweep.csv) · [各档完整门禁](../routecache-real4-c64-recovery-20261122-133927/summary.json)

## 7. 逐轮证据索引

| 轮次目录时间 | 执行与停止位置 | 可追溯证据 |
| --- | --- | --- |
| 10:45 Qwen 初版 | 阶段 0 通过 15/18。三类负样本均已进入向量检索，却被 L3 fast_accept 错误回放。 | [原报告](../routecache-real4-comprehensive-20261122-104550/report.md) · [预检](../routecache-real4-comprehensive-20261122-104550/preflight.json) |
| 11:36 语义规则两版 | 归档样本 881 条，其中 576 条真改写和 305 条负样本。已归档 Go 测试、vet、结构、ONNX 和三类规则离线回归。 | 归档样本日志（原始记录路径 `<workspace/routecache-real4-comprehensive-guard-202611-22-113627/offline-regression.log>`） · 最终回归（原始记录路径 `<workspace/routecache-real4-comprehensive-guard-202611-22-113627-final/guard-final-regression.log>`） · Go 测试（原始记录路径 `<workspace/routecache-real4-comprehensive-guard-202611-22-113627-final/go-test.log>`） · vet（原始记录路径 `<workspace/routecache-real4-comprehensive-guard-202611-22-113627-final/go-vet.log>`） · 结构（原始记录路径 `<workspace/routecache-real4-comprehensive-guard-202611-22-113627-final/structurecheck.log>`） · ONNX（原始记录路径 `<workspace/routecache-real4-comprehensive-guard-202611-22-113627-final/onnx-test.log>`） |
| 12:37 Qwen 语义修复后 | 阶段 0 通过 18/18。C64 Gateway 36,163 次错误，阶段 2 只到标定预热。 | [详细错误报告](../routecache-real4-comprehensive-guard-202611-22-113627-fi-f23d7903/error-report.md) |
| 13:39 Qwen 恢复轮 | 阶段 0 通过 18/18。C64 和 2A 完成。2B 第六档过载并摘除健康副本，二分与 2C 未执行。 | [原报告](../routecache-real4-c64-recovery-20261122-133927/report.md) · [过载证据](../routecache-real4-c64-recovery-20261122-133927/break-evidence.json) |
| 15:57 DeepSeek Coder 33B GPTQ INT4 | 阶段 0 通过 1/18。四副本 seed-01 都拒答，HTTP 200 且 stop，正式压测未启动。 | [拒答案例](../routecache-real4-deepseek33b-int4-20261122-155721/error-report.md) · 模板与样本（原始记录路径 `<workspace/routecache-real4-deepseek33b-int4-20261122-155721/preflight-prompt-evidence.json>`） |
| 16:47 DeepSeek R1 32B AWQ | 阶段 0 通过 8/18。seed-01 四副本正确。hard_entity 锚点改写了正文和标点，等待落库被跳过，负样本回源但向量未查。 | [预检失败](../routecache-real4-deepseek-r1-32b-int4-20261122-164744/error-report.md) |
| 17:20 逐字模板 | seed-01 逐字 4/4，hard_entity 锚点逐字 0/4。实际使用半角冒号 U+003A，标准是全角 U+FF1A。完整预检未启动。 | [逐字差异](../routecache-real4-deepseek-r1-32b-verbatim-20261122-172042/error-report.md) |
| 17:28 全角模板 | 首轮断言读取不存在的日志字段。修正后定向核验 9/9，hard_entity 实际检索并回源。完整预检在 hard_attribute 停住，通过 12/18。 | 断言修正（原始记录路径 `<workspace/routecache-real4-deepseek-r1-32b-ff1a-20261122-172808/checker-correction.json>`） · [门禁报告](../routecache-real4-deepseek-r1-32b-ff1a-20261122-172808/verified-run/error-report.md) |
| 17:42 DeepSeek 双口径 | 阶段 0 通过 18/18，C64 两臂各 600 秒完成。旧脚本混计 length 并按只允许预热原文核验，正式开环未启动。 | [原报告](../routecache-real4-deepseek-r1-32b-dual-audit-20261122-174236/report.md) · 13 条回放差异（原始记录路径 `<workspace/routecache-real4-deepseek-r1-32b-dual-audit-20261122-174236/replay-differences.json>`） |
| 18:02 首轮闭环寻优 | DeepSeek 引用 17:42 的 C64，无新增实测。Qwen C64 600 秒完成，C128 短测触发健康摘除。 | [原报告](../routecache-real4-closed-concurrency-20261122-180217/report.md) · [C128 实例状态](../routecache-real4-closed-concurrency-20261122-180217/qwen/1b-c128-scout-gateway/c64-live-evidence.json) |
| 19:31 DeepSeek 开环准备 | 按要求取消启动。目录内预检是历史引用，本轮没有 2A、2B、2C 在线数据。 | 历史 C64 引用（原始记录路径 `<workspace/routecache-real4-deepseek-r1-32b-open-20261122-193109/c64-reference.json>`） |
| 19:37 两模型闭环寻优 | 两模型各自阶段 0 通过 18/18。DeepSeek C48 复验改变短测结论。Qwen C65 短测结束后用户停测。 | [DeepSeek 原总表](../routecache-real4-closed-boundary-20261122-193714/deepseek/closed-sweep.json) · Qwen C65 对账（原始记录路径 `<workspace/routecache-real4-closed-boundary-20261122-193714/qwen/stopped-reconciliation.json>`） |

本次汇总沿用同一 150,000 条唯一正式请求和 72 条锚点，JSON 替代口径 tool_supported=false。两模型当前轮的三件套与恢复构建一致，最新轮使用 AIPerf 0.13.0。当前构建首块 15,000 ms，网关排队 10,000 ms，单副本 8K、32 序列。DeepSeek 共用实际核验通过的 U+FF1A 模板。 构建与数据 SHA256（原始记录路径 `<workspace/routecache-real4-closed-boundary-20261122-193714/deepseek/selected-build.json>`） · 完整数据分布（原始记录路径 `<workspace/routecache-real4-closed-boundary-20261122-193714/deepseek/workload-manifest.json>`） · 冻结模板（原始记录路径 `<workspace/routecache-real4-closed-boundary-20261122-193714/deepseek/r1-empty-think.jinja>`）

| 项目 | SHA256 |
| --- | --- |
| Gateway | 6ec8b3881c4b85ace02f6a71855894e6fe42c76b1d8e93dac5d8a5672078d1e0 |
| 配置 | 840b656eb1d2e5a5b376dfd72bfc40bad046e9182562de08c86219ba5fa9ce38 |
| Embedding | 985a5f09aa614204089ae688d0417c69dfd503c40f753a56147c5b0522824877 |
| 冻结数据归档 | 7cdb1a7453c6c730a261374455f2eb0cb34d13d13686446efb2d9be0b1a69ba6 |
| DeepSeek 模板 | 61dac22ca7fa9c4a4731f6913beaa37a9ebb8997e6ea83a820eb63215ba50663 |

### 原始请求与缓存快照

| 定位档位 | 逐请求核验 | cache-before | cache-after | 原始归档 |
| --- | --- | --- | --- | --- |
| DeepSeek C48 120 s | 请求明细（原始记录路径 `<workspace/routecache-real4-closed-boundary-20261122-193714/deepseek/1B-C048-bisect-01-gateway/requests-verified.csv>`） | [压测前](../routecache-real4-closed-boundary-20261122-193714/deepseek/1b-c048-bisect-01-gateway/cache-before.json) | [压测后](../routecache-real4-closed-boundary-20261122-193714/deepseek/1b-c048-bisect-01-gateway/cache-after.json) | AIPerf 原始（原始记录路径 `<workspace/routecache-real4-closed-boundary-20261122-193714/deepseek/1B-C048-bisect-01-gateway/raw-aiperf.tar.gz>`） |
| DeepSeek C48 300 s | 请求明细（原始记录路径 `<workspace/routecache-real4-closed-boundary-20261122-193714/deepseek/1B-C048-confirm-01-gateway/requests-verified.csv>`） | [压测前](../routecache-real4-closed-boundary-20261122-193714/deepseek/1b-c048-confirm-01-gateway/cache-before.json) | [压测后](../routecache-real4-closed-boundary-20261122-193714/deepseek/1b-c048-confirm-01-gateway/cache-after.json) | AIPerf 原始（原始记录路径 `<workspace/routecache-real4-closed-boundary-20261122-193714/deepseek/1B-C048-confirm-01-gateway/raw-aiperf.tar.gz>`） |
| Qwen C128 | 请求明细（原始记录路径 `<workspace/routecache-real4-closed-concurrency-20261122-180217/qwen/1B-C128-scout-gateway/requests-verified.csv>`） | [压测前](../routecache-real4-closed-concurrency-20261122-180217/qwen/1b-c128-scout-gateway/cache-before.json) | [压测后](../routecache-real4-closed-concurrency-20261122-180217/qwen/1b-c128-scout-gateway/cache-after.json) | AIPerf 原始（原始记录路径 `<workspace/routecache-real4-closed-concurrency-20261122-180217/qwen/1B-C128-scout-gateway/raw-aiperf.tar.gz>`） |
| Qwen C65 120 s | 请求明细（原始记录路径 `<workspace/routecache-real4-closed-boundary-20261122-193714/qwen/1B-C065-bisect-01-gateway/requests-verified.csv>`） | [压测前](../routecache-real4-closed-boundary-20261122-193714/qwen/1b-c065-bisect-01-gateway/cache-before.json) | [压测后](../routecache-real4-closed-boundary-20261122-193714/qwen/1b-c065-bisect-01-gateway/cache-after.json) | AIPerf 原始（原始记录路径 `<workspace/routecache-real4-closed-boundary-20261122-193714/qwen/1B-C065-bisect-01-gateway/raw-aiperf.tar.gz>`） |
| Qwen 开环过载 | 请求明细（原始记录路径 `<workspace/routecache-real4-c64-recovery-20261122-133927/2B-step-06/requests-verified.csv>`） | [压测前](../routecache-real4-c64-recovery-20261122-133927/2b-step-06/cache-before.json) | [压测后](../routecache-real4-c64-recovery-20261122-133927/2b-step-06/cache-after.json) | AIPerf 原始（原始记录路径 `<workspace/routecache-real4-c64-recovery-20261122-133927/2B-step-06/raw-aiperf.tar.gz>`） |

| 本轮模型 | 原始证据归档 | SHA256 | 停机核验 | 运行时间线 |
| --- | --- | --- | --- | --- |
| DeepSeek | 打包证据（原始记录路径 `<workspace/routecache-real4-closed-boundary-20261122-193714/deepseek/closed-evidence.tar.gz>`） | SHA256 校验清单（原始记录路径 `<workspace/routecache-real4-closed-boundary-20261122-193714/deepseek/closed-evidence.sha256>`） | 清理核验（原始记录路径 `<workspace/routecache-real4-closed-boundary-20261122-193714/deepseek/final-cleanup.json>`） | 完整时间线（原始记录路径 `<workspace/routecache-real4-closed-boundary-20261122-193714/deepseek/progress.jsonl>`） |
| Qwen | 打包证据（原始记录路径 `<workspace/routecache-real4-closed-boundary-20261122-193714/qwen/closed-evidence.tar.gz>`） | SHA256 校验清单（原始记录路径 `<workspace/routecache-real4-closed-boundary-20261122-193714/qwen/closed-evidence.sha256>`） | 清理核验（原始记录路径 `<workspace/routecache-real4-closed-boundary-20261122-193714/qwen/final-cleanup.json>`） | 完整时间线（原始记录路径 `<workspace/routecache-real4-closed-boundary-20261122-193714/qwen/progress.jsonl>`） |

逐臂明细包含 49 个 AIPerf 组的原生 TTFT、TPOT、错误、分窗数据、构建及原始证据绝对路径。离线逐一核对 49 份有 SHA256 凭证的原始 AIPerf 归档和两份新运行包。行保留原脚本计数，另列已确认的传输错误修正值，历史未记录的 length 保持为空。 逐臂指标 CSV（原始记录路径 `<workspace/routecache-real4-test-audit-20261122-222346/arm-metrics.csv>`）

基于规则初版和最终版的离线样本不计入 49 个在线组。Go 语料审计日志另有 recall_blocked=40、negative_unenforceable=16 的背景诊断，与冻结负样本抽样门禁是两项检查。 保留原始审计与规则回归日志（原始记录路径 `<workspace/routecache-real4-comprehensive-guard-202611-22-113627-final/guard-final-regression.log>`）
