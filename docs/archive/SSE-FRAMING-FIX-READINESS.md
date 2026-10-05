# SSE-Framing-Fix Readiness

Date: 2026-09-30 (Asia/Shanghai)

## Readiness

**NOT READY for the 36-cell retest.** The framing fix is implemented and the normal test/vet gates pass, but the requested race suite could not start on this Windows host. No race-clean result is claimed. Do not run the 36-cell retest or 1080-cell matrix from this report.

## Change

The non-live streaming path now completes the terminal SSE event before returning. For LF input it emits `data: [DONE]\n\n`; for CRLF input it emits `data: [DONE]\r\n\r\n`. It appends only the delimiter after the terminal line, so `[DONE]` is not duplicated. The change is guarded by `!streamCache.liveMode`; the live-fanout production path is unchanged.

Focused regression coverage verifies exactly one terminal marker for:

- `MISS` with LF and CRLF input;
- `STORED_HIT` through `complete_replay`;
- `MERGE_WAITER` through `complete_replay`;
- the `complete_replay` delivery mode;
- `live_fanout` leader and waiter responses;
- terminal-line endings including LF, CRLF, no final line ending, and a trailing CR.

The change updates `internal/api/server.go`, API framing documentation, the changelog, and focused API tests. It does not change cache policy, routing, Mock behavior, live-fanout production code, workload, or experiment parameters.

## Validation

Using the repository Go 1.27.1 toolchain on Windows/amd64:

- Focused API tests: **PASS** — `go test ./internal/api -run 'TestCompleteReplay|TestTerminalSSE|TestLiveFanoutProductionHandlerSharesOneGenerationAndLateJoinPrefix' -count=1`
- Full suite: **PASS** — `go test ./...`
- Static analysis: **PASS** — `go vet ./...`
- Requested race suite: **UNAVAILABLE / NOT PASS** — `go test -race ./internal/cache ./internal/api ./internal/config` exited each test binary with Windows loader status `0xc0000139` before test output. A separate no-op `go run -race` probe failed with the same status, confirming this host could not launch a race-instrumented binary; it produced no Go race report. Race correctness remains unverified.
- No usable WSL distribution was available in this environment.

## Clean source snapshot and build

The clean snapshot is a separate worktree based on the already frozen streaming-singleflight readiness source. Its working tree is clean after commit:

- Branch: `sse-framing-fix-20260930`
- Commit: `5df05776d5a3ac1e6af4c64f7f1ef1330038fcf2`
- Tree: `13aeb5a7a3e963e00458cee5e961e3b082d3746c`
- Source worktree: `../archive/streaming-singleflight-fix-20260930`
- Go version: `go1.27.1 windows/amd64`
- Binary: `experiments/SSE-FRAMING-FIX-20260930/build/gateway.exe`
- Binary SHA-256: `f5160af12978f269225c2ccbd7524b4b8605de2559923e9961c24ad9380ed19b`

The frozen predecessor worktree and all previous pilot artifacts were left unchanged. The binary was built from the clean commit above.

## Remaining gate

Run the exact race suite in a supported Linux/WSL environment and confirm all three packages pass. Until then, this snapshot is buildable and passes `go test ./...` plus `go vet ./...`, but is not cleared for the confirmatory pilot.

No 36-cell retest, cache pilot, batching sensitivity, or 1080-cell matrix was run. **STOP; await review.**

## Final race gate attempt (2026-09-30)

**NOT READY for the 36-cell retest.** The authorized command was attempted once against the frozen clean snapshot using Go 1.27.1 and the w64devkit/MinGW-w64 15.2.0 compiler:

`go test -count=1 -race ./internal/cache ./internal/api ./internal/config`

The command failed at link time for all three packages. The linker could not find `crt2.o` and `crtbegin.o` under the configured compiler root, so no race-instrumented test binary ran and no race result is established. The complete command output is preserved at `artifacts/logs/race-final-gate-20260930.log`. No production source, experiment parameters, or frozen snapshot were changed. No pilot or matrix was run.

Frozen identity rechecked for this attempt:

- Commit: `5df05776d5a3ac1e6af4c64f7f1ef1330038fcf2`
- Tree: `13aeb5a7a3e963e00458cee5e961e3b082d3746c`
- Gateway binary SHA-256: `f5160af12978f269225c2ccbd7524b4b8605de2559923e9961c24ad9380ed19b`

The final race gate remains unmet. STOP pending review.
