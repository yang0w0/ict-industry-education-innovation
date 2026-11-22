# AIPerf C32 full-gateway comparison — 2026-11-13

**测量完整性和完整运行健康检查均通过。**

Order: baseline R1 → gateway R1 → gateway R2 → baseline R2. Each arm dispatches for 60 seconds, concurrency 32, grace 120 seconds.
Baseline: same binary, all caches disabled, round_robin. Gateway: frozen full-profile.json; fresh L1/L2 and separate writable G1/G2 vector-bank copies.
原生主表：TTFT 为 AIPerf 原生分位，平均 TPOT/ITL 为原生 inter_token_latency（含缓存回放零值）；RPS 使用原生计量窗口。正的改善百分比表示更好，负值表示退化。

## round1

| 指标 | 基线 | 网关 | 改善 |
|---|---:|---:|---:|
| TTFT P50 (ms) | 211.711 | 199.885 | 5.586% |
| TTFT P95 (ms) | 428.393 | 401.747 | 6.220% |
| TTFT P99 (ms) | 430.584 | 443.586 | -3.020% |
| 平均 TPOT/ITL，AIPerf (ms) | 13.443 | 7.537 | 43.936% |
| RPS (requests/s) | 15.614 | 26.637 | 70.599% |
| 全请求 Mock TPOT，回放计0 (ms/work unit) | 14.231 | 8.004 | 43.755% |
| 仅可见回源 Mock TPOT (ms/work unit) | 14.231 | 12.251 | 13.913% |

## round2

| 指标 | 基线 | 网关 | 改善 |
|---|---:|---:|---:|
| TTFT P50 (ms) | 209.006 | 199.790 | 4.409% |
| TTFT P95 (ms) | 427.768 | 400.305 | 6.420% |
| TTFT P99 (ms) | 429.908 | 415.358 | 3.384% |
| 平均 TPOT/ITL，AIPerf (ms) | 13.441 | 7.516 | 44.083% |
| RPS (requests/s) | 15.621 | 26.743 | 71.200% |
| 全请求 Mock TPOT，回放计0 (ms/work unit) | 14.227 | 7.982 | 43.894% |
| 仅可见回源 Mock TPOT (ms/work unit) | 14.227 | 12.239 | 13.975% |

## pooled

| 指标 | 基线 | 网关 | 改善 |
|---|---:|---:|---:|
| TTFT P50 (ms) | 209.871 | 199.844 | 4.778% |
| TTFT P95 (ms) | 428.181 | 401.043 | 6.338% |
| TTFT P99 (ms) | 430.100 | 420.157 | 2.312% |
| 平均 TPOT/ITL，AIPerf (ms) | 13.442 | 7.526 | 44.010% |
| RPS (requests/s) | 15.617 | 26.690 | 70.900% |
| 全请求 Mock TPOT，回放计0 (ms/work unit) | 14.229 | 7.993 | 43.825% |
| 仅可见回源 Mock TPOT (ms/work unit) | 14.229 | 12.245 | 13.944% |

## 完整性与命中

| 臂 | 派发 | HTTP错误 | 正确复用 | 正确L3 HIT | 错复用 | NEW复用 |
|---|---:|---:|---:|---:|---:|---:|
| baseline_r1 | 970 | 0 | 0 | 0 | 0 | 0 |
| gateway_r1 | 1653 | 0 | 573 | 573 | 0 | 0 |
| gateway_r2 | 1659 | 0 | 577 | 577 | 0 | 0 |
| baseline_r2 | 970 | 0 | 0 | 0 | 0 | 0 |

HTTP/GT/原生指标完整性：PASS；完整运行健康检查：PASS

缓存层分布、完整开关、投机请求及取消、各层写入/提升、判定服务计数、库身份和进程回收均保留在各臂原始报告与冻结协议中。
两轮合并 TTFT 使用全部逐请求样本重算线性分位；RPS 为完成总数除以∑(该臂请求数/原生RPS)，与AIPerf observation窗口一致。benchmark_duration字段采用另一时间范围，不能代替RPS窗口。初版派生报告已原样保留在before-report-review；本次仅修正派生报告，未重发压、未修改任何原始指标。

## 边界

- C32/60s x4 locally authorized Mock comparison, not the C32/600s formal protocol.
- Baseline is the same gateway binary with all caches disabled and round_robin routing, not a direct upstream.
- Primary TTFT percentiles and ITL mean are AIPerf native values; native ITL includes cached-replay zero values.
- Mock server TPOT is separately labelled per output work unit; full-request mean counts successful cache replay as zero.
- No statistic establishes real model token generation speed or real semantic judge accuracy.
- Every measured process must exit0 without OS force; any semantic-worker join/drain failure is reported separately from HTTP success. Two short rounds do not establish long-run sustainable throughput.
- Each arm dispatches an original balanced workload prefix; closed-loop throughput produces different prefix lengths.
- Gateway and Mock processes reset per arm, and writable vector stores reset per gateway round; embedding/reranker/judge processes are shared, so evolving dependency warm-state remains a limitation.
- Two rounds are a repeatability check, not a statistical confidence interval.
