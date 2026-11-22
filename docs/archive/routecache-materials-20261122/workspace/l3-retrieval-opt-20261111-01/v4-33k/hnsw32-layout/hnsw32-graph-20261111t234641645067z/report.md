# hnsw32_graph

Independent amended owned clone; original bank and failed AUTO/EF evidence preserved. No fresh-v4 query/answer or heldout inspection.

| Mode | Recall@20 mean | Worst | Gold intents | Gate>=0.99 |
|---|---:|---:|---:|:---|
| exact | None | None | 60/64 | True |
| auto | 0.9984375 | 0.95 | 60/64 | True |
| ef64 | 0.99453125 | 0.95 | 58/64 | True |
| ef128 | 0.99765625 | 0.95 | 59/64 | True |
| ef256 | 0.9984375 | 0.95 | 60/64 | True |

Per-phase metadata records points/indexed/segments/optimizer/config before and after. Every search phase has64 requests; exact C1 and candidates C64. Raw IDs, scores, scopes, gold and RPC timings remain in each phase directory.

Full-scan fallback, if selected, is exact scanning by a larger planner threshold; it is not improved HNSW recall. This check does not measure stable throughput or final pipeline semantic replay quality.
