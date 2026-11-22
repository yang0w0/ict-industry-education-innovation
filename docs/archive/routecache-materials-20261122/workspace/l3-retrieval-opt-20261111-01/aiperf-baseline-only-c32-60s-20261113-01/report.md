# C32 baseline-only, 60-second dispatch

Checks PASS.

Identical baseline configuration and binaries to aiperf-full-c32-2round-20261113-02/r1/baseline.
Same proxy entry with all cache/L3/prefix and routing optimizations disabled, effective round_robin.
Concurrency 32; dispatch 60s; grace up to 120s; fresh four-node Mock cluster; original 50/50 workload.

| Metric | Measured |
|---|---:|
| TTFT AVG (ms) | 305.679 |
| TTFT P50 (ms) | 217.040 |
| TTFT P95 (ms) | 428.355 |
| TTFT P99 (ms) | 430.751 |
| Mean TPOT/ITL, AIPerf (ms) | 13.457 |
| RPS (requests/s) | 15.579 |
| Requests | 969 |
| HTTP/SSE errors | 0 |

All latency percentiles and RPS above use the native AIPerf export.
The measurement covers a local Mock service. Results and original raw records are preserved.

Validation corrected the routing log field from absent route_strategy to startup strategy and per-request route_reason. Original checks are preserved in before-validation-correction. No requests were repeated and raw measurements are unchanged.
