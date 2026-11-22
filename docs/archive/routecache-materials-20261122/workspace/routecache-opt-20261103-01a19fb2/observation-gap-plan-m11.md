# M11 observation gap plan

Read-only proposal; no source/build/load. Preserve Goal/protocol/budget/v10 source12. Later approval: independent 8192-request diagnosis, not 65536 or acceptance. No listener work.

## Existing measurements

Paths relative to integration checkout:
- internal/api/server.go:494 samples handler start; :498/:701/:704 records/propagates request_id via M3/existing X-Request-Id. Join nativeHTTP by opaque ID, never parse its epoch. Handler epoch is absent.
- :937/:1072 decision elapsed; :1210-1217 per-attempt dispatch elapsed BEFORE Adapter.Do, not wire write; :1221-1231 observed pool wait; :771-801 semantic total/reason/timeout/failure-open.
- :2721-2733 has complete SSE visible-content read time and first_visible_ttft_ns, no epoch. :2743 ttft_ms means first SSE line, possibly role-only.
- cache_handler.go:125/:138 has live frame/visible epochs; :486 replay first-write need not mean visible content. Flush: :70/:753 or server.go:2840. bodyFlushMS only reaches sampled warnings (:2885).
- server.go:4499-4536 has terminal access/duration_ms; logger.ts means serialization. cache_leader_complete (:2373) means publication. Neither measures response completion.
- latency_phases.go:317-350/:908 has partial phase_segments; some stages check only endpoint, missing-start elapsed becomes zero (:354-362). Not a complete timeline.

## Smallest additions

Reuse metrics.latency_phases.enabled (s.phaseStats != nil); default-off, original tenant/model. Add handler_enter_unix_ns=start.UnixNano() from SAME :494 sample; no extra clock read.

Fixed record: event epoch + monotonic elapsed_ns + observed. At :1216 capture each adapter attempt; retain old fields. At :2723 reuse at for upstream_first_visible_unix_ns. Sample downstream_first_visible_flush_return_unix_ns once after corresponding :2840 Flush; this proves Flush returned, not client receipt. Capture response_terminal after terminal write/Flush with outcome; sample handler_finalize at :4499 separately, after response/drain work, including error/cancel. Reuse SSE parser. Cache/replay/merged paths retain provenance; no invented upstream events. Raw first HTTP body byte remains unmeasured.

True upstream write is missing: docs/interfaces/backend.md:34 exposes Do(ctx,...), :11 only documents WithConnWait. Request M3 contract confirmation of HTTP ctx/httptrace propagation. M11 can then install WroteRequest with fixed first/last completion/error samples and count per attempt (transport may retry). Missing callback stays unmeasured. Callbacks write a private mutex-protected record, never fields/unsynchronized phaseTimeline. No M3 implementation read/edit here.

M8 proposal: opt-in bounded immutable scalar snapshot on SemanticLookupResult, requested through SemanticInput. Copy after LookupSemantic returns (server.go:756-763) into existing access log; no headers. Include stable terminal/subgate enums, observed wall/wait/service ns, worker/join/memo/speculation provenance, bounded counts and partial/canceled flags. M8 owns meanings/limits; overlapping work is not additive. Publish immutable worker outcomes; cancellation snapshots partial state without waiting or late log mutation. SemanticTrace stays separate: cache.md:312-319/api.md:184 restrict it to env+loopback+test-*; do not widen it for ordinary workload observation.

## Validation after approval

Update api/cache contracts; M3 contract if tracing write. Focused tests: zero versus absent, cache/error/cancel/no-visible, retries, callback races/late completion, default-off absence, unchanged HTTP bytes/headers. One access record, bounded storage, event-only clocks; no per-token samples/global map/new log calls. Native/gateway epochs remain independent; cross-process differences are signed and clock-sensitive. No Accept/duration epoch projection or aggregate-P99 subtraction. Join each request, inspect native TTFT tail cases/concrete MISS gates; closure/missing counts remain separate from original metric acceptance.
