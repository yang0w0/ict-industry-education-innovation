# V4 33k bounded EF follow-up

Original AUTO failure is preserved. Same frozen 64 old calibration vectors; no fresh-v4/answers/heldout reads, embeddings, collection writes, or AUTO rerun.

| EF | Mean Recall@20 | Worst | Gold intents | Extra ANN gold loss | >=0.99 gate |
|---:|---:|---:|---:|---:|:---|
| 128 | 0.94765625 | 0.00000000 | 57/64 | 3 | FAIL |
| 256 | 0.97968750 | 0.00000000 | 59/64 | 1 | FAIL |
| 512 | 0.97968750 | 0.00000000 | 59/64 | 1 | FAIL |

Exact covers 60/64 old gold intents; misses in exact are bank competition separately from ANN loss. Layout signatures and before/after status are recorded per phase. Oracle recomputed for changed/building layout: False.

These are narrow correctness checks; recorded RPC timings do not establish stable latency, throughput, or final L3 replay quality.
