# ROUTING-CONFIRMATORY-PILOT

Date: 2026-09-30 (Asia/Shanghai).  
Status: completed; **stopped after this pilot pending review**.

## Executive result

在 balanced trace、batching=`none`、cache disabled 条件下，F4 的 backend selection 跟随性能镜像翻转：mild heterogeneity 的 9/9 matched seed-round forward/mirror 对都把多数请求放到当时较快的 backend；legacy heterogeneity 也是 9/9。Homogeneous control 下没有较快节点，F4 相对 F2 的 TTFT 与 paired TPOT 差异接近 0。
收益大小依赖异构程度：F4 相对 F2 的 run-level TTFT P50 平均差为 homogeneous +0.4–0.5 ms、mild 约 −32 ms、legacy 约 −156 ms。mild 场景中 P95/P99 平均反而变慢（约 +29–44 ms / +72–97 ms），因此 median routing gain 不代表尾部全面改善。Legacy 的 P95/P99 平均改善但幅度远小于 P50。该 pilot 支持“当前 service-curve router 能在这些 Mock 条件下识别并偏向快节点”，不证明真实推理后端表现或普遍收益。

## Scope and frozen protocol

本轮执行 162/162 runs：3 scenarios × 2 topologies × 3 workload seeds × 3 rounds × F1/F2/F4。未运行 1080-cell formal matrix、cache pilot 或 batching sensitivity。F1=direct baseline，F2=gateway round-robin passthrough，F4=service-curve routing。

| Factor | Frozen value |
|---|---|
| Batching | `none`，三种 face 的 mock backend 均使用该 profile |
| Cache | disabled；全部 run `STORED_HIT=0`, `MERGE_WAITER=0` |
| Scenarios (A/B base ms, TPOT ms) | homogeneous 120/8 + 120/8; mild 120/8 + 150/10; legacy 120/8 + 260/14 |
| Mirror | 仅交换 A/B base latency 与 TPOT；forward/mirrored 分开统计 |
| Workload | 300 requests, 5 req/s, 60s, concurrency 48, repeat ratio 0.5, dataset 20, prefix pool 1, length mix 30/20/40/10, balanced, no warmup |
| Seeds and rounds | seeds 20260929, 20260930, 20261001; 3 rounds/seed |
| Trace reuse | 每 seed 仅生成一条 trace；在所有 scenario/topology/face/round 复用相同 bytes。三轮是重复运行，不是九条独立 workload realization |
| Balanced order | block shuffle seed 20260928; round 1 `F1,F2,F4`, round 2 `F2,F4,F1`, round 3 `F4,F1,F2`（每个 face 在三轮各占一次顺序位置） |
| Schedule SHA-256 | `ce6c689254c5ba7a3102e9ffb6de36803a1a33355c99358c6a2de07493ad9d31` |
| Dispatch capacity | same 300-request trace to local sink; 300/300, zero errors/incomplete, dispatch P95 1.084 ms; concurrency 48 retained |

每 run 都独立启动 backend 和被测服务；F1/F2 的 RR backend allocation 按 tier、请求数及 token workload 检查，F4 检查 planned trace tier balance，避免把 router 的真实非均匀分配误判为输入 trace 不平衡。

## Validity gates and evidence

| Gate | Result |
|---|---|
| Scheduled runs | **162/162 PASS**, 0 INVALID |
| Rows and completion | 48,600 measured rows; every run 300/300 successful, zero errors and zero incomplete |
| Dispatch lateness | all runs P95 ≤100 ms; worst run-level P95 = `1.325 ms` |
| Cache | 0 stored hits and 0 merge waiters in every cell |
| F1/F2 length-tier × backend | passed in all 108 controls |
| F4 decision provenance | 54/54 strict independent checks PASS: 16,200 CSV-routed requests matched 16,200 decision snapshots, no missing request IDs, no chronology violations |
| Scrape and fallback attribution | F4 end-of-run scrape validity/freshness passed 54/54; all 16,200 decisions classified `mixed_with_fallback`; none labeled full backend telemetry |
| Frozen artifacts | schedule/config/binary/trace hashes all match frozen plan; see `pilot/independent-audit.json` |

The original provenance validator only requires at least one routed request; the independent audit therefore additionally required exactly 300 unique routed request IDs and snapshot coverage for all 300 per F4 run. The independent audit passed. For F1, baseline CSV does not populate `request_id`; paired comparisons correctly use the preregistered `trace_index`.

### Decision telemetry provenance

Every F4 decision was `mixed_with_fallback` (16,200/16,200) and used both backend scrape and local/request-path/cluster/fallback signals. For participating backend-scrape fields, the independent audit checked 223,954 field samples: every one was marked valid; age at decision ranged 23.1–4,915.4 ms (median 2,465.1 ms), with no future sample or age arithmetic violation. End-of-run scrape snapshots were 146–4,255 ms old, below the 15 s gate. Participating field counts across candidate fields: GPU usage/backend-running/queue-depth/decode-queue/decoding-tokens each 32,400; local ledger fields each 32,400; prefix scrape fields 30,977; request-path EWMA TTFT/effective TPOT each 30,977; service-curve predicted TPOT fallback 30,061. Counts are per participating field (two candidates may contribute to one decision), not decision counts. No decision is described as full-backend-telemetry-driven.

## Across-run results

Table values are means of the nine run-level summaries for each scenario × topology; deltas are F4 minus the stated face (negative is lower latency). These are descriptive repeated-run summaries, not confidence intervals. TPOT is paired on positive-TPOT rows sharing the identical `trace_index`, then averaged per run; each pairing contained 300 indices.

| Scenario | Topology | F4 fast-node request / output-work share | F4 A/B request share | F4 A/B output-work share | F1/F2/F4 throughput QPS | ΔTTFT P50/P95/P99 vs F2 (ms) | ΔTTFT P50/P95/P99 vs F1 (ms) | Paired ΔTPOT vs F2 (ms) | Paired ΔTPOT vs F1 (ms) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| homogeneous | forward | n/a / n/a | 55.6% / 44.4% | 55.7% / 44.3% | 4.472 / 4.472 / 4.472 | 0.4 / 0.7 / 2.2 | 0.6 / 0.9 / 2.5 | 0.034 | 0.011 |
| homogeneous | mirrored | n/a / n/a | 53.9% / 46.1% | 56.4% / 43.6% | 4.474 / 4.474 / 4.476 | 0.4 / 0.6 / 2.0 | 0.6 / 0.8 / 2.0 | 0.005 | 0.006 |
| legacy_heterogeneous | forward | 95.9% / 94.7% | 95.9% / 4.1% | 94.7% / 5.3% | 4.135 / 4.136 / 4.471 | -155.9 / -21.1 / -21.5 | -155.8 / -21.0 / -16.0 | -2.641 | -2.631 |
| legacy_heterogeneous | mirrored | 95.0% / 94.3% | 5.0% / 95.0% | 5.7% / 94.3% | 4.131 / 4.130 / 4.471 | -155.9 / -10.3 / -12.9 | -155.9 / -10.2 / -12.2 | -2.583 | -2.587 |
| mildly_heterogeneous | forward | 94.5% / 92.1% | 94.5% / 5.5% | 92.1% / 7.9% | 4.389 / 4.392 / 4.472 | -32.2 / 44.4 / 97.2 | -32.2 / 44.6 / 96.8 | -0.855 | -0.854 |
| mildly_heterogeneous | mirrored | 86.9% / 86.3% | 13.1% / 86.9% | 13.7% / 86.3% | 4.383 / 4.384 / 4.471 | -32.1 / 29.5 / 72.5 | -32.1 / 29.6 / 72.2 | -0.677 | -0.694 |

Homogeneous A/B shares are intentionally shown as n/a for faster-node share; backend request shares by face and run are in the run-summary CSV. The table shows very small homogeneous differences, moderate median improvement but tail degradation under mild heterogeneity, and larger TTFT/TPOT improvements under legacy heterogeneity.

### Paired TPOT by length tier

Each value is the mean per-run paired TPOT delta (F4 minus F2 or F1) over the nine seed-round blocks; n=300 matched trace indices/run. Negative is lower TPOT for F4.

| Scenario | Topology | Tier | F4−F2 paired ΔTPOT ms | F4−F1 paired ΔTPOT ms |
|---|---|---|---:|---:|
| homogeneous | forward | short | 0.030 | 0.007 |
| homogeneous | forward | medium | 0.038 | 0.016 |
| homogeneous | forward | long | 0.036 | 0.014 |
| homogeneous | forward | xlong | 0.027 | 0.005 |
| homogeneous | mirrored | short | 0.006 | 0.006 |
| homogeneous | mirrored | medium | 0.006 | 0.009 |
| homogeneous | mirrored | long | 0.005 | 0.006 |
| homogeneous | mirrored | xlong | -0.002 | 0.000 |
| legacy_heterogeneous | forward | short | -2.519 | -2.511 |
| legacy_heterogeneous | forward | medium | -2.591 | -2.580 |
| legacy_heterogeneous | forward | long | -2.846 | -2.836 |
| legacy_heterogeneous | forward | xlong | -2.286 | -2.277 |
| legacy_heterogeneous | mirrored | short | -2.437 | -2.436 |
| legacy_heterogeneous | mirrored | medium | -2.619 | -2.625 |
| legacy_heterogeneous | mirrored | long | -2.716 | -2.724 |
| legacy_heterogeneous | mirrored | xlong | -2.415 | -2.421 |
| mildly_heterogeneous | forward | short | -0.834 | -0.831 |
| mildly_heterogeneous | forward | medium | -0.907 | -0.902 |
| mildly_heterogeneous | forward | long | -0.886 | -0.886 |
| mildly_heterogeneous | forward | xlong | -0.691 | -0.697 |
| mildly_heterogeneous | mirrored | short | -0.815 | -0.831 |
| mildly_heterogeneous | mirrored | medium | -0.192 | -0.212 |
| mildly_heterogeneous | mirrored | long | -0.842 | -0.858 |
| mildly_heterogeneous | mirrored | xlong | -0.572 | -0.592 |

### Mirror-following

| Scenario | Matched seed×round pairs | Both forward and mirror select majority to fast node | Mean fast-node request share forward / mirror | Mean fast-node output-work share forward / mirror | Mean A request share forward → mirror |
|---|---:|---:|---:|---:|---:|
| mildly_heterogeneous | 9 | 9/9 | 94.5% / 86.9% | 92.1% / 86.3% | 94.5% → 13.1% |
| legacy_heterogeneous | 9 | 9/9 | 95.9% / 95.0% | 94.7% / 94.3% | 95.9% → 5.0% |

The direction follows the performance assignment in every matched block for both heterogeneous scenarios. Mild mirrored assignment has lower/greater spread in selection strength (fast-node share min/max across its nine mirror blocks is reported in `aggregate-results.json`); this matters when interpreting the size of gain. Homogeneous has no fast backend by design.

### Every seed × round block

`ΔTTFT` columns are F4 minus F2 P50/P95/P99; `vs F1 P50` is shown separately. Paired TPOT values are F4 minus baseline overall means. Absolute F1/F2/F4 TTFT percentiles, TPOT summaries, throughput, request shares, output-token shares, and raw CSV path for all 162 runs are in `pilot/pilot-run-summary.csv`; detailed paired per-tier JSON for every block is under `pilot/paired-tpot/`.

| Scenario | Topology | Seed | Round | F4 A/B request share | F4 A/B output-work share | Fast-node request / work share | ΔTTFT vs F2 P50/P95/P99 ms | ΔTTFT vs F1 P50 ms | Paired ΔTPOT vs F2 / F1 ms | QPS F1/F2/F4 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| homogeneous | forward | 20260929 | 1 | 61.3%/38.7% | 72.7%/27.3% | n/a / n/a | 0.4/0.4/2.9 | 0.5 | -0.007 / -0.033 | 4.537 / 4.541 / 4.540 |
| homogeneous | forward | 20260929 | 2 | 62.3%/37.7% | 68.6%/31.4% | n/a / n/a | 0.3/0.5/2.9 | 0.5 | -0.008 / 0.008 | 4.536 / 4.536 / 4.538 |
| homogeneous | forward | 20260929 | 3 | 63.3%/36.7% | 71.8%/28.2% | n/a / n/a | 0.4/0.4/-0.5 | 0.6 | -0.002 / 0.003 | 4.539 / 4.536 / 4.538 |
| homogeneous | forward | 20260930 | 1 | 33.0%/67.0% | 44.1%/55.9% | n/a / n/a | 0.5/0.7/2.1 | 0.6 | 0.022 / 0.009 | 4.418 / 4.416 / 4.416 |
| homogeneous | forward | 20260930 | 2 | 75.0%/25.0% | 68.9%/31.1% | n/a / n/a | 0.5/1.2/5.3 | 0.8 | 0.092 / 0.099 | 4.421 / 4.418 / 4.424 |
| homogeneous | forward | 20260930 | 3 | 37.0%/63.0% | 45.2%/54.8% | n/a / n/a | 0.3/0.0/0.7 | 0.4 | 0.010 / 0.016 | 4.424 / 4.425 / 4.428 |
| homogeneous | forward | 20261001 | 1 | 56.7%/43.3% | 43.5%/56.5% | n/a / n/a | 0.4/0.5/-5.5 | 0.6 | 0.012 / 0.011 | 4.458 / 4.459 / 4.453 |
| homogeneous | forward | 20261001 | 2 | 63.3%/36.7% | 42.8%/57.2% | n/a / n/a | 0.9/1.8/4.4 | 0.5 | 0.195 / -0.006 | 4.460 / 4.459 / 4.455 |
| homogeneous | forward | 20261001 | 3 | 48.3%/51.7% | 43.2%/56.8% | n/a / n/a | 0.3/0.5/7.4 | 0.4 | -0.012 / -0.005 | 4.452 / 4.455 / 4.454 |
| homogeneous | mirrored | 20260929 | 1 | 56.0%/44.0% | 68.8%/31.2% | n/a / n/a | 0.4/0.7/0.3 | 0.6 | 0.027 / 0.040 | 4.549 / 4.547 / 4.541 |
| homogeneous | mirrored | 20260929 | 2 | 60.3%/39.7% | 62.8%/37.2% | n/a / n/a | 0.5/0.7/0.2 | 0.6 | -0.004 / 0.006 | 4.548 / 4.547 / 4.550 |
| homogeneous | mirrored | 20260929 | 3 | 63.0%/37.0% | 69.9%/30.1% | n/a / n/a | 0.3/0.6/2.5 | 0.4 | 0.010 / 0.008 | 4.541 / 4.547 / 4.547 |
| homogeneous | mirrored | 20260930 | 1 | 36.0%/64.0% | 44.0%/56.0% | n/a / n/a | 0.6/1.1/10.5 | 0.7 | 0.018 / 0.011 | 4.414 / 4.418 / 4.419 |
| homogeneous | mirrored | 20260930 | 2 | 32.7%/67.3% | 43.0%/57.0% | n/a / n/a | 0.2/0.2/2.8 | 0.6 | 0.001 / 0.015 | 4.416 / 4.415 / 4.417 |
| homogeneous | mirrored | 20260930 | 3 | 39.0%/61.0% | 50.6%/49.4% | n/a / n/a | 0.4/0.3/0.3 | 0.6 | 0.015 / 0.002 | 4.422 / 4.427 / 4.427 |
| homogeneous | mirrored | 20261001 | 1 | 59.3%/40.7% | 51.7%/48.3% | n/a / n/a | 0.2/0.1/-2.1 | 0.3 | -0.085 / -0.090 | 4.458 / 4.456 / 4.474 |
| homogeneous | mirrored | 20261001 | 2 | 69.0%/31.0% | 58.3%/41.7% | n/a / n/a | 0.6/1.2/2.4 | 0.7 | 0.049 / 0.020 | 4.456 / 4.457 / 4.457 |
| homogeneous | mirrored | 20261001 | 3 | 69.3%/30.7% | 58.1%/41.9% | n/a / n/a | 0.6/0.5/1.5 | 0.8 | 0.011 / 0.044 | 4.458 / 4.456 / 4.455 |
| legacy_heterogeneous | forward | 20260929 | 1 | 95.7%/4.3% | 95.0%/5.0% | 95.7% / 95.0% | -156.1/-32.0/-17.4 | -156.1 | -2.642 / -2.621 | 4.281 / 4.277 / 4.545 |
| legacy_heterogeneous | forward | 20260929 | 2 | 95.7%/4.3% | 95.0%/5.0% | 95.7% / 95.0% | -156.3/-20.1/-0.9 | -156.2 | -2.618 / -2.624 | 4.275 / 4.280 / 4.547 |
| legacy_heterogeneous | forward | 20260929 | 3 | 95.3%/4.7% | 94.0%/6.0% | 95.3% / 94.0% | -155.8/-0.8/-52.9 | -155.7 | -2.608 / -2.618 | 4.274 / 4.269 / 4.541 |
| legacy_heterogeneous | forward | 20260930 | 1 | 96.0%/4.0% | 95.0%/5.0% | 96.0% / 95.0% | -155.7/-25.7/-72.4 | -155.7 | -2.653 / -2.615 | 4.039 / 4.041 / 4.414 |
| legacy_heterogeneous | forward | 20260930 | 2 | 96.3%/3.7% | 95.4%/4.6% | 96.3% / 95.4% | -156.1/-47.0/-76.3 | -156.1 | -2.685 / -2.659 | 4.049 / 4.049 / 4.426 |
| legacy_heterogeneous | forward | 20260930 | 3 | 96.3%/3.7% | 95.4%/4.6% | 96.3% / 95.4% | -156.1/-63.9/-72.4 | -156.0 | -2.677 / -2.656 | 4.048 / 4.047 / 4.422 |
| legacy_heterogeneous | forward | 20261001 | 1 | 96.0%/4.0% | 94.0%/6.0% | 96.0% / 94.0% | -155.5/-0.3/35.7 | -155.5 | -2.639 / -2.617 | 4.083 / 4.084 / 4.448 |
| legacy_heterogeneous | forward | 20261001 | 2 | 96.0%/4.0% | 94.0%/6.0% | 96.0% / 94.0% | -155.6/0.4/30.2 | -155.5 | -2.579 / -2.630 | 4.085 / 4.091 / 4.451 |
| legacy_heterogeneous | forward | 20261001 | 3 | 96.0%/4.0% | 94.0%/6.0% | 96.0% / 94.0% | -155.6/-0.5/32.9 | -155.6 | -2.668 / -2.641 | 4.083 / 4.085 / 4.447 |
| legacy_heterogeneous | mirrored | 20260929 | 1 | 5.0%/95.0% | 5.9%/94.1% | 95.0% / 94.1% | -156.1/-0.1/-43.0 | -156.2 | -2.581 / -2.576 | 4.148 / 4.149 / 4.543 |
| legacy_heterogeneous | mirrored | 20260929 | 2 | 5.0%/95.0% | 5.9%/94.1% | 95.0% / 94.1% | -155.7/-0.2/-38.2 | -155.8 | -2.617 / -2.618 | 4.143 / 4.142 / 4.531 |
| legacy_heterogeneous | mirrored | 20260929 | 3 | 5.0%/95.0% | 5.9%/94.1% | 95.0% / 94.1% | -156.1/-0.2/-56.2 | -156.1 | -2.594 / -2.593 | 4.151 / 4.148 / 4.542 |
| legacy_heterogeneous | mirrored | 20260930 | 1 | 4.0%/96.0% | 5.8%/94.2% | 96.0% / 94.2% | -155.6/-34.9/-1.5 | -155.7 | -2.648 / -2.672 | 4.162 / 4.159 / 4.416 |
| legacy_heterogeneous | mirrored | 20260930 | 2 | 4.0%/96.0% | 5.8%/94.2% | 96.0% / 94.2% | -155.7/-16.3/0.4 | -155.7 | -2.640 / -2.635 | 4.165 / 4.164 / 4.414 |
| legacy_heterogeneous | mirrored | 20260930 | 3 | 4.0%/96.0% | 5.8%/94.2% | 96.0% / 94.2% | -156.1/-41.4/0.6 | -156.1 | -2.621 / -2.643 | 4.171 / 4.173 / 4.425 |
| legacy_heterogeneous | mirrored | 20261001 | 1 | 6.3%/93.7% | 6.0%/94.0% | 93.7% / 94.0% | -155.6/-0.1/14.7 | -155.5 | -2.494 / -2.473 | 4.075 / 4.072 / 4.448 |
| legacy_heterogeneous | mirrored | 20261001 | 2 | 6.0%/94.0% | 5.0%/95.0% | 94.0% / 95.0% | -156.0/0.3/3.9 | -156.0 | -2.517 / -2.506 | 4.080 / 4.083 / 4.458 |
| legacy_heterogeneous | mirrored | 20261001 | 3 | 6.0%/94.0% | 5.0%/95.0% | 94.0% / 95.0% | -156.0/-0.1/2.7 | -156.0 | -2.535 / -2.570 | 4.081 / 4.080 / 4.458 |
| mildly_heterogeneous | forward | 20260929 | 1 | 94.0%/6.0% | 91.8%/8.2% | 94.0% / 91.8% | -32.1/30.4/55.3 | -32.0 | -0.836 / -0.838 | 4.541 / 4.537 / 4.538 |
| mildly_heterogeneous | forward | 20260929 | 2 | 94.0%/6.0% | 92.5%/7.5% | 94.0% / 92.5% | -32.5/35.1/88.4 | -32.5 | -0.839 / -0.825 | 4.549 / 4.548 / 4.546 |
| mildly_heterogeneous | forward | 20260929 | 3 | 94.3%/5.7% | 93.1%/6.9% | 94.3% / 93.1% | -31.8/54.9/108.4 | -31.8 | -0.800 / -0.805 | 4.537 / 4.539 / 4.536 |
| mildly_heterogeneous | forward | 20260930 | 1 | 93.7%/6.3% | 91.9%/8.1% | 93.7% / 91.9% | -31.9/53.9/99.4 | -31.9 | -0.848 / -0.851 | 4.283 / 4.281 / 4.416 |
| mildly_heterogeneous | forward | 20260930 | 2 | 94.7%/5.3% | 92.5%/7.5% | 94.7% / 92.5% | -31.9/64.3/100.7 | -31.8 | -0.842 / -0.829 | 4.283 / 4.289 / 4.415 |
| mildly_heterogeneous | forward | 20260930 | 3 | 94.7%/5.3% | 92.7%/7.3% | 94.7% / 92.7% | -32.4/30.4/83.8 | -32.3 | -0.860 / -0.842 | 4.293 / 4.296 / 4.422 |
| mildly_heterogeneous | forward | 20261001 | 1 | 97.0%/3.0% | 96.3%/3.7% | 97.0% / 96.3% | -32.5/83.5/124.6 | -32.5 | -0.894 / -0.913 | 4.343 / 4.345 / 4.460 |
| mildly_heterogeneous | forward | 20261001 | 2 | 94.0%/6.0% | 91.1%/8.9% | 94.0% / 91.1% | -32.3/30.4/111.0 | -32.3 | -0.913 / -0.917 | 4.333 / 4.346 / 4.451 |
| mildly_heterogeneous | forward | 20261001 | 3 | 94.0%/6.0% | 86.8%/13.2% | 94.0% / 86.8% | -32.5/16.3/103.5 | -32.5 | -0.864 / -0.861 | 4.339 / 4.344 / 4.460 |
| mildly_heterogeneous | mirrored | 20260929 | 1 | 27.7%/72.3% | 22.1%/77.9% | 72.3% / 77.9% | -32.0/0.5/2.0 | -32.1 | -0.398 / -0.424 | 4.405 / 4.406 / 4.548 |
| mildly_heterogeneous | mirrored | 20260929 | 2 | 27.3%/72.7% | 21.4%/78.6% | 72.7% / 78.6% | -31.8/0.4/30.0 | -31.8 | -0.435 / -0.450 | 4.401 / 4.400 / 4.536 |
| mildly_heterogeneous | mirrored | 20260929 | 3 | 27.0%/73.0% | 20.3%/79.7% | 73.0% / 79.7% | -31.9/0.4/26.5 | -31.9 | -0.402 / -0.434 | 4.399 / 4.398 / 4.533 |
| mildly_heterogeneous | mirrored | 20260930 | 1 | 5.7%/94.3% | 9.5%/90.5% | 94.3% / 90.5% | -32.5/32.3/77.7 | -32.5 | -0.853 / -0.855 | 4.425 / 4.423 / 4.426 |
| mildly_heterogeneous | mirrored | 20260930 | 2 | 5.0%/95.0% | 7.4%/92.6% | 95.0% / 92.6% | -32.6/33.3/82.5 | -32.5 | -0.872 / -0.882 | 4.424 / 4.421 / 4.425 |
| mildly_heterogeneous | mirrored | 20260930 | 3 | 5.3%/94.7% | 7.2%/92.8% | 94.7% / 92.8% | -32.0/57.1/103.0 | -31.9 | -0.860 / -0.864 | 4.414 / 4.415 / 4.416 |
| mildly_heterogeneous | mirrored | 20261001 | 1 | 6.7%/93.3% | 11.9%/88.1% | 93.3% / 88.1% | -32.0/53.4/104.1 | -31.9 | -0.796 / -0.831 | 4.320 / 4.327 / 4.449 |
| mildly_heterogeneous | mirrored | 20261001 | 2 | 6.3%/93.7% | 10.8%/89.2% | 93.7% / 89.2% | -32.3/37.3/114.3 | -32.3 | -0.824 / -0.824 | 4.330 / 4.330 / 4.460 |
| mildly_heterogeneous | mirrored | 20261001 | 3 | 7.0%/93.0% | 12.9%/87.1% | 93.0% / 87.1% | -32.0/50.5/112.2 | -32.0 | -0.653 / -0.684 | 4.333 / 4.334 / 4.449 |

### P99.9 diagnostic

P99.9 is diagnostic only, not a performance conclusion. Across the 162 run summaries, TTFT P99.9 ranged from `543.4` to `990.9 ms`. With 300 requests/run and only three unique traces, this statistic is too imprecise to support a tail claim.

## Intermittent test investigation

Before the pilot, `TestAllSignalsAbsentKeepsDecisionsBitIdentical` (`internal/routing/capability_test.go:1483-1498`) was repeated 100 times. The original raw JSONL records 98 passes and 2 failures (exit=1); failure frames show identical candidate costs but independent schedulers selected different candidates in a valid weighted tie. `NewScheduler` seeds its tie-breaking RNG from `time.Now().UnixNano()` (`internal/routing/scheduler.go:1352`); the test discarded the reservation leases, so the first distinct tie pick changed candidate load state in later iterations. This exposed scheduler tie randomness plus a nondeterministic test fixture; it did not show a telemetry-absent scoring mismatch. The test now sets both fixture RNGs to seed 20260929; the repeated test passed 100/100 (exit=0), and `go test ./internal/registry ./internal/routing ./internal/api ./tools/loadgen -count=1` passed. Production scheduler scoring/tie behavior was not changed. This does not make independently started production schedulers deterministic; production tie-breaking remains intentionally random.

## Interpretation and remaining uncertainty

**Supported in this pilot:** balanced F1/F2 workloads remove tier×round-robin lock; F4 choice follows the faster endpoint after exact A/B mirror in 18/18 matched heterogeneous seed-round pairs; homogeneous F4-vs-F2 TTFT/paired-TPOT differences are near zero; mild/legacy conditions produce different effect sizes and tail behavior. The data support a conditional routing effect under these mock service curves, not a universal project-level percentage.

**Not established:** generalization beyond these three unique workload traces, real inference backends/GPU telemetry, more than one Mock service model per heterogeneity tier, statistical stability of P99.9, or whether the observed effect persists under alternative batching/cache conditions. The three rounds repeat each seed's same trace and are not independent input samples.

**Source provenance limitation:** binaries, configs, traces and schedule have SHA-256 values in the frozen plan and were rechecked after execution. The plan records Git HEAD `33759ea95107280f7af56107a772db1221a22a48`, but the repository working tree was dirty. `pilot/source-state-audit/` captures the post-run dirty diff/status and hashes for 152 Go files; it improves auditability but is not a pre-build source snapshot. Treat binary hashes as the strongest identity of the measured executables; exact source-to-binary reconstruction remains limited.

## Artifact index

- Raw per-request CSVs, server/loadgen logs, telemetry/provenance JSON, manifests and run results: `<project-root>\routing-confirmatory-pilot-20260929\pilot\runs\` (162 face directories).
- Frozen design, schedule and hashes: `pilot/frozen-plan.json`, `pilot/schedule.json`.
- Strict independent validity audit: `pilot/independent-audit.json`, `pilot/run-gate-index.csv`.
- Every seed×round paired comparison and aggregate: `pilot/block-results.json`, `pilot/aggregate-results.json`, `pilot/mirror-following.json`, `pilot/paired-tpot/`.
- Every face's absolute run metrics, backend request/token shares and source CSV path: `pilot/pilot-run-summary.csv`.
- Nondeterminism raw evidence: `preflight/fingerprint-repeat-100.jsonl`, `preflight/fingerprint-repeat-100-fixed.jsonl`, with `.exit` files; package verification output and exit are `preflight/package-tests.log` and `preflight/package-tests.exit`.
- Source state snapshot: `pilot/source-state-audit/`.

No router/cache tuning was performed after seeing smoke or pilot numbers. No legacy F1–F6 data was modified. **The full matrix remains unrun; this report is ready for review.**
