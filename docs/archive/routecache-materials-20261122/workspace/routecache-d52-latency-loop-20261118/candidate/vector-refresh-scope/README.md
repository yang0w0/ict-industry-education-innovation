# Qdrant refresh scope

The cold C32 profile recorded 830 narrowed vector completions and 1,651 lookup vector HTTP-client calls. The 821-call gap is aggregate. It provides no per-request retry attribution. The separate `../vector-retries/receipt.json` describes the existing `semantic_observation.vector.refresh_retries` counter.

The overlay is limited to graceful profile refresh with eviction and lifecycle-owned writes excluded. A successful local write must be an insertion into a fresh, complete Stage1 index without eviction. Its ID must be absent from the original `has_id` list, and the same hard posting intersection as Stage1 must exclude the inserted point for every joined caller. Only contiguous, proved index revisions can survive. The flight retains at most 32 caller proofs, derived with the same guarded slots as Stage1. Final slot mismatch alone is insufficient because Stage1 checks posting fanout first.

Publication detaches the flight from new callers and retains the existing retired-flight capacity, deadline and cancellation. Each eligible delivery re-runs the ordinary Stage1 planner and requires the exact original IDs. A stale index, changed plan, concurrent publication during revalidation, or failed RPC falls back to the existing refresh path. Existing-ID replacement, Reset, index replacement, immediate refresh, and retries use the original behavior. Candidate TTL is still checked on delivery.

The bounded offline test sent requests through the production Qdrant HTTP client to an in-process `RoundTripper` using zero sockets. One successful narrowed lookup with four overlapping same-fence writes made two HTTP-client calls under original invalidation and one under scoped invalidation. Both arms delivered the same seed candidate. The result does not estimate the effect on the cold window, live Qdrant, or gateway latency.

The overlay targets `../src` and validates the original source hashes before generation. The original cold binary matched its receipt SHA-256, `5359a28005cb223ddf19b1a4a53c378588d969c6a06982eb7f626364a1a13040`. Run `python prepare_overlay.py` from any directory to regenerate absolute paths. With a locally available Go 1.27.4 toolchain and module cache, run from `../src` with `GOPROXY=off` and `GOSUMDB=off`.

```powershell
go test -mod=readonly -overlay ../vector-refresh-scope/overlay.json -run '^TestVectorRefreshScope' -count=1 -v ./internal/cache
```

The focused tests and selected existing Stage1 and TTL regressions passed 20 consecutive iterations under Go 1.27.4. Two subsequent runs of the focused tests passed with the Go race detector, GCC 16.2.0, an ASCII GOTMPDIR, and explicit GCC startup-object prefixes in CGO_LDFLAGS. The earlier Windows toolchain errors remain in race-tests.log.

The archived cold job enables complete lookup and Stage1. Its active.yaml omits graceful_profile_search_refresh, which defaults to false. Applying this graceful-mode overlay alone to that job would leave immediate invalidation in effect.
