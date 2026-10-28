# Streaming Singleflight Implementation Report

Date: 2026-09-30

## Summary

Implemented the explicitly configured `live_fanout` path while keeping `complete_replay` as the default. A live flight owns the upstream context, stores a bounded ordered prefix, and gives each subscriber an independent bounded tail and writer. A waiter joining mid-generation reads sequence 1 through the current prefix and then the live tail. Cache lookup/commit and leader installation are serialized per key so a request whose earlier lookup missed cannot start a second generation after the prior flight commits.

The 36-cell confirmatory pilot and the 1080-cell matrix were not run.

## Files changed for this implementation

The workspace already contained unrelated audit-stage modifications before this implementation. Those changes were preserved. The implementation touched these files:

- `internal/cache/live_fanout.go` (new): bounded journal, sequence tracking, isolated subscriber queues, active-flight budget, cancellation and cleanup.
- `internal/cache/live_fanout_test.go` (new): prefix/tail, slow subscriber, cancellation, commit race, uncacheable completion and resource-limit tests.
- `internal/cache/singleflight.go`: per-key lock lifecycle and live-flight reference.
- `internal/cache/orchestrator.go`: `JoinLive`, exact cache recheck, live subscriptions, flight-owned context, `CompleteUncacheable`, shutdown cancellation and delivery-mode result.
- `internal/cache/join_lifecycle_test.go`: give each completion/failure race iteration a distinct key because exact cache recheck now correctly returns a stored hit when a prior iteration used the same key.
- `internal/api/live_stream.go` (new): producer-side SSE framing; only complete SSE events are published.
- `internal/api/live_stream_test.go` (new): SSE parsing, incomplete-frame rejection, production-handler late join, subscriber disconnect and shutdown tests.
- `internal/api/server.go`: live-mode selection, flight context for upstream reads, producer/subscriber separation, incomplete-stream handling and delivery-mode fields/headers.
- `internal/api/cache_handler.go`: independent subscriber writes with deadlines, first-frame/first-visible measurements and disconnect/error outcomes.
- `internal/config/config.go`, `internal/config/config_test.go`, `config/config.example.yaml`: explicit mode and fixed resource limits; `complete_replay` remains the default.
- `cmd/gateway/main.go`: cancel active live flights during shutdown.
- `docs/interfaces/cache.md`, `docs/interfaces/api.md`, `docs/interfaces/config.md`, `docs/interfaces/gateway.md`, `CHANGELOG.md`: public contract and behavior documentation.

## Change rationale and diff summary

| Problem | Change | Why this is correct |
| --- | --- | --- |
| A live waiter otherwise waits for the full generation or sees only future events. | Add one sequence-numbered prefix journal and per-subscriber cursor/tail; subscribe under the journal lock. | Registration and event publication have a single ordering point. A late subscriber can replay all retained frames before consuming later frames. |
| One blocked subscriber could stall upstream or other clients. | Producer only publishes complete frames to bounded queues. Each client writes in its own handler/subscriber goroutine with a configured write deadline. A subscriber that exceeds its own queue/deadline is detached. | Client network I/O is not executed by the producer. Queue exhaustion affects that subscriber and releases its queued references. |
| A leader HTTP request context canceled the upstream even when waiters remained. | Use the live flight context for upstream generation; cancel it when the last subscriber exits or shutdown cancels flights. | Client request contexts govern each subscriber. The shared producer follows the lifecycle of all subscribers. |
| An earlier cache miss followed by a delayed Join could elect a second leader after commit. | Add a per-key lock shared by exact cache recheck/leader installation and cache commit/removal. | The key is either observed as stored, joined to the existing call, or elected as the sole leader. Unrelated keys do not wait on cache I/O under the global flight-map lock. |
| EOF, missing terminal event, parse failure or partial SSE could be mistaken for a complete replay/cache value. | Publish only delimited frames; require the live producer to finish a complete SSE frame at `[DONE]`; fail the flight on premature EOF; do not cache reconstruction failures. | An incomplete generation cannot become a stored entry or be reported as a successful live stream. |
| A valid, complete live stream may be too large or unsuitable for cache reconstruction. | Add `CompleteUncacheable`: live subscribers finish successfully, no cache entry is committed, and complete-replay fallback waiters are released to retry. | Cacheability is separated from whether the already delivered upstream stream itself completed. |
| Live was enabled but a request could not subscribe due to a resource cap. | Emit `fanout_bypassed` in `JoinResult`, access log and `X-Singleflight-Delivery-Mode`; wait using complete replay. | The actual fallback path is observable and cannot be mislabeled as live fan-out. |

Classification remains `MISS`, `STORED_HIT`, and `MERGE_WAITER` in `X-Cache-Outcome` and request fields. Existing `X-Cache-Status` values are unchanged. New `X-Singleflight-Delivery-Mode` values are `complete_replay`, `live_fanout`, and `fanout_bypassed`.

## Deviations from the design

- Added `CompleteUncacheable` to distinguish a complete upstream stream that cannot be reconstructed/stored from a genuinely incomplete stream. The design requires collector-overflow/payload failures to avoid cache commit; keeping live subscribers' completed bytes intact avoids turning a valid delivered stream into a false subscriber failure. Complete-replay fallback waiters still retry because no reusable response value exists.
- Resource-limited live requests use the explicit delivery value `fanout_bypassed` and complete-replay wait. This makes the design's required fallback reason observable.
- A global byte budget is initialized once per cache orchestrator from the frozen first live-fanout configuration. Runtime configuration reload does not resize active budgets; settings remain fixed for the process, matching the design's freeze requirement.
- Remote/cross-replica joins remain complete-replay; live fan-out is process-local as scoped by the design.

No router scoring, cache policy/admission, Mock latency law, workload, or performance gate was changed.

## Correctness and integration test results

Final `go test ./...`: **PASS** for all repository packages.

Relevant live tests include:

- LF/CRLF framing, multiple frames, and incomplete SSE frame rejection.
- Late join receives prefix plus live tail in sequence.
- Production HTTP handler path: leader plus late waiter, one adapter/backend generation, byte-identical complete SSE bodies, and exactly one `[DONE]` event.
- Slow subscriber reaches its bounded limit and is detached while the fast subscriber and producer continue.
- Leader disconnect leaves the flight running for an existing waiter; last subscriber departure cancels the producer.
- Waiter disconnect releases only its subscription; subscriber handler exits.
- Shutdown wakes a subscriber and its handler exits.
- Upstream failure/incomplete flight is not cached.
- Complete but uncacheable stream ends live subscribers without creating a stored entry.
- Concurrent commit/Join does not create a second leader; post-commit Join observes the stored hit.
- Active-flight, journal and total-pending-byte limits; resource fallback reports `fanout_bypassed`.
- Config defaults and validation; `complete_replay` remains the default.

The first full run surfaced a test synchronization error in the subscriber-cap test: it observed the second subscriber rather than waiting for the third request to enter fallback. The test barrier was corrected to wait for the third waiter. No production setting or algorithm parameter was adjusted for this test.

## Race tests

Attempted:

```text
go test -race ./internal/cache ./internal/api ./internal/config
```

**NOT VERIFIED:** all three test processes exited with Windows status `0xc0000139` before test output. Adding the available MinGW DLL directory to `PATH` did not change the result. Ordinary tests pass, but this does not establish race freedom. The race gate in design §9 therefore remains open.

## Other validation

- `go build ./...`: **PASS**.
- `go vet ./...`: **PASS**.
- `go run ./tools/structurecheck -root (Resolve-Path '.').Path`: **PASS** (17 modules and required entry files/sections).
- Standalone gateway binary build: **PASS**.
- `go test -race ...`: **NOT VERIFIED**, as detailed above.
- No performance experiment, correctness smoke matrix, confirmatory pilot, cache pilot, or formal matrix was run in this stage.

The Go commands emitted an access-denied warning while attempting to create a Go telemetry upload token under the user profile. Tests/build/vet completed successfully except for the race-runtime failure described above.

## Resource-limit results

Unit tests exercised:

- Per-flight prefix/journal cap.
- Per-subscriber queued-byte cap and isolation from a fast subscriber.
- Orchestrator active-flight cap.
- Shared total-buffer cap.
- Subscriber-count cap and observable complete-replay fallback.
- Incomplete SSE frame cap/EOF rejection.

Configured defaults are `max_journal_bytes=1048576`, `max_subscribers=64`, `max_subscriber_queue_bytes=65536`, `max_total_queue_bytes=67108864`, `max_active_flights=64`, and `subscriber_write_timeout_ms=5000`. No performance tuning was performed.

## Source and binary hashes

The repository was already dirty before this stage and still contains other audit-stage edits. The commit hashes below are the unchanged base commit/tree; they are not a clean commit of this implementation.

- Base commit: `33759ea95107280f7af56107a772db1221a22a48`
- Base commit tree: `3513f2a8eb3ba07e3a0e19db3113bd0cadad9731`
- Current implementation-file manifest SHA-256 (sorted relative paths and file SHA-256 values for the files listed above, excluding this report): `901d48fb3123ad18a52cfbd0da68ba6c693f0b898a16285fc5fb6288253451c8`
- Gateway binary: `tmp/streaming-singleflight-implementation/routecache-gateway.exe`
- Gateway binary SHA-256: `27de540be0fe973b0a3287da9d8adc3c1dc24e5efe1101e3d8c04ef45c6f0ecf`
- Go version: `go1.27.1 windows/amd64`

The manifest is an implementation-file snapshot digest, not a Git commit/tree object. The working tree was not committed or staged.

## Known failures and remaining uncertainty

- Windows race detector execution is unavailable in this environment; concurrency correctness is not fully verified until the relevant race suite runs successfully on a supported runtime.
- The integration test uses an in-process scripted SSE adapter and test writers. It validates handler wiring and subscription lifecycle, but not behavior through a real network proxy or a real inference backend.
- Slow-writer behavior is bounded by `ResponseController` deadlines when the writer supports them; unsupported writers are detached with an error. Real deployment writer/proxy deadline behavior remains unmeasured.
- Multi-process live fan-out, real backend SSE variations, memory under sustained high concurrency, and performance effects remain untested.
- No A/B performance result exists for `live_fanout`.

## Confirmatory pilot entry condition

**Not yet satisfied.** Correctness unit/integration tests, full build, vet and structure checks pass, but design §9 requires the relevant race tests to pass before a performance pilot. The 36-cell pilot must remain stopped until `go test -race` succeeds in a supported environment and the implementation is independently reviewed. No performance pilot or formal matrix was run.
