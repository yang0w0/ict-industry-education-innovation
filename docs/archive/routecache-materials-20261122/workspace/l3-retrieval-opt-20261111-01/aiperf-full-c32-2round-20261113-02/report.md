# AIPerf C32 full-gateway comparison — 2026-11-13

**测量已完成，完整运行健康检查未通过。** 两轮网关关闭时分别仍有995/1013个语义任务排队；8秒排空超时，内部强制取消且worker未join，进程均退出1。HTTP/GT测量完整，但不能据此宣称全开链路健康或持续吞吐达标。

Order: baseline R1 → gateway R1 → gateway R2 → baseline R2. Each arm dispatches for 60 seconds, concurrency 32, grace 120 seconds.
Baseline: same binary, all caches disabled, round_robin. Gateway: frozen full-profile.json; fresh L1/L2 and separate writable G1/G2 vector-bank copies.
原生主表：TTFT 为 AIPerf 原生分位，平均 TPOT/ITL 为原生 inter_token_latency（含缓存回放零值）；RPS 使用原生计量窗口。正的改善百分比表示更好，负值表示退化。

## round1

| 指标 | 基线 | 网关 | 改善 |
|---|---:|---:|---:|
| TTFT P50 (ms) | 252.874 | 215.367 | 14.832% |
| TTFT P95 (ms) | 431.118 | 605.298 | -40.402% |
| TTFT P99 (ms) | 460.862 | 691.724 | -50.094% |
| 平均 TPOT/ITL，AIPerf (ms) | 13.630 | 7.738 | 43.224% |
| RPS (requests/s) | 15.370 | 24.608 | 60.104% |
| 全请求 Mock TPOT，回放计0 (ms/work unit) | 14.429 | 8.186 | 43.267% |
| 仅可见回源 Mock TPOT (ms/work unit) | 14.429 | 11.697 | 18.937% |

## round2

| 指标 | 基线 | 网关 | 改善 |
|---|---:|---:|---:|
| TTFT P50 (ms) | 225.152 | 213.117 | 5.345% |
| TTFT P95 (ms) | 430.677 | 574.878 | -33.482% |
| TTFT P99 (ms) | 443.619 | 679.715 | -53.221% |
| 平均 TPOT/ITL，AIPerf (ms) | 13.681 | 7.679 | 43.871% |
| RPS (requests/s) | 15.332 | 24.699 | 61.090% |
| 全请求 Mock TPOT，回放计0 (ms/work unit) | 14.476 | 8.125 | 43.870% |
| 仅可见回源 Mock TPOT (ms/work unit) | 14.476 | 11.701 | 19.169% |

## pooled

| 指标 | 基线 | 网关 | 改善 |
|---|---:|---:|---:|
| TTFT P50 (ms) | 240.229 | 214.232 | 10.822% |
| TTFT P95 (ms) | 430.914 | 592.254 | -37.441% |
| TTFT P99 (ms) | 453.309 | 688.111 | -51.797% |
| 平均 TPOT/ITL，AIPerf (ms) | 13.655 | 7.708 | 43.550% |
| RPS (requests/s) | 15.351 | 24.654 | 60.598% |
| 全请求 Mock TPOT，回放计0 (ms/work unit) | 14.453 | 8.156 | 43.570% |
| 仅可见回源 Mock TPOT (ms/work unit) | 14.453 | 11.699 | 19.053% |

## 完整性与命中

| 臂 | 派发 | HTTP错误 | 正确复用 | 正确L3 HIT | 错复用 | NEW复用 |
|---|---:|---:|---:|---:|---:|---:|
| baseline_r1 | 954 | 0 | 0 | 0 | 0 | 0 |
| gateway_r1 | 1516 | 0 | 455 | 455 | 0 | 0 |
| gateway_r2 | 1538 | 0 | 470 | 470 | 0 | 0 |
| baseline_r2 | 954 | 0 | 0 | 0 | 0 | 0 |

HTTP/GT/原生指标完整性：PASS；完整运行健康检查：FAIL（语义任务排空/退出异常）

缓存层分布、完整开关、投机请求及取消、各层写入/提升、判定服务计数、库身份和进程回收均保留在各臂原始报告与冻结协议中。
两轮合并 TTFT 使用全部逐请求样本重算线性分位；RPS 为完成总数除以∑(该臂请求数/原生RPS)，与AIPerf observation窗口一致。benchmark_duration字段采用另一时间范围，不能代替RPS窗口。初版派生报告已原样保留在before-report-review；本次仅修正派生报告，未重发压、未修改任何原始指标。

## 边界

- C32/60s x4 locally authorized Mock comparison, not the C32/600s formal protocol.
- Baseline is the same gateway binary with all caches disabled and round_robin routing, not a direct upstream.
- Primary TTFT percentiles and ITL mean are AIPerf native values; native ITL includes cached-replay zero values.
- Mock server TPOT is separately labelled per output work unit; full-request mean counts successful cache replay as zero.
- No statistic establishes real model token generation speed or real semantic judge accuracy.
- Both gateway processes exited 1 after an 8s semantic-worker drain timeout and forced internal cancellation. HTTP measurements passed; full-run health and sustained throughput did not pass verification.
- Each arm dispatches an original balanced workload prefix; closed-loop throughput produces different prefix lengths.
- Gateway and Mock processes reset per arm, and writable vector stores reset per gateway round; embedding/reranker/judge processes are shared, so evolving dependency warm-state remains a limitation.
- Two rounds are a repeatability check, not a statistical confidence interval.
