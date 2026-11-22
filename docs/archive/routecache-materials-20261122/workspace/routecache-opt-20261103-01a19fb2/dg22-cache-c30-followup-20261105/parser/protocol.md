# C30 parser functional validation

This is a separate, C1 functional experiment after the original-parser eight-arm experiment. It is not a performance result and cannot establish that all historical opportunities become real closed-loop HITs.

The original source checkout and binaries are untouched. `overlay-original.json` maps only the original copies of two M8 files and the new test fixture. `overlay-patched.json` maps the minimal parser copies and the same test fixture. `source-binding.json` records the M8 source identities. No label, input ID, or stem allowlist participates in a parser or cache lookup.

The patch changes `semantic_question_fact.go` to recognize explicit lifetime/entry-capacity/vector-dimension relations and per-call reranker candidate bounds. Output/selected candidates remain unsupported. `semantic_embedding_question.go` admits the generic relation/adverb words `有效` and `具体` in its existing closed vocabulary. It also recognizes an explicit subject-prefixed default-state condition ending in `在默认`; the existing complete vocabulary and typed-value checks still run afterward. The original `semantic_quantifier_context.go` remains unchanged: once the existing task parser completely covers the question, its existing closing-only clause logic no longer mistakes “我只需要了解这一配置” for a task condition. True `once`, entity/value/unit/version/condition and range restrictions remain intact. Actual normalized embedding inputs and resulting dense/rerank scores can change; the score threshold, margin, candidates, timeouts and seven fences do not change.

The requested functional allocation is 1500 seconds including failures, independent of protected/C64 reservations. Each original/patched variant has a 600-second wall limit. Forecast: one real dependency stack 450 MiB plus 64 MiB of new encoded output, for 514 MiB total. Go owns 24 MiB per variant (48 MiB combined); infrastructure/resource/history/metadata and independent analysis share the remaining 16 MiB. Compiled executables and retained prior builds are already counted in fresh inventory. Infrastructure ownership, all resource gates, accounting, process startup and cleanup belong to the root/runner controller. This document does not admit a run.

Each Go record is first marshaled under a 2 MiB JSON limit, then encoded as a complete independent gzip member including its footer. The shared per-variant budget checks its actual encoded size before appending; no compression ratio is assumed. Normal output leaves 128 KiB for failure/summary/budget controls. Dependency request/response bodies are limited to 256 KiB, Mock SSE to 64 KiB, all HTTP attempts to 9216, Mock Do attempts to 569, and visibility polls to 256. Exceeding any bound cancels the whole fixture and preserves only complete committed records; it never truncates and continues as if 544 were complete. Full Mock SSE is stored once, with per-request index/SHA references. Independent analysis reconstructs actual source/value/scopes/SSE and shares the infrastructure four-MiB metadata quota.

The runner creates fresh owned loopback llama embedding/reranker, Qdrant and one fast Mock. Each variant receives a separate empty collection named `test_*`, 512-dimensional cosine vectors. No shared collection is cleared. Models and binaries are the existing sealed ones; generated endpoint ports and collection names are the only runtime substitutions.

`TestC30FunctionLookup` uses public `NormalizeMessages` and `ExtractParams` on the original single-user, temperature=0, max_tokens=512, stream=true payload. Client model `DeepSeek33BV3`, model revision `test-model-a-r1`, knowledge revision `l3-eval-20261030-v1`, and `Extra={max_ctx:32768}` are retained under an isolated test tenant. It explicitly attaches an M8 `SemanticTrace` receiver without changing any M11 public diagnostics gate.

Four standard source questions run through actual `Lookup` and `LookupSemantic`, actual Mock HTTP Do and complete SSE consumption, then actual `Store` and asynchronous `StoreSemantic`/`RunSemantic`. Full Qdrant payload reads establish exact persisted source IDs, values, seven scopes and visibility before the first opportunity. Original/patched source message content hashes must match; completion IDs/timestamps can differ and are reported.

All 544 audited occurrences (297 distinct inputs) then run serially through `Lookup` → `LookupSemantic`. A MISS makes an actual Mock HTTP Do and consumes its full response; no opportunity answer is stored. A HIT must select one of the four previously visible actual source IDs, replay its exact stored value, match the independently reviewed question, remain unexpired and retain the same seven scopes. Missing source proof is UNKNOWN and fails acceptance. HIT Do must be zero. Twenty-one independent entity/property/numeric/unit/condition/range and isolation mutations must MISS; any HIT fails correctness.

The raw logs preserve dependency HTTP request/response bodies (real model inputs, vectors and scores), candidate IDs, every trace gate, selected source/value hashes, and actual Mock request/SSE evidence. A passive transport wrapper observes identical bytes and does not invent scores or candidates. Mock metrics/stage logs must independently agree with the fixture's Do count. The maximum is 569 actual Mock Do calls per variant: four primes, 544 opportunities, 21 negatives.

Recovery is counted only as patched correct HIT with paired original MISS. Original already-HIT, both-MISS, regressions, UNKNOWN and negative failures are separate. Per-arm denominators remain 282 and 262; a separate fixed-input-ID view deduplicates to 297. The controlled four-prime candidate set excludes the historical late candidate competition and cache evolution, so this result cannot be described as an exact historical replay or as TTFT/TPOT improvement.

Runtime JSON fields:

```json
{"embedding_endpoint":"http://127.0.0.1:PORT/v1/embeddings","reranker_endpoint":"http://127.0.0.1:PORT/rerank","qdrant_address":"http://127.0.0.1:PORT","qdrant_collection":"test_c30_parser_VARIANT_NONCE","mock_endpoint":"http://127.0.0.1:PORT","output_bounds":{"variant_encoded_bytes":25165824,"control_reserve_bytes":131072,"max_record_json_bytes":2097152,"max_dependency_body_bytes":262144,"max_mock_sse_bytes":65536,"max_http_attempts":9216,"max_mock_Do":569,"max_visibility_polls":256}}
```

After independent review and root admission, the runner sets `C30_FUNCTION_PROTOCOL`, `C30_FUNCTION_RUNTIME`, `C30_FUNCTION_OUTPUT` and `C30_FUNCTION_VARIANT` and runs:

```text
cache-VARIANT.test.exe -test.run=^TestC30FunctionLookup$ -test.count=1 -test.timeout=650s
```

The root separately permits no-service parser checks (`TestC30ParserInventory`, `TestC30ParserHardNegatives` and explicitly selected pure pre-existing tests). All Go compilation/tests pause during the main eight-arm load.
