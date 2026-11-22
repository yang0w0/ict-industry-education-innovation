# L3 source corroboration

Set `cache.l3.source_corroboration: true` to require two independent completed origins before L3 serves an answer. The measured C32 parent served 1,149 semantic hits out of 2,635 successful requests. Twenty wrong hits shared an answer, and only one prior completed origin for that target had produced those bytes. The historical run recorded 64/64 correct seeds and zero NEW reuse. These are parent observations. The candidate uses only gateway and cache evidence, with no evaluator inputs. Historical source audit（原始记录路径 `../../analysis/joint-mtp2-kv41-ka-first-reuse-source.json`）

## Admission and storage

The existing L3 retrieval, target, score, rerank, margin and answer gates still choose the winner. A second candidate in the same reranked set must meet the same absolute score, target and answer gates. Both records must have the same tenant, model, revision, knowledge, generation, extra, prompt and normalized dialogue-context fences. Their point IDs, exact cache keys, final user prompt digests and upstream completion IDs must differ. Both completed response bodies must identify the same upstream model and yield byte-identical decoded plain assistant text. The winner's original replay body and provenance are retained.

The real upstream writeback path attests successful JSON completions and SSE with an explicit successful stop and terminal event. The profile worker writes the proof into the ordinary store and keys each proved profile by exact input, so a second paraphrase can survive the parent profile's canonical question deduplication. A repeated exact input still updates its own entry. Legacy and synthetic seed rows carry no proof. They stay readable and can still affect the normal candidate ranking and margin under their original tenant fence. An unproved winner goes to origin. Exact reads, singleflight delivery and default-off behavior use the parent paths.

The final check reads the two point IDs again through the real store, bypassing shared searches and query-result memoization. It checks that both proofs, bodies, scopes and expiry still match and that the request's version fence is current. Local publication and reset are excluded during confirmation, using the existing lifecycle read gate when active. The opt-in path does not use the alternate reviewed-reuse enforcement path, which would otherwise bypass the normal candidate set. Query-result memoization is skipped while opted in. Diagnostics expose `source_singleton` for one qualifying source, `source_uncorroborated` for an unproved winner and `source_evidence_changed` when final confirmation fails. These appear in `semantic_reason` and the L3 rejection counters. The opt-in trace includes the eligible source count.

## Verification and limits

The [receipt](receipt.json) binds the Linux amd64 binary, the matching reconstructed parent, source, configuration and validation logs. The tests drive the gateway handler and real cache profile, search and rerank code against fixtures. They cover nonstream and SSE, an exact hit and merged waiter, a same-text paraphrase, a different-slot request, an SSE without an explicit stop, duplicate point and completion IDs, conflict margin, tenant/model/context fences, cancellation, pending publication, unproved legacy data, expiry, retirement and concurrent overwrite. The parent exact/fence, vector refresh and prefill cohort regressions run with the same test command. The race detector runs three times.

Two independent completions can repeat the same model error. The rule establishes provenance and agreement, and can withhold otherwise correct hits. It requires a supported plain-text completion envelope, a nonempty completion ID and model name, and two qualified candidates in the configured shortlist. It performs an additional bounded Qdrant search for prospective hits. The final check establishes the store view at decision time and relies on the configured store's read visibility and trusted writers. No D52, real engines, live gateway or real Qdrant cluster was run. Candidate hit rate, NEW reuse, seed correctness and latency on the measured workload remain unmeasured.

## Rebuild and handoff

From the workspace root, use Go 1.27.4 and the cached modules named by `candidate/steady-pack/src/go.sum`. On Linux, set `RC_GO` if the pinned Go executable is outside `PATH`. On the original Windows host, the script uses the pinned Windows Go and MinGW installations. It verifies the parent binary, the base tree and every inherited overlay file before linking the Linux candidate. Use `--build-only` for just the ancestry and binary check.

```bash
python3 -B candidate/l3-corroboration/build.py
sha256sum candidate/l3-corroboration/gateway-l3-corroboration
```

For a future root-managed run, verify the candidate hash against the receipt. Start from the same resolved joint gateway configuration and root-owned .41 engine profile used for the parent. Deep-merge only [config-overlay.json](config-overlay.json) into a separate gateway config, preserving the joint routing overlay, engine settings, cache policy, and score and margin thresholds. Use the resolved config for the candidate. The commands below separate config validation from a future authorized launch.

```bash
chmod +x ./gateway-l3-corroboration
./gateway-l3-corroboration -config "$RESOLVED_CANDIDATE_CONFIG" -check-config
./gateway-l3-corroboration -config "$RESOLVED_CANDIDATE_CONFIG"
```

The first command only marks the downloaded binary executable. [config-check.json](config-check.json) is a local validation fixture. To roll back the experiment, restore the root's original binary and resolved configuration. Use the root's isolated comparison collections to keep candidate-written profiles out of the control.
