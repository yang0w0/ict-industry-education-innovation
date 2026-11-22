OFFLINE_CANDIDATE_NOT_GO_QUALIFIED

Contracts: R2-21 TTFT-QUANTILE-PROTOTYPE, R2-21A LOTTERY-LOCK-ENTRY and R2-21B COLD-COVERAGE-FALLBACK. New 02 preserves sealed 01. M7-only isolated overlay; M0/M12 belong to root. Frozen integration, immutable baseline and production sources were not edited.

Exact preimages (full SHA256):

- `internal/routing/scheduler.go`: `67e3d4ff6d2ad736ec096ee907c6013ce1d6712d7b6693e87dc2677f046e9a7e`
- `internal/routing/servicecurve.go`: `9f448b7d816ed54413eb89fc877eb1ea8e71b256e588701715c769531605d85c`
- `internal/routing/prediction_guard.go`: `5fe7f3a29980309758684b804efdb325a8c60315badff68ca15cdb7b47f2d219`
- `docs/interfaces/routing.md`: `6b7ef20780dea8480852fa19cfcde4c475736efc60f5fce086c67ce91d5eae91`

Intake allowlist: those four files, plus new `internal/routing/servicecurve_ttft_quantile.go` and `internal/routing/servicecurve_ttft_quantile_test.go`. No prior private tests or R1 patches. Qualified TTL and queue-pressure axis inherited from the exact 3b63 files. `CHANGES.json` pins every before/after source and `delivery.patch`.

Value targets default OFF; invalid direct M7 values inactive. One bounded uint64 under original `s.mu` alternates protected/bulk only after original reserve/proof succeeds. Class attempts precede whole old choose/lottery and sorted fallback, with tried IDs skipped. Target success skips lottery; SC family/outer DRR protection remains. Prefix dispatch and failure formatting stay outside the lock; original success finalization and lease are reused. The pre-score admission-gate bypass retains its old selected instance/gates and commits one fallback role only on successful reserve. Cancel/no-Do cannot roll the counter back; Explain does not read/advance a role. No new decision fields, metrics, labels, logger or runtime clock reads.

21B only: before class sorting/attempts, any original hard-eligible scored row lacking valid C or finite-positive prefill disables the entire target set. Whole old choose/lottery/fallback keeps cold rows and commits a fallback role only on original successful reserve/proof in the same mutex transaction. L/U, original gates, primes/startup, clocks and sampling stay unchanged. Added actual Pick comparison with one known/one cold row: cold wins the original policy and must remain selectable by the target-enabled fallback for both roles. Existing tests retained; the whole-lottery/success-skip fixture now has positive prefill in both rows, preserving a fully ready out-of-target fallback then a fully ready target success under 21B.

Draft tests cover activation/value semantics; exact primary ms, TPOT unknown-last and original stable ties; invalid/cold C and prefill; all class reserve failures before fallback with one proof/commit; odd N/four primes/cancel/Explain; actual concurrent Pick role linearization and proof; hard exclusion/context; and OFF choice/cost bits. Explicit OFF/enforce/valid-capacity lottery test compares 32 choices and the next RNG draw against one-draw 10:30 reference. Target-success test checks no lottery draw; separate fallback test compares old whole-lottery choices/draw count. Behavioral and race results are UNKNOWN until root runs them.

Validation performed: PowerShell/.NET only. `export.ps1`: four preimage pins and normalized operation replay for all six source files. `verify-static.ps1`: serialized unified-patch normalized replay for six files; original reserve/proof body text identical after lock-wrapper extraction; old lottery algorithm/draw text identical after lock-entry extraction. See `offline-check.json` and `static-preservation.json`.

NOT RUN (root fresh ticket required): native git apply, Go parser, gofmt, unit tests, build, race, HTTP, services, benchmark. Static text/replay checks do not establish compilation, concurrency safety or performance. No performance win, 50% fast completions, physical feasibility, real GPU or semantic-GT claim. Fresh paired P50/P99 gates and later acceptance remain root work.
