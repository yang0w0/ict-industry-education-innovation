# C-M7 component delivery

Implemented the isolated `general_decode_guard_v1` component under CONTRACT-03-M7.
This is an offline review candidate; it has not been compiled or executed.

- Source changes: two new files in `source/internal/routing/`, a zero-off Config
  field and explicit unfrozen-enable rejection in `scheduler.go`, and the M7
  interface document. Legacy `decode_guard.go` and DG22 defaults are unchanged.
- Exact exported types/methods and integration boundaries: `api-contract.json`
  and `source/docs/interfaces/routing.md`.
- Full scoped patch and before/after SHA256: `delivery.patch`, `CHANGES.json`.
  Before hashes refer to the team's immutable matching baseline files; new files
  have null before hashes. Patch reverse applicability was checked against this
  private source without applying it.
- Go test drafts cover N0/1/2/3/4/8, complete eligible sets, unknowns, stable ties,
  the best alternative not being last, rational boundaries, local RR4 roles,
  finite ranks, retained pending calibration, late/wrong/duplicate completions,
  immutable/strictly prior predictions, TTL expiry/recovery, bounded state,
  cancellation and original CommitRegistered/real-work release.
- `offline-review.json` checks only JSON parsing, delimiters and top-level text.
  It is not Go parsing, gofmt, compilation, tests, race or runtime acceptance.

Modes remain separate: empirical maxima are descriptive screening with explicit
`empirical_no_family_coverage`; strict finite-rank mode never downgrades. Current
C32 N4 strict calibration is unreachable within TTL60 under the documented rate.
`readiness-feasibility.json` distinguishes zero-delay arithmetic from a revised
4-second target-visibility approximation. Neither establishes live readiness.

`Seal` captures one timestamp after actual successful original reserve and before
Pick returns. Future wiring must copy that returned `SelectedAt` to original
`Decision.DecidedAt`, then M11 reuses that exact origin. Seal never recomputes the
Choose-time model/pending-calibration predictions using intervening completions.

Next checks require the controller's explicit ticket, run from `source`:

```powershell
gofmt -w internal/routing/general_decode_guard.go internal/routing/general_decode_guard_test.go internal/routing/scheduler.go
go test ./internal/routing -run '^(TestGeneralDecodeGuard|TestDecodeGuard)' -count=1
go test -race ./internal/routing -run '^TestGeneralDecodeGuardConcurrentTickets$' -count=1
```

All three are NOT_RUN. No active M0/M11/M12 wiring, backend/service/HTTP/load,
latency/capacity changes, GPU validation, commits or pushes were performed.
