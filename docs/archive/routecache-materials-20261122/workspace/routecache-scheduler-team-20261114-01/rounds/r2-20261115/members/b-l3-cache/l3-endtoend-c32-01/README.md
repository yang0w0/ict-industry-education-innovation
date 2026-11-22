# Full M8 C32 pair — private bounded runner

Only offline implementation is authorized. No model/HTTP/AIPerf/Go has been run here. C128 is outside this runner.

`bounded_c32.py` runs exactly P0 batch4 then P1 batch8 with the original full M8 serial RR/AIPerf recipe and a fresh independent four-point store per arm. It imports sealed04 ownership/identity/C0 helpers and the byte-unchanged original C32 analyzer; it never calls the old runner's PID cleanup. `config-diff.json` and the two identical gateway drafts expose every existing-field endpoint/path change.

Offline checks:

```powershell
python -B -m unittest -v test_e2e.py
```

After root review only, use a new ACTIVE `R2_L3_ENDTOEND_C32_PAIR` ticket with this bindings SHA, R2-11 contract SHA, exact owner, fresh member native-runs output, `data_roots` exactly `workspace/r2lc320` and `workspace/r2lc321`, max720s and a matching RUNNING lease. Both physical roots must be absent. They and every failure artifact are retained.

```powershell
python -B bounded_c32.py --execute --ticket <NEW_TICKET> --owner-thread <OWNER_ID> --bindings bindings.json
```

All original AIPerf timeouts/workload/quality gates remain; outer360s per arm and720s per pair stop on failure. No replacement arm, retry, production/default change or acceptance claim. Any nonzero/force/leak or wire/model/quality UNKNOWN invalidates the pair. Raw/native/HTTP traces, all rows/tails, node/RPC/CPU snapshots and original-handle receipts stay under the ticket output. A completed single C32 pair cannot establish stable C128 performance, real GPU results, or semantic GT.
