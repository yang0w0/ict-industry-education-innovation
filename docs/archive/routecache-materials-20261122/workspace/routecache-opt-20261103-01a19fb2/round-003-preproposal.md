# M8 Round003 preproposal (read-only source review)

Owner: m8_next owns only this new evidence file. Production v7 source remains frozen and unchanged. This is a proposal, not a sealed candidate, admission or execution receipt. No tests, load, new diagnostics or full raw re-scan were run.

## Existing evidence cannot estimate exact-batch rerank reuse

Checked the first record only of R2 screen/c1024-l3 `artifacts/profile_export.jsonl.gz` and `profile_export_raw.jsonl.gz`, plus the classified CSV header. Processed metrics contain client HTTP waiting/connecting/receiving, connection reuse, TTFT and delivery metrics. Trace response headers contain cache status/layer/outcome and aggregate `X-Semantic-Query-Ms`. Raw payload contains the original gateway request model/messages, not downstream reranker requests. No actual reranker query digest, ordered document-batch digest, candidate IDs, memo-hit or model-call source is present in these inspected fields.

The existing `round-002/cause-update.json:candidate_metadata_visibility` independently records 65536 joined access records and explicitly lists candidate IDs/questions, profile identity, embedding input/memo-hit and per-dependency times as unrecorded. Consequently rerank exact-batch duplicate rate, potential QUERY-only memo gain, actual model-call count and speculative wasted CPU are **unmeasured**, not zero. Repeated gateway prompts or HTTP connection reuse cannot establish repeated reranker batches. No large raw file was scanned to manufacture a proxy.

Evidence root for the bounded schema inspection: `round-002/screen/batches/c1024-l3/`; files `artifacts/profile_export.jsonl.gz`, `artifacts/profile_export_raw.jsonl.gz`, `classified-requests.csv`. Existing joined audit: `round-002/cause-update.json`.

## Source findings

Source paths below are relative to `../routecache-main-integration-20261102-5c07abf/`.

- `internal/cache/semantic_rerank_memo.go:55-120,241-260`: existing completed memo and singleflight bind actual query, endpoint/model/credential digest, document count/order, each document's seven fences and raw Question + newline + Evidence. Do not weaken this identity or reuse across reordered/changed batches.
- `internal/cache/orchestrator.go:296-375`: existing Stats expose stores/dropped/failures/timeouts, Stage1/2, speculative started/reused/discarded, stage P95 and ring sample counts. There are no model-call/memo-hit/flight-join counters. `semantic.go:1472-1499` observes caller wall time including memo/shared waits, not independent model execution. `semantic.go:1365-1368` increments speculative reuse on an adopted matching path, including error outcomes; it is not a successful HTTP-saving count.
- `internal/cache/semantic.go:1287-1293` calls `cacheVectors.predict` before the existing busy guard in `semantic_speculation.go:33-38`. `semantic_cache_vectors.go:92-158` copies vectors/metadata, computes cosine, sorts and runs hybrid/shortlist even when that later guard will abandon optional speculation.
- `internal/cache/semantic.go:1124-1127` primes only context-free recognized summary profiles. `semantic_rerank_memo.go:27-31` goes directly to model work without checking completed memo. Identical summary profiles can repeat computation, but occurrence in the current configuration-fact workload is unmeasured. Do not expand priming while CPU is saturated.

## Two separate hypotheses; root must select one

1. Smallest computation-only hypothesis: repeat the **same existing** `len(sem) >= cap(sem)/2` eligibility check before multi-candidate `predict`, retain the launch-time check, and keep real Qdrant/final rerank unchanged. This skips prediction with no current consumer. No new threshold, capacity, queue or reserved slot. Concurrent capacity may change after the early check, so some optional overlap can be lost. Fixed real candidates and all decision gates retain their paths. CPU/tail improvement is an inference; magnitude is unmeasured.

2. Independent QUERY-only hypothesis: a new helper accepts the complete `semanticEntry q`. Use v7 `semanticEmbeddingModelQuestion(q)` only when it differs from legacy `semanticModelQuestion(q.Question)`; otherwise retain existing `semanticRerankQuery(q.Question)`. Pass that identical actual query to speculative/final/profile computation and memo key. Current rerank entrypoints accept only a question string, so fabricating `{Question: question}` there would lose Evidence/Session guards and is unsafe. Preserve every v7 grammar/relationship/residual-word guard.

QUERY-only leaves semanticModelQuestion/record ID, raw docs, answers, identity, fullSlots, keywords, real Qdrant, candidate ordering/competition, thresholds and margin unchanged. Never normalize docs, split batches, merge duplicate-doc scores or flatten competitors. It changes actual cross-encoder input and can change logits, order, low-score and margin outcomes; embedding guard acceptance does not prove reranker quality. Even normalized queries share computation only when the entire ordered raw document batch also matches. Benefit is unproven without that duplicate-rate evidence.

## Validation required before any new candidate claim

Add bounded, text-free M8 observation if root admits a new diagnostic candidate: actual model calls/documents, completed memo hits, flight joins and source (final/speculative/profile); digest actual query and full ordered doc batch. No new M2 metric namespace or raw prompt/credential logging. M8 Stats/diagnostic contract changes require the cache interface update.

For the early busy check: prove busy skips prediction while still doing real retrieval/final rerank; preserve idle path and cancellation. For QUERY-only: real HTTP fixture must show actual query equals keyed query, raw docs/order intact, complete-context fallback, seven fences, TTL/LRU/cancellation/Reset, hard negatives and unchanged full competitor/margin processing. Real-model correctness and a separately admitted paired performance window remain required. Do not combine both hypotheses in one attribution window. REDACTEDsuspicion stays closed within the finite-fixture limits recorded in `round-002/profile-metadata-audit.json`; safe NEW terminal-reason changes do not justify changing metadata or gates.

## Appendix: six joined cases and finite static diagnosis

Read six existing cause examples, matched their gateway IDs/MISS/success and prompt hashes in classified CSV, and joined labels at sequence 33,85,165,663,2085,2301 (streamed only the first 2302 label lines). No gateway/native raw scan. Reasons below are observed in cause examples; predicted slots are source derivations, not captured runtime slots.

- REPEAT-00042/S3 missing_slot: `重排器单次请求允许的候选数量上限是多少` lacks an input verb recognized by semantic_question_fact.go:31,141-167, deriving ambiguous fact `?`; lines217-219 reject that as missing. This is a conservative grammar blocker, not evidence of a bad index.
- REPEAT-00331/S4 missing_slot: `本进程内一级缓存最多可以容纳几条数据记录` does not match RowAskRE at fact.go:29 because 数据 separates the classifier from 记录. It derives fact `?`; layer identification itself derives l1 (semantic.go:2806-2814,3089-3119). No fact/row/relation fix is authorized in the output-only hypothesis.
- REPEAT-01042/S3 no_key_overlap: `想确认一下，针对这里正在使用的设置，调用重排接口时一批最多能提交多少条候选？只需回答这一项。`
- REPEAT-01150/S3 no_key_overlap: `想确认一下，针对这里正在使用的设置，重排接口一批处理的候选数量最多是多少？我只需要了解这一配置。`

For both no-key cases, relevant rawSlots derive `{negation:false, question_fact:reranker//input_candidate_limit, quantifier:only}`. Prime source-03.json is `调用重排接口时，一次最多会带上多少条候选？`, deriving the same fact/negation but quantifier=once. The raw extractor scans the entire text: semanticEntryFrom:2258 -> extractSlots:2866 -> extractSemanticBaseSlots:3041 -> extractSemanticClaimSlots:3136-3139; regexp/map semantic.go:2820-2829 recognize output 只 as only and 一次 as once. Stage1 exact quantifier intersection (stage1.go:214-241,443-475) excludes that prime. Both texts still share literal 重排/接口/候选 keys, so no_key is not proof of a synonym-key defect. It describes the remaining prefiltered set (stage1.go:482-502). Candidate membership, postings, actual epoch and per-query index contents remain unrecorded. Ready/staleness/capacity guards exist (stage1.go:283-290,364-371,426-427); no index fault is established.

After removing only the output-only token, both query quantifiers derive absent while prime once stays. Stage1 can retain the prime, but semanticTargetMismatch's symmetric quantifier check (semantic.go:3702-3739 via claimScopeSlots:3760) can still reject absent versus once. Therefore an output-only change alone does not establish recovered S3 HITs. Preserve this negative hypothesis result; never silently remove per-call/true-once scope.

The other two examined conflict examples are REPEAT-00082/S3 (task 一次 plus output 只 -> once|only vs prime once) and REPEAT-00016/S1 (output only vs prime no quantifier). These comparisons expose potential parser blockers, not the logged winning/conflicting candidate identity. S1-missing and S2-no-key aggregate counts have no representative IDs in the existing two-per-reason summary, so their causes remain unknown without new bounded diagnostics. No count-based extrapolation is justified.
