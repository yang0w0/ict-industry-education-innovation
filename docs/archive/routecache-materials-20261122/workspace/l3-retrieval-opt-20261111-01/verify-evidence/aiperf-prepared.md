# Prepared comparison runner

`aiperf_compare.py` is prepared and offline-validated. It has not started a service, queried HTTP, read the 10k heldout query file, or run AIPerf during preparation.

Selection JSON shape (values must come from the root's frozen selection):

```json
{
  "collection": "opt_YOUR_FROZEN_COLLECTION",
  "candidate_binary_sha256": "SHA256_OF_FINAL_CANDIDATE_BINARY",
  "options": {
    "score.threshold": 0.86,
    "score.margin": 0.08,
    "max_concurrent_queries": 16,
    "acquire_timeout_ms": 50,
    "rerank_candidates": 2,
    "vector_store.hnsw_ef": 64
  }
}
```

The numeric values above demonstrate the schema only. They are not an approved or measured selection. Optional candidate SHA must match when supplied. The default candidate is `bin/candidate-gateway.exe`; Mock is the audit build, and AIPerf is the previously validated 0.13.0 venv.

From the experiment output directory, after binary/settings/query freeze and after the root confirms the dependency services are idle:

```powershell
python aiperf_compare.py --selection selected.json --collection opt_YOUR_FROZEN_COLLECTION --positive-queries final-positive-queries.jsonl --output aiperf-final-01
```

This default prepares the manifest, both configurations and 65,536 input/label rows only. It sends no HTTP. Positive JSONL rows must retain the corpus fields `expected_l3_hit: true`, `kind`, `tenant_id`, `record_id`, `intent_id`, `family`, `prompt`, `expected_answer` and complete OpenAI `request`. Use a sufficiently large distinct positive pool to avoid simultaneous identical requests becoming local singleflight traffic.

Only this explicit form executes the two sequential arms:

```powershell
python aiperf_compare.py --selection selected.json --collection opt_YOUR_FROZEN_COLLECTION --positive-queries final-positive-queries.jsonl --output aiperf-final-01 --run
```

The same output path may advance from prepared files to execution if all input/binary/selection hashes are unchanged and no arm folder exists. A failed or finished arm requires a fresh output path; old evidence is retained. Root-owned Qdrant/embedding/reranker dependency processes are neither started nor stopped.

Each arm starts its own four Mock processes at 29111–29114 with a fresh state; baseline uses the same candidate gateway binary with all cache disabled and `-routing=round_robin`; gateway uses the selected profile and read-only bank at 28090. Both use C64, 60s dispatch, 120s grace, sequential 50/50 input, raw exports and HTTP traces, no server metrics and no GPU telemetry. Positive queries rotate by family to balance different-length prefixes. NEW arithmetic values and questions are unique per sequence and are reused identically across arms.

Evidence includes per-arm commands/PIDs/SHAs/close receipts, real Mock parameter snapshots, telemetry, raw SSE answer audit, strictly mapped dispatched cohort denominators, actual HTTP trace peak concurrency, TTFT/E2E and positive/correct-hit L3 times, cache statistics, native AIPerf metrics and a closed summary. Wrong positive HIT, any NEW reuse, L1/L2 reuse, incomplete responses, missing trace/raw joins or mismatched completed origin counts invalidate the summary. In an odd-length dispatched prefix, the two cohorts can differ by exactly one; the actual counts remain explicit.

All origin content is synthetic Mock output and is never marked correct LLM output. TPOT is derived and reported only for origin rows, in Mock output work units. Cached gold seed usage and origin usage differ, so mixed token throughput and cached replay timing cannot establish real GPU generation performance. This comparison measures combined routing/cache effects; retrieval parameter gains require the separate frozen-bank matrix.

Offline checks: `python -m py_compile aiperf_compare.py`; `python verify-evidence/aiperf_selftest.py`. The latter uses local counterfeit exports and confirms valid baseline/gateway acceptance plus rejection of wrong cached answers, NEW reuse and L1 masquerading as L3. It sends no HTTP and starts no process.
