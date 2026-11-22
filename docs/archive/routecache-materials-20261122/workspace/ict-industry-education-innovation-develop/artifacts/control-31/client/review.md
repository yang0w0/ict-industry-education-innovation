# M14 review work record

Status: M14 changes complete and frozen; process window released to main.

Frozen public contract: `docs/interfaces/tooling.md`, dynamic control v0.1.1.
Ownership handoff completed at HEAD `ad596493cc9cd3300fc58230fc8cf911d55eb20c`. All earlier work was preserved. No index operation, commit or push was performed by this agent.

## Verified from current source

- `grant` and first stop acknowledgement share `runControl.mu`; new grants are rejected after acknowledgement.
- Existing grants are retained; `http_started_at` is recorded immediately before the HTTP client call, independently of grant time.
- Stop seals dispatch context only. `time.AfterFunc` independently cancels request context at the drain deadline.
- Workers account a unique terminal before writing the live row. Remaining frozen identities receive `not_dispatched` rows.
- CSV control columns are appended only when `res.Control != nil`; default control is false.
- Output closure/write errors are propagated to control acceptance. Parent stdout consumption remains a documented precondition, with runner fallback required for blocked pipes.
- Existing unit coverage includes stop/repeat, drain timeout, granted-but-cancelled-before-send, original failure preservation, missing/duplicate terminals, CSV failure, malformed command and early EOF.

## Evidence-backed repair and coverage

1. External stop reason `normal_completion` collided with the internal finish reason. A targeted regression actually failed before repair: one undispatched identity was marked completed with no error and both performance validity fields true (`red-test.log`, test exit 1). The minimal repair separates internal completion origin from arbitrary external reason and checks interrupted state in the performance summary. After repair the same case returns controlled exit 2 with both validity fields false. JSON commands and CSV schema are unchanged.
2. The tooling contract opening had still labeled the historical dynamic-control request unimplemented. It now preserves the historical request and points to the implemented contract, with storage admission still independent.
3. Five additional narrow boundary tests passed: explicit cancel; oversized input; failed stdout writer; independent 30 ms drain cancellation while stop-event output blocks; and a pre-acknowledgement grant whose real HTTP call starts after acknowledgement. The last test retains its grant and success terminal with zero new grants after stop.

Implementation diff: `control.go` separates stop source and provides synchronized interrupted-state access; `main.go` uses that source for performance-summary validity; `control_test.go` adds regressions and owned-backend evidence; `docs/interfaces/tooling.md` clarifies the existing interface and change record. No gateway, routing, cache or Mock implementation was changed.

## Actual validation

- `go test ./tools/loadgen -run '^TestControl' -count=1 -v`: 12 tests passed, exit 0 (`control-tests.log`, `control-tests.exit`). This includes existing stop/repeat, conservation, cancellation and output-failure tests. Rejected-input cases are successful negative tests, not accepted clients.
- `go test ./tools/loadgen -count=1`: package regression passed, exit 0 (`package-tests.log`, `package-tests.exit`).
- `go build -o artifacts/control-31/client/loadgen.exe ./tools/loadgen`: exit 0 (`build.log`, `build.exit`). Binary SHA256 `9edfdc0552cd85fe8de684d8de9d7a97f2a49e71588de0a34f64ef8431f40654`, 11130368 bytes. Source, dependency and contract hashes are in `binary-identity.json`; build metadata is in `binary-buildinfo.txt`.
- `git diff --check -- tools/loadgen docs/interfaces/tooling.md`: exit 0, with a Git line-ending notice only.
- Default compatibility: the package regression checks historical first-18-column order and protocol identity. Source review confirms control-default false and conditional appended control columns. Full default CLI completion, all-column prefix and actual exit behavior are assigned to B's real-process scenario; this source review alone does not prove every default CLI path.
- Process-level acceptance is owned by B; A does not infer it from package tests.
- Race detector was not run; no previous unavailable environment result is inherited as a pass.

## Remaining boundaries

- Blocked stdout does not prevent the drain timer from cancelling HTTP contexts, as tested. Final event delivery still requires the documented consuming parent; runner fallback is necessary when that precondition fails and must not be called full control acceptance.
- The final composite acceptance must inspect sidecars, the FINALIZED event and process exit together, as contracted. A sidecar field alone cannot prove final-event delivery or process completion.
- These are bounded control tests, not performance evidence. Storage admission and full-repository checks remain main/C responsibilities.

## Resource ownership

- Targeted test process PID 39208 owned automatic `httptest` loopback listeners on ports 49546, 49548 and 49550; test fixtures defer listener closure, and the test process exited 0. No shared backend or service was used or stopped.
- Package tests and build ran in foreground with normal Go-managed temporary cleanup; no persistent helper was started.
- Post-build process inspection found no executable running under `artifacts/control-31/client/`.
- No collection, vector seed or L3 runtime storage was created. The only persistent binary is the owned target above; text artifacts total a few KiB.
