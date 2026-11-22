# C32 600s AIPerf sealed-window reporting

Run from repository experiment tree with the retained Python environment, only after the arm is terminal and owned processes have exited.

```powershell
python -B report.py --campaign 'workspace/routecache-opt-20261103-01a19fb2/l32ab' --arm 1
python -B report.py --campaign 'workspace/routecache-opt-20261103-01a19fb2/l32ab' --arm 2
```

Use `--all` only after all arms registered in the fresh plan are closed. Output defaults to `reporting/results`; raw artifacts are read-only. No AIPerf launch, DNS/network calls, credential use, ledger or original artifact mutation. Each report JSON/text has a 4 MiB ceiling; native JSON/CSV and per-request traces remain indexed at their original paths and are not copied. A failed/incomplete gate can never pass. The actual ten-minute transcript cannot be established by a configured timeout or a launch line.

D = native single AIPerf client at total C32 using per-request round robin directly across two Mock URLs. Verify distinct native peer ports and raw client UUID to per-node Mock stages; there is no gateway Do metric or gateway-relative CPU comparison for D.
G = same dataset, two Mock settings, DG22 with parser P and full cache; trace response x-request-id is joined to gateway logs and Mock origin stage records. Correct HITs require the historical synthetic replay verifier, zero origin work, eligible semantic scope/TTL and matched content. Errors or uncertain source provenance stay non-passing. MERGED is distinct from HIT. Prime work is separately counted; exact remote lifetime remains outside this measurement.

Official TTFT = AIPerf time_to_first_token (native aggregation), RPS = AIPerf request_throughput; TPOT = arithmetic request-level mean of (last visible content - first visible content)/(declared completion Mock work units - 1), including valid single-frame HIT work at zero. Reports also retain native aggregate TTFT percentiles, full-request counts, work/s, NEW/REPEAT/HIT/MISS groups, node origin costs, observed client topology and minute bins. Minute bins use actual issuance credit timestamps and do not replace full-window data. Guard submissions do not imply accepted observations. Frame-level statistics and native effective_concurrency use different boundaries from the marker witness for actual peak.

D1/G2 is one pair and permits measured relative improvements only. Baseline-stability and replicated threshold checks require a completed independent mirrored G3/D4 pair; do not substitute old C30, B24 or an unexecuted mirror. A four-arm pass remains fixed-Mock evidence.
