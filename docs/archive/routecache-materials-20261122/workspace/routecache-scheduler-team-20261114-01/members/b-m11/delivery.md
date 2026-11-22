# B-M11 offline delivery

Root cause is missing wire timing: the preserved S1/S2 raw packets contain 960 complete business responses with usage, but no mock_diagnostic or timings. diagnosis.json records all counts, joined-request identity matching and raw/log SHA256. A unit conflict is not established.

The patch reuses the existing SSE event collector/reader and completion callback. It requires verifiable usage and all mock_decode_v1 fields, preserves N-unit timing and the existing >1 sample gate, excludes canceled/retried/failed/replayed Mock learning targets, preserves the old exclusion value, and adds bounded details plus denominator evidence. The legacy real-backend constructor changes only additive diagnostic fields. server.go has exactly three inserted sample/diagnostic lines. No production reader, Do, routing, lookup, retry or cache change.

completed_generation_bridge_test.go contains protocol and real HTTPAdapter/handler/M7 test drafts: LF/CRLF, one-byte/arbitrary splits, multi-data events, no dispatch before event delimiter, strict missing/null/invalid fields, counts/units, explicit invalid Mock plus valid real timings, incomplete generation/stream, retry, one Do per attempt, accepted-target counts and drained real work. Fixture timings are synthetic protocol values; they provide no performance evidence.

Validation performed: offline file-boundary assertions, unchanged real-backend constructor assertion excluding additive Detail assignments, UTF-8/LF/whitespace, JSON parse, SHA256 and unified-patch in-memory roundtrip. offline-checks.json is only file-integrity evidence. Go grammar, gofmt, build, tests, HTTP and performance are NOT_RUN under CONTRACT-02-TIMING.json and the team AGENTS.md HOLD. No runtime PASS is claimed.

Narrow checks pending an explicit controller ticket, from source:

```text
gofmt -l internal/api/decode_observation.go internal/api/decode_guard.go internal/api/server.go internal/api/completed_generation_bridge_test.go
go test ./internal/api -run 'Test(CompletedGenerationBridge|MockDiagnosticTrainingContract|MockDiagnosticHTTP|DecodeGuard|OfficialLlamaTimingFixtureThroughHTTPParserAndWindow|ServiceCurveTrainingTPOT)' -count=1
```

A's final-usage producer delivery and an authorized execution window remain dependencies. C's V2 callback is UNKNOWN_UNFROZEN_NOT_WIRED and does not block this timing-branch patch. Generic real-backend typed-adapter requirements are recorded in contract-proposal.json only. CHANGES.json pins before/after source hashes; delivery.patch covers only assigned M11 paths and api.md. No commit, push, production edit or performance acceptance.
