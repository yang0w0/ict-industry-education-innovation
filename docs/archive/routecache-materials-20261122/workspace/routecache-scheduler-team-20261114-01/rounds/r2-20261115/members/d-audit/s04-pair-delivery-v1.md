# S04 initial cold pair

Implementation only,new native ticket required. Exactly RR→service_curve,one fresh initial pair;not stable3pair/both-orders,FINAL,GPU or semantic acceptance. Both arms use private gateway242a8a and original Mock28ea;no old Q03/Q04/S03 control/model state is reused.

`s04_pair.py` is the small SCHEDv3 fork shown in `s04-vs-s03.diff`. Both arms keep original WARN/accessOFF/decisionOFF config and all original workload/CPU/AIPerf settings:complete frozen input/labels,4original primes,2s settle,128work units,C128,60s dispatch,120s grace,client cap260s. Each arm starts fresh owned Mock/gateway/AIPerf processes and ends its Job before the next. All4 Mock have both existing diagnostic-timings/stage-timing-header flags ON in both arms. Candidate config only changes original strategy to service_curve;no weight/variable scan.

`s04_audit.py` keeps v2 raw-monotonic C128/full-prefix/echo/nativeTTFT<=.05ms/nearest-rank integer-ns joint gates. The minimal ON-mode delta requires one valid measured Mock diagnostic128,stage header and matching origin D/N. Work-unit TPOT,block intervals,native metrics and epoch diagnostics remain separate. Every startup/tail/error row stays;any business/provenance/export/owned cleanup failure stops later arms and never retries. Any force disqualifies.

Original global cap1200s and30s cleanup reserve are retained;only2arms are permitted. Performance comparison is only this new RR versus this candidate:unrounded P99 improvement>=30% AND P50<=freshRR. Legacy differences may be reported as context,never used as paired baseline.

4 small pure/mock tests PASS:ON target/units/missing diagnostic rejection,actual start order and4ON primes without extra calls,unchanged original argv/environment/exact gates,and first-failure stopping the second arm.22actual bindings verified. No native/HTTP/Go/new benchmark or heavy replay performed in preparation.

New ticket action `R2_S04_C128_PAIR`,sequence `[RR,service_curve]`,max_wall_seconds1200,exact22bindings,new output under D-audit/s04-runs,full1200s coverage at both checks and matching exclusive lease are required. Entry:`s04_pair.py --execute --ticket <newpath> --ticket-sha256 <reviewedSHA> --owner-thread <owner> --output <exactnewpath>`,using the same temporary business key/finally restoration. No execution authority is created by this delivery.
