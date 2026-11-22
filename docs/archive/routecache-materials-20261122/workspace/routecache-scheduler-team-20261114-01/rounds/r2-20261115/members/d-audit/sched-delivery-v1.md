# SCHED C128 finite runner v1

Status: offline implementation only; native/HTTP/Go NOT_RUN. Root review and a new S01 ticket are required by R2 AGENTS.md and CONTRACT-R2-04-SCHED-QUALIFICATION.json.

Run order is RR1, a02, a01, RR2. RR1/a02 and a01/RR2 each provide one initial candidate pair. Neither candidate has three independent pairs or both orders; stable acceptance and FINAL remain NOT_RUN. No pooling across the two different candidates.

`sched_qualification.py` inherits the sealed v2 `clean_job` unchanged and imports its OwnedJob helper. Every native root, AIPerf worker descendant and signal helper belongs to the dedicated Job. Creation/cleanup use original handles; any force, nonzero exit, unknown Job membership or occupied port fails and stops subsequent arms. No old report script is imported or executed.

`sched-bindings-v1.json` binds 21 exact paths/hashes, including both new executable Python files, unchanged v2 controller/helper, contract, plan, original binaries, original B0/config-only a01/a02, complete input/labels/primes, Python, AIPerf launcher/runtime metadata and original read-only semantic references. `sched-plan-v1.json` contains the finite plan. No Go source or tests-only candidate patch is a dependency.

Original AIPerf0.13.0 argv and all four original legacy Mock argv were compared against the original run.py AST without importing it. C128/60s/120s grace,65536 request maximum,workers4/record-processors2,output128,four original primes,2s settle,GOMAXPROCS4,logging/diagnostics OFF are retained. Client must naturally exit0 with a complete export by260s; the old B0/M7 both did so. There is no after-export interrupt success shortcut. Global cap1200s includes cleanup; reserve30s,maximum4 arms,administrative1250 calls/arm,1s telemetry. An arm starts only with at least305s remaining; incomplete later arms stay NOT_RUN.

Each completed arm is cleaned and audited before another starts. Audit retains every raw row and its native/origin join, complete natural input prefix, full frozen payload, actual C128,128 work units,DONE,finish,actual backend,exactly one observed origin and the full-input Mock echo marker using the original prompt's first40 characters. Raw first nonempty-content TTFT versus native TTFT must differ by <=0.05ms using exact rational comparison. Wire TTFT nearest-rank P50/P99 use integer nanoseconds for the joint >=30%/P50<=freshRR gate. Work-unit TPOT,block interval,native TPOT and backend measured D/N remain separate, as do native export RPS,request receive-span RPS and N/60. Semantic ground truth and exact gateway Do instrumentation remain explicitly UNKNOWN/not established with original logs OFF.

Offline validation:10 pure Python/mock/AST tests PASS; historical B0 raw/native1566-row replay PASS after both final checks. This is an auditor regression, not a new performance run. Exact command/results and hashes are in `sched-offline-checks-v1.json`.

## Startup plan for coordinator review

1. Review `sched-controller-v1.patch`, `CHANGES-sched-v1.json`, bindings and plan. Leave all old versions, Q01 and R1 unchanged.
2. Issue a new ACTIVE ticket under R2/tickets: action `R2_SCHED_C128_QUALIFICATION`, round `R2-20261115`, sole controller `01a1d907-b2b5-7e43-8cdc-d985b0695553`, named owner, exclusive_host_window=true,max_wall_seconds=1200,sequence exactly `[RR1,a02,a01,RR2]`,complete bindings copied exactly from `sched-bindings-v1.json`,new output_root under D-audit/sched-runs. The validity interval must cover at least1200s at both startup checks; allow extra validation time.
3. Coordinator sets active-native-window.json to GRANTED/RUNNING/ACTIVE with exact ticket path/SHA,matching executor_thread,native_started=true,all_other_native_executors=PARKED,executor_ended absent/false. The runner only reads this shared lease; it never grants itself a window.
4. The named executor alone invokes the command below, with the business key temporarily loaded from the frozen original B0 config into process environment and restored in finally. Do not print the key or add flags. The runner redacts only argv metadata after passing the original argv to CreateProcess.

```powershell
& 'local-input/python.exe' -B `
  'workspace/routecache-scheduler-team-20261114-01\rounds\R2-20261115\members\D-audit\sched_qualification.py' `
  --execute --ticket '<new R2 ticket absolute path>' --ticket-sha256 '<root-reviewed ticket SHA256>' `
  --owner-thread '<ticket owner>' --output '<exact new ticket output_root>'
```

5. Read result.json,all arm receipts/audits/cleanup,signal-helper logs and raw artifacts. Coordinator returns the shared window only after owned cleanup evidence and ports are checked. A failed/forced/unknown run remains failed, preserves NOT_RUN arms and receives no retry or replacement under the same ticket.
