# M16 runner process acceptance

Status: A–F control acceptance passed on the real M14 binary. Storage admission is separate and remains unresolved; no performance workload or semantic service was started by B.

## Frozen inputs and minimal changes

- Reused `client_control.py`, `semantic_perf.run_load` and the existing A–F fixture. No second runner, gateway/cache/routing/Mock changes or dependency changes.
- Binary: `artifacts/control-31/client/loadgen.exe`, SHA256 `9edfdc0552cd85fe8de684d8de9d7a97f2a49e71588de0a34f64ef8431f40654`, 11130368 bytes. `control-command.json` and each scenario's `ownership.json` prove the actual `LOADGEN_CONTROL_BIN` binding.
- Runner now independently checks full CSV/live identities, qualification/terminal timestamps, HTTP 200 completeness and valid output, diagnostic JSONL/close counters, outcome/exit and performance validity. A final runner-journal write failure now prevents acceptance.
- Tests retain binary/process/backend ownership and failure evidence; real stdin closure has a bounded rejected fallback. Four derived-evidence negative checks reuse completed owned evidence without further HTTP requests.
- C's requested preflight fixes count the whole owned output tree and refuse runtime deletion when any owned process exit is unconfirmed. Ordinary performance calls still reject on storage clearance.
- `evidence-review.json` contains source hashes for M16 scripts/docs and imported test helpers. No M14 implementation was read to bypass its interface.

## Actual process results

`control-tests.log`: exit 0; 10 tests, zero skipped. A–F generated 48 controlled planned identities plus 6 default identities: 54 total, 22 actual fixture HTTP requests. All controlled grants had exactly one terminal.

| Scenario | Planned | Not dispatched | Granted/terminals | Exit | Control | performance_valid |
| --- | ---: | ---: | --- | ---: | --- | --- |
| A normal | 6 | 0 | 6 success | 0 | pass | true |
| A default | 6 | n/a | 6 valid HTTP 200 | 0 | compatibility pass | normal CLI |
| B running stop | 10 | 8 | 2 success | 2 | pass | false |
| C drain deadline | 8 | 7 | 1 drain_cancelled | 3 | pass | false |
| D repeated stop | 8 | 7 | 1 success | 2 | pass | false |
| E original failures and abort | 6 | 2 | 1 each: success, http_error, transport_failure, http_200_incomplete | 2 | pass | false |
| F simulated budget | 10 | 8 | 2 success | 2 | pass | false |

For all six controlled cases: `planned = not_dispatched + granted`, `granted = terminal_count = sum(terminals)`, `granted_after_stop = 0`. Total controlled planned 48 = 32 not dispatched + 16 granted/terminals. HTTP 200 with incomplete output in E remains a failure, and the original EOF transport failure remains separately visible.

C's configured drain was 120 ms; actual loadgen-clock drain was 120.428 ms, followed by cancellation terminal, output close, FINALIZED and process exit. B/D/E/F drained successfully after acknowledgement; their durations are in `evidence-review.json`.

F explicitly used `test_event=true`, sample 17 bytes against a fixture limit of 16 bytes. The runner journal records BUDGET_TRIGGER → STOP_REQUESTED → STOP_ACKNOWLEDGED → CLIENT_COLLECTED. The stdout FINALIZED event exactly matches the closed control file; backend stop observations read final CSV/live/performance/diagnostic/runner files before listener shutdown. Same-runner-clock ordering was independently recomputed as collection ≤ service-stop request ≤ backend observation ≤ backend stop ≤ service-stop completion. No subtraction of clocks across processes was used.

Default CLI preserved the complete uncontrolled CSV column order as the controlled CSV prefix; only the documented ten control columns were appended. All six default responses were complete, output-valid HTTP 200, exit 0.

No process scenario observed a pregranted request beginning HTTP after stop acknowledgement; these are counted separately from new qualifications and are not forbidden by the interface. M14's synchronization evidence is delivered by A.

## Negative results and limits

- Real stdin closure, an unresponsive child and injected reader failure all returned within the independent finite fallback; their runner results are `control_failed`, `forced=true`, `fallback_used=true`, `performance_valid=false`. These are successful negative tests, not complete client control acceptance.
- Derived invalid HTTP 200 output, missing diagnostic evidence, final journal write failure and an aborted run falsely marked performance-valid all rejected acceptance, without fallback or new requests. Original successful evidence remains intact.
- The running-client service-stop gate rejected an early stop callback.
- `evidence-review.py` independently re-read raw results, controls, CSV, events, backend observations, source hashes and process state; exit 0. All 11 recorded owned PIDs had exited, all six backend ports were closed, and no shared service was stopped.
- The first pure mock-preflight run had two test-fixture serialization errors (a MagicMock JSON payload); `semantic-tests.log` preserves that failure. After making the fixture's mocked HTTP payload serializable, `semantic-tests-fixed.log` passed all 11 tests, exit 0. This was not a Qdrant run or a storage qualification result.
- B's artifacts were approximately 0.34 MiB before this report. No performance metric, storage improvement, real budget overrun reproduction or production durability claim is made.

Main owns full-repository Go checks, broader Python regression, structural gate, final diff and storage/control admission decision.
