# M8 v7 handoff

Frozen candidate source is HEAD 2c4bdebb1a6efdbe46070e05ae35f86b4d6475ac plus Round001 v4 patch plus Round002 v7 patch. v7 is incremental against v4, not v6. Nine owned dirty files are retained; all nine current SHA-256 values match candidate-v7.json and are recorded in m8-change-v7.json, with the six Round002 source/document hashes separately retained there.

- Parent v4 patch: 949a651e9b8e3059be96ae2884675163f6c14c2e26665a523cbaa6568c2be09d.
- Incremental v7 patch: e3f267019266c3f40576341a530696b0f6fd76782e49273ad3cb42fe33c961f7.
- New helper: 46b26a051c62ecdc449fed7f6dcb7465243962e1ffd939d3ad94cd4646b83ae8.
- Helper regression tests: 669bf1dd8d6b449697c864e3ccbe32de763a797e396e23fa5ad44ded3a247525.
- M8 contract: 9b7a6eda41a8264f2c1a31b4a612b21538a501821be91354a7af453ca708fa3f.
- Root-built gateway-cgo0-v7.exe: ea4613b15ab78ad2b17c698e49b56989648c35eae6eae8352d6d4211bc3ce6a6, 31524864 bytes, CGO_ENABLED=0 / GOMAXPROCS=4.
- candidate-v7.json: 0aa5afac576c10827003f0a5365530e21b6066a94f63fe2a9fb6c214036ec46b.

Dedicated semanticEmbeddingModelQuestion affects only actual embedding inputs and their computation memo. Existing semanticModelQuestion, record IDs, stored raw Question/Evidence/Value, raw rerank query/documents, real per-request Qdrant retrieval and independent decision gates retain their paths. Actual embedding vectors and derived dense scores can change; unchanged thresholds and margin do not establish unchanged results. Foreground and profile memo share the same endpoint/model/credential plus seven fences and Evidence/History identity. Reset/rebuild candidate vectors and caches before measurement.

v7 conservatively restricts qualifiers by subject. Non-cache deployment scope, cache/collection per-batch/per-call/per-record limits, and unsupported vector/rerank units retain raw input. Unknown residual semantics and unsupported positive syntax may fall back. Configuration versus observation, current versus default, ordinary lifetime/dimension versus maximum, conditions, identifiers, values, units, versions, polarity, output requirements and History/Evidence remain conservative. No alias expansion, threshold/capacity/Mock/workload/writeback change is bundled.

m8-validation-v7.log retains the initial failing deployment/per-unit fixture, followed by targeted pass (2.991s), module pass (34.823s) and structure pass. Metadata handoff ran only git diff --check and small-file hash/JSON checks; it did not rerun tests. independent-review-v7.json now accepts offline source correctness screening: 47/47 independent cases pass, five actual HTTP/memo/profile/raw lookup/rerank tests and 12-category isolation pass; new binary/receipt and parent-v4+patch7 binding pass. An initial positive expectation was corrected to permit unchanged raw fallback for unrecognized syntax, without production edits; the initial failed reviewer result remains in the review.

Original v5 and v6 patch/change/log/review evidence, aliases m8-patch.diff / m8-change.json / m8-validation.log, and retained initial failures must remain byte-identical. v5 had 8/25 failed cases; v6 had 5/39 failed cases. Their rejection is not overwritten by v7.

Round001 remains failed evidence: 65536 requests per arm, zero errors; TTFT P99 1199.20115 to 1716.29043ms; all-request TPOT arithmetic mean 26.9427 to 26.3014ms (2.38%); NEW-window P99 improvement 0.0532%. All 1522 HITs trace to same-intent records (491 prime, 1031 prior MISS). Collection growth 4 to 1266 and different-value competitors remain an unresolved low-margin risk.

No completed Round002 real-load or real-model performance result is established by this snapshot. Root owns probe, native controlled screen, receipts, resource/admission checks, paired reports and all AIPerf work. User goals remain TTFT P99 >=50%, all-request TPOT arithmetic mean >=20%, and preserved NEW(first-to-last)/(Mock units-1) P99 >=30%, requiring at least three independent formal pairs with each arm >=600s. Keep the maximum three complete formal acceptance reservation under candidate-budget-interpretation-v2.json. At takeover the charged load ledger was 24472s before root's new screen; consult the current ledger for later charges. Deadline is 2026-11-11 09:59:26+08:00.

Continue only after root closes the fresh paired evidence. Preserve source freeze, do not launch services/load/tests, do not touch the separate dirty primary repository, and make any later correction solely within M8 plus its interface contract after root's bounded handoff. Offline acceptance does not establish actual BGE semantic quality, response-intent correctness under load, admission or performance success.
