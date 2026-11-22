# C256 queue publication shadow

**Offline PASS. C256 evidence and verified re-hits remain unknown.** The ordinary gateway can observe a narrow set of local L3 publication windows without issuing a cache lookup or making a serving decision.

## Measurement

- The denominator is every terminal `MISS` access row actually admitted to the gateway redispatch queue. This includes admitted requests that time out, cancel or fail. Queue-full attempts, bypasses, and requests ultimately served by cache or singleflight are excluded. At enqueue the gateway has only a provisional miss. The existing final cache outcome determines inclusion.
- Set `ROUTECACHE_QUEUE_SHADOW=1` at process start. SHA-256 of the gateway-generated request ID selects a deterministic 1/8 for detailed observation. The queue stamps actual admission under its existing lock, then records the start of the successful redispatch Pick as a conservative end. Failed Picks retain the original queue residency and order. Sampled requests without a grant have unknown windows.
- The original L3 call must be in enforce mode, reach the production query construction and report a completed miss. The cache must use the existing immediate-refresh Qdrant path. A publication is eligible only after the existing completed wait=true acknowledgement and Stage 1 insertion proof, index/vector refresh and repeat-miss clearing. The proof covers new indexed IDs in a ready index and its existing lifecycle gates. Old, updating, unacknowledged, external and other unsupported publications are outside this measurement.
- A fixed 128-record ring per semantic cache holds scalar digests, generation and local timestamps. The scan runs once after queue return in the request goroutine. It accepts strictly interior publication times whose stored expiry exceeds the cutoff. The production seven-field semantic fence, the active model version and the original semantic generation must agree. `same_source_publication` additionally matches the production index source digest, including question, evidence, session and slots, and applies the production slot gate. `fence_only_publication` records isolation-scope overlap alone, including a source that fails that additional gate. The caller's context governs cancellation. Contention and overwritten history produce unknowns.
- The single new access-log field, `queue_shadow_v1`, contains an enumerated state and optional durations. The gateway emits no new request identifiers, text, headers, keys, hashes, scores or hints. Export only the aggregate from `summarize.py`. The ordinary access log remains subject to its existing handling restrictions.

There are no diagnostic cache reads, writes, promotions, dependency calls, extra fetches or goroutines. The existing producer writes its original payload and the scheduler calls the original Pick with its original input and context. The dispatcher adds only the sampled clock reads and timestamp bookkeeping. The inline scan after return is bounded and uses try-lock. `scan_ns` measures the request-side classification. Sampling, digest preparation inside the original lookup, and publication bookkeeping are additional overhead. Their effect on latency and budget-boundary outcomes remains unmeasured.

### Interpretation

Report `same_source_publication` and `fence_only_publication` separately over all admitted actual misses and over sampled misses. Include unsampled and each unknown state, plus scan count and P99. The `no_scoped_publication` state means no qualifying ring record was observed in that window. It leaves L1/L2, other L3 paths, uncertain visibility and records outside the captured window unknown. Expiry at cutoff does not establish residency through cutoff. ANN visibility, current entry version or eviction at a hypothetical lookup, complete candidate set, ranking, margin, answer/provenance guards, timely delivery and oracle correctness remain unknown. A matching source digest is evidence of an opportunity to evaluate, and the re-hit count remains `null`.

## Frozen control and reproducible artifact

| Artifact | SHA-256 |
|---|---|
| Original `../cohort-vector-joint/gateway-cohort-vector-joint` and independent source rebuild | `37903c395f152c423d6cb34dcbd9af2ab8129849620b60fbcc9915563a925ed9` |
| Original joint config overlay `../cohort-vector-joint/config-overlay.json` | `25e42eea440703828902c9318f61f9390de210f981c7f5a9f68a8a6dbef3c817` |
| Shadow ELF, Linux amd64, Go 1.27.4 | `7f04c7c47745a5e1d133235211836a9c95a79216d6ca8f6e958748dbadfce2e4` |

Run `python -B candidate/queue-shadow/verify.py` from the workspace. The verifier pins the original receipt, tool binaries, base tree, overlay files, config overlay and archived ELF. It rebuilds the control from the frozen tree plus joint sources, runs `go test -race -run '^TestQueueShadow' -count=3` on API, cache and routing with no endpoints, then cross-builds the shadow twice with separate source overlay paths. Each invocation makes a new private verification directory. The exact flags and hashes are in the [receipt](verify-616f4820707e/receipt.json). The Linux binary（原始记录路径 `verify-616f4820707e/gateway-queue-shadow`） and race output（原始记录路径 `verify-616f4820707e/race.log`） are beside it. `stage_source.py` records the exact edits applied to the three ancestor files during initial staging.

## Paired D52 measurement

The job-specific build activates observation inside the selected gateway process. The measured parent was the joint gateway on the same MTP2, 0.41 and 120-second engine profile. The paired launcher binds the new binary and frozen native inputs for both arms.

```powershell
python -B runner/pair.py start --execute --id queue-shadow-joint-20261118-a --levels 256 --candidate candidate/queue-shadow/verify-13163209e4cb/gateway-queue-shadow --overlay candidate/cohort-vector-joint/config-overlay.json --engine-profile-from mtp2-kv41-keepalive-20261118-a
```

The numeric reducer joins measured native request IDs before counting queue publications. The candidate was rebuilt twice and passed the focused race tests. [Job-bound binary receipt](verify-13163209e4cb/receipt.json)

## Native runner details

Use a dedicated approved environment. This recipe was not executed. Use the ordinary gateway entry and the same complete resolved joint C256 config for both arms. Check its SHA in each run manifest and verify that the existing L3 immediate-refresh path is active. Freeze replica settings, slot limits, cache state and seed protocol, keep production observability and fetch limits fixed, and start each arm from the same pre-seed cache snapshot.

On the approved Linux host, set `JOINT`, `SHADOW`, `CONFIG`, and `LISTEN` to the verified artifact/config paths and the assigned bind address. Run these as separate arms, letting the existing harness own startup, seeding and shutdown. Capture info-level gateway JSONL for each arm.

```sh
sha256sum "$JOINT" "$SHADOW" "$CONFIG"
env -u ROUTECACHE_QUEUE_SHADOW "$JOINT" -config "$CONFIG" -listen "$LISTEN" -routing dynamic
env ROUTECACHE_QUEUE_SHADOW=1 "$SHADOW" -config "$CONFIG" -listen "$LISTEN" -routing dynamic
```

Use the same native streaming workload and issued concurrency 256 for both arms. The frozen `main.jsonl` SHA-256 is `991f2c4dc5905900577ef7e7e4ef491a3923e4f8c97f16b6b711650a464229f9`. Use the existing historical seed protocol and native oracle path. After seed completion, start the following client command with the same pinned AIPerf runtime as the original workload. Use the assigned gateway URL and a fresh output directory for each arm.

```sh
sha256sum "$MAIN"
python -m aiperf profile --model Qwen3.6-27B-INT4 --url "$GATEWAY_URL" \
  --endpoint-type chat --streaming --input-file "$MAIN" \
  --custom-dataset-type raw_payload --dataset-sampling-strategy sequential \
  --concurrency 256 --request-count 20000 --benchmark-duration 60 \
  --benchmark-grace-period 240 --request-timeout-seconds 240 \
  --wait-for-model-timeout 0 --tokenizer builtin --use-server-token-count \
  --random-seed 20261116 --workers-max 4 --record-processors 2 \
  --url-strategy round_robin --export-level raw --export-http-trace \
  --no-gpu-telemetry --no-server-metrics --ui none --log-level WARNING \
  --artifact-dir "$ARM_ARTIFACTS"
```

Slice gateway JSONL from after seed and readiness traffic through the last terminal response in the measured drain. Check that client and gateway ledgers cover all issued requests. Reconcile `queued_actual_misses` with admitted terminal MISS rows, including admitted failures, and record unmatched rows as unknown. Run the following where the logs are held.

```sh
python -B summarize.py < shadow-measurement.jsonl > queue-shadow-summary.json
```

Keep native origin provenance, output and usage, oracle outcomes, TTFT, origin TPOT, and drain-inclusive RPS in the original reports. Compare those reports between arms to check diagnostic perturbation.
