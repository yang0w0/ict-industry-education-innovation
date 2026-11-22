# Q04 new defaults/TTL candidate qualification

Implementation only,no native grant. New candidate gateway SHA242a8a2205a62836718ca3f6e494b175acaf675d1f66e2e75709d91e50e75167 comes from controller-integration/defaults-ttl-01/run/gateway.exe. Public9e0,baseline and Q03 evidence/pins remain unchanged.

Q04 keeps original prefix40/C8/output128,32+8,no primes/warmup,diagnostic config and both Mock timing flags ON,120s including cleanup. Parser/wire target/owned cleanup/start order remain reused. The only extra observation reads the existing three full-cell snapshot descriptions and checks TTL60000ms/slope.08/tie.02. Missing/zero/different values remain HOLD. This does not test runtime expiry behavior or require every cell ready.

`q04-vs-q03.diff` contains the small code delta. `q04-functional-plan-v1.json` explicitly preserves R2-06 workload/evidence rules while applying the controller's new-runtime override for M12 default seeding plus M7 TTL repair; it binds the actual new executable. `q04-functional-bindings-v1.json` has15 exact bindings with no placeholder gateway.

9 small pure/mock tests PASS:the original6 functional flow/endpoint/40-prefix tests plus expected default parsing,old-zero/missing-source HOLD,and default mode with no native/HTTP. All15 hashes verified. No Go/native/HTTP performed by D in this preparation.

New ticket action remains `R2_A03_SERVICE_CURVE_FUNCTIONAL`,max120s,complete15bindings,owner/exclusive matching lease,full120s covered at both checks. **New output must be under D-audit/q04-functional-runs.** Execute `q04_functional.py --execute --ticket <newQ04path> --ticket-sha256 <reviewedSHA> --owner-thread <owner> --output <exactnewpath>` with the existing temporary business key/finally restoration. Do not execute until the coordinator issues the ticket.

Only after Q04's actual default and source evidence is reviewed may a new-binary RR/service_curve C128 finite pair be prepared. Both arms must cold-start with the same Mock timing flags ON and use fresh paired controls;30%P99/P50 gates stay unchanged. No C128 runner/plan or performance claim is delivered here.
