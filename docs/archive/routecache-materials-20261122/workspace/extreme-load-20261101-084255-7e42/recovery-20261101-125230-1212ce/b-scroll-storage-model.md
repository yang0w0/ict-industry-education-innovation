# Target scroll and storage evidence

Target O is 24 RPS for 60 s, with 4 source, 64 warmup and 1,440 formal NEW requests (1,508 total). Its actual plan/configuration and collection growth are not yet observed. `b-scroll-storage-model.json` records source hashes, measured values and limitations.

The 24 RPS mixed O comparison observed 100 scroll responses totaling 6,833,861 wire bytes, 27,975,784 canonical capture bytes, and 13,946,635 compressed capture bytes. Final Qdrant allocated size was 88,451,968 bytes versus 42,006,352 at empty collection. The gateway business log occupied 10,805,248 allocated bytes during raw/gzip overlap, then 659,456 as gzip. The final source ledger occupied 4,857,856 allocated bytes; source audit consumed 46,689,565 uncompressed bytes, a separate measure.

The 600 s, 1.6 RPS mixed O comparison had 818 scroll responses totaling 335,438,600 wire bytes and a 473,912,447-byte canonical capture compressed to 355,378,470 bytes. The Qdrant snapshot allocation grew from 42,018,640 to 89,770,392 bytes. This shows response and compression growth may dominate with duration and collection growth; neither comparison bounds the target all-MISS window.

The per-request wire bytes are represented as base64 inside the canonical stream, which is compressed into the captured gzip file. These three byte counts are not separate disk artifacts. The gzip allocation, Qdrant allocation, raw/gzip log overlap, source-ledger allocation, other files, and audit/finish reserves must be evaluated at their actual coexisting stages. Snapshots are non-atomic, several monitor allocations are unavailable, and neither observed ratio nor inventory establishes a maximum.

Current source loads metadata and, conditionally, vectors in separate scrolls during index refresh, but aggregate capture data do not prove each scroll's body type. The paired cadence is consistent with the frozen 3-second freshness configuration and half-period refresh; other worker timing applies. Prior aggregate summaries do not bind analysis script/stage-log hashes and assume same-host cross-process monotonic clock comparability. The separately reviewed target preview must confirm effective configuration before any estimate or admission.

The root-owned non-executable preview now records `index_refresh_ms=3000`, Qdrant vector dimension 512, WAL 1 MiB, observer cap 20,971,520 B, capture raw limit 536,870,912 B, single-body limit 8,388,608 B and decoded source limit 805,306,368 B. The merged config hash is recorded in the JSON; it is not a runtime config or admission. Asset contents were not rehashed in that preview.

A reports the target trace contract is a single user message with no tool/function evidence; under the cited current source this yields one entry per profile, not a proof of one enqueue per request, unique points or completed writes.

## Conditional target model

For snapshot j, let N_j be the actual eligible points, and let the metadata and vector responses be their own JSON entity bytes. Formal scroll wire is `sum_j(M_j + V_j)`, with per-point metadata/slot JSON, IDs and framing plus 512 JSON float spellings per vector response. The capture base64 contribution for a body of b bytes is exactly `4*ceil(b/3)` before envelope bytes; wire, encoded JSONL and the gzip artifact must not be added as separate disk copies.

Under the independently stated A assumptions, formal starts with at most 68 points and ends with at most 1,508. An explicitly hypothetical immediate, unique write for every offered request and 40 snapshots at 0, 1.5, ..., 58.5 seconds give `sum(N_j)=30,840`, computed from the actual planned at_ms values. Adding an assumed 60-second boundary snapshot gives 32,348. Async profile queues, dispatch, overwritten points, variable refresh scheduling, concurrent partial snapshots and failed operations are not predicted by this scenario.

For sensitivity only, dividing formal scroll wire by `refresh count * total PUT / 2` gives 3,447.10 B per assumed point-round for the 24 RPS mixed window and 3,205.16 for the 600 s mixed window. Their 94 and 523 PUTs are all-phase counts, not observed unique points or actual sum(N_j), so these are proxies derived using unverified linear-growth assumptions, not measured point sizes. Multiplying the 40-snapshot hypothetical exposure gives about 106.3 MB and 98.8 MB response wire respectively; a 41st assumed boundary gives about 111.5 MB and 103.7 MB. They are sensitivity examples, not forecasts with demonstrated conservative coverage or limits. Other operations, response overhead, background work, compression and concurrent disk files need their own estimates.

Target prompt UTF-8 totals are 270 bytes source, 6,940 warmup and 97,117 formal; these are input text only, excluding JSON escaping, metadata, slots, vectors and generated responses. Source identity matches historical manifest for the named source files, but binary-source correspondence is not established.
