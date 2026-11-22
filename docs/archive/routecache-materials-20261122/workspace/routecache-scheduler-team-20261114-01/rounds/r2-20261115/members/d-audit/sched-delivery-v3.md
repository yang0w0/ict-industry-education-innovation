# SCHED v3

Offline only; new S03 ticket and complete fresh RR1→a02→a01→RR2 are required. S01/S02 remain FAILED and no previous RR is reused.

Only two behavior corrections: each Mock must start and pass its own health200 before the next Mock; all4 pass before gateway start/healthz and the original4primes/2s settle. Failed HTTP responses save actual status,safe response headers,bounded raw bytes as base64,arm/path/total ordinal/prime ordinal before throwing. No request Authorization is saved. Overbound/incomplete bodies are explicit failures. S02's missing HTTP body remains UNKNOWN.

Auditor v2 is unchanged. All business argv,profile,flags,inputs,primes,1200s bound,client behavior,hard gates and owned-handle cleanup are unchanged. No prime retry or extra business probe.

Validation:4 pure mocked tests PASS:actual arm startup event order,502 capture with exactly one business call,overbound failure,AST equality of all other methods/argv and unchanged v2 auditor SHA. All21 bindings verified.

Startup uses `sched_qualification_v3.py`, the complete `sched-bindings-v3.json`, a new S03 ACTIVE ticket and matching exclusive shared lease under the existing SCHED startup procedure. This delivery itself grants no native/HTTP/Go execution.
