# Streaming Singleflight Readiness Report

Date: 2026-09-30

## Decision: READY for confirmatory pilot

Both requested entry gates pass. This is readiness to submit the frozen implementation for a separately authorized pilot, not evidence of performance benefit. No 36-cell pilot or 1080-cell matrix was run. STOP pending human review.

## 1. Changes and scope

- Production source changes in this stage: **none**. No race fix was required; therefore there is no correctness-fix diff to record.
- No router/cache behavior, workload, Mock behavior, performance gate or tuning parameter changed.
- Added a portable supported race compiler, a separate clean Git source snapshot, validation logs, hashes and this report.
- The original workspace's pre-existing audit changes and historical experiment evidence remain preserved. It was not reset, cleaned or committed over. Its original dirty status is saved in `original-status-before.txt`.

## 2. Race verification

WSL is present but has no installed Linux distribution; Docker is unavailable. Used Go's supported `windows/amd64` race environment instead. [Go race detector requirements](https://go.dev/doc/articles/race_detector#Requirements) require MinGW-w64 runtime >= 8 on Windows. The prior GCC 8.1 installation contains runtime 6 and is not suitable.

Portable official [w64devkit 2.5.0](https://github.com/skeeto/w64devkit/releases/tag/v2.5.0) supplies GCC 15.2 / MinGW-w64 13. Archive SHA-256 verified against the release asset:

`7ac8f55befb93720f048f2c788704543fbc632c0164a8239ecbdefc9559481c5`

An ASCII compiler path and explicit GCC `-B` select the matching compiler/assembler/linker. Earlier attempts accidentally reached the old assembler, then encountered ThreadSanitizer shadow-allocation error 87 inside the sandbox. The supported compiler suite succeeded outside the sandbox, both before freezing and from the clean snapshot. These startup failures occurred before test execution and are retained; they are not claimed as race PASS results. The inside/outside comparison points to an execution-environment constraint, rather than a reported application race; the exact Windows sandbox mechanism was not diagnosed.

| Source | Command | Result |
| --- | --- | --- |
| Original audited implementation | `go test -race ./internal/cache ./internal/api ./internal/config` | PASS: cache 28.909s; api 5.354s; config 2.970s |
| Clean committed snapshot | `go test -count=1 -race ./internal/cache ./internal/api ./internal/config` | PASS: cache 28.810s; api 7.475s; config 2.356s |

No test was disabled or deleted. No data race was reported. `-count=1` ensures the final verification did not reuse the original test result.

## 3. Clean source freeze

Clean source location:

`<project-root>\streaming-singleflight-clean-source-20260930`

Branch: `streaming-singleflight-readiness`

Commit: `81583a440b3e058a1e7befe14d8f7f5fe4aa65ed`

Tree: `dec1ea941dc64c99dbd8707150a810c2ceafcf60`

Parent/original HEAD: `33759ea95107280f7af56107a772db1221a22a48`

The snapshot was cloned locally without hardlinks, then overlaid with all tracked files and the previously untracked source/tests/contracts/audit Markdown. It consolidates earlier audit-stage changes as well as streaming singleflight; the commit diff is not represented as solely this stage's implementation. Untracked experiment outputs, caches, binaries and temporary files were not imported. Historical evidence remains in its original location.

All **375** captured files were checked byte-for-byte by SHA-256 against the original workspace. The manifest records working-tree bytes; Git may normalize line endings in committed blobs according to existing attributes. After all validation, all 375 hashes still match, with **0 mismatches**. `git status --porcelain` is empty, and commit/tree unchanged. This cleanliness statement applies to the separate snapshot, not the intentionally preserved original dirty workspace.

Source manifest SHA-256:

`bd17bc7c7c890ebaba31baef291f82decec625fe82fc142e7b8535102837f826`

## 4. Clean-snapshot rebuild and checks

All commands ran from the committed clean source. Outputs were written outside it.

| Check | Result | Evidence |
| --- | --- | --- |
| `go build -o <evidence>/routecache-gateway.exe ./cmd/gateway` | PASS | `clean-build.log` |
| `go test -count=1 ./...` | PASS, all repository test packages | `clean-go-test.log` |
| `go vet ./...` | PASS, exit 0, no diagnostics | `clean-go-vet.log` |
| Specified uncached race suite | PASS, all 3 packages | `clean-race.log` |
| Frozen source verification | PASS, 375 files / 0 mismatches | `source-manifest.tsv`, `clean-freeze.json` |
| Working tree clean / correct revision | PASS | `clean-freeze.json`, `binary-build-info.txt` |
| Default remains `complete_replay` | PASS | `internal/config/config.go:1489,1493`; `config/config.example.yaml:66`; `TestSingleflightDefaultsAndValidation` included in passing config suite |

Gateway binary:

`<project-root>\streaming-singleflight-readiness-evidence-20260930\routecache-gateway.exe`

SHA-256: `82bf044a94c91c176ac1625d88fe2c2fcbaf6f52cb02bcc46aba78748cc50b2f`

`go version -m` records Go 1.27.1, windows/amd64, `CGO_ENABLED=1`, the frozen revision and **`vcs.modified=false`**.

Example config SHA-256: `5654a514d265b5e8749f9ac0b708a9105edfacb701b6db64eff8b8d2968fc692`

`go.mod` SHA-256: `60f7d1b6b1f17d9ad3636b61422c509d301117730459c98bbc69d56089b67676`

## 5. Evidence and reproduction

Evidence directory: `<project-root>\streaming-singleflight-readiness-evidence-20260930`

Retained logs include `original-race.log`, `original-race-supported.log`, `original-race-explicit-tools.log`, `original-race-external.log`, `original-race-unsandboxed.log` and all final clean checks. Empty build/vet logs reflect successful commands without diagnostics, with successful exit codes recorded below.

`validation-results.json` records the final command outcomes; `clean-freeze.json` records hashes and cleanliness. `toolchain.txt` records compiler versions. The report is kept outside the frozen source so documenting results does not alter its identity.

Reproduction environment used (PowerShell, outside the sandbox for race):

```powershell
Set-Location '<project-root>\streaming-singleflight-clean-source-20260930'
$compilerDir = Join-Path $env:TEMP 'routecache-race-toolchain-2.5.0'
$compilerBin = Join-Path $compilerDir 'bin'
$env:CC = (Join-Path $compilerBin 'gcc.exe') + ' -B' + $compilerBin + '/'
$env:PATH = $compilerBin + ';' + $env:PATH
$env:GOCACHE = '<project-root>\tmp\go-build-race-readiness'
$env:GOPATH = '<project-root>\tools\gopath'
$env:GOMODCACHE = '<project-root>\tools\gopath\pkg\mod'
$env:GOTELEMETRY = 'off'
$go = '<project-root>\tools\go127\bin\go.exe'
& $go build -o '<project-root>\streaming-singleflight-readiness-evidence-20260930\routecache-gateway.exe' ./cmd/gateway
& $go test -count=1 ./...
& $go vet ./...
& $go test -count=1 -race ./internal/cache ./internal/api ./internal/config
```

## 6. Remaining uncertainty and stop boundary

- Passing race tests establish no detected race on the exercised paths, not absence of every possible concurrency defect. Linux/WSL race verification was not performed.
- The successful environment is Windows/amd64 with the documented supported compiler outside the sandbox. Dependencies were available in the recorded Go module cache; this is not an offline/hermetic-build claim.
- Existing correctness/resource/lifecycle tests ran as part of the full suite. This stage added no new performance measurements and cannot establish waiter-latency improvements or offload preservation under pilot load.
- Historical experiments are not regenerated with this snapshot. The byte manifest covers the selected source snapshot, not a newly created archive of every historical experiment artifact.
- Any earlier experimental uncertainties remain outside these two entry gates; this report does not resolve them by implication.

**READY for confirmatory pilot. STOP. Await separate human review/authorization; no next-stage execution.**
