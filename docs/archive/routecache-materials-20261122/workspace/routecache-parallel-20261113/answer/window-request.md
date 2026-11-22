# Answer closure engineering window

- Owner: 01a1d356-90d7-7372-b6f4-9f0db82ef61d; private `source/`, no shared source writes.
- Request: 3–5 minutes for serial Go baseline/candidate tests and a bounded build. No benchmark or external gateway/Qdrant/model services. httptest servers use ephemeral loopback ports and close in test cleanup.
- Baseline: v7-functional-gate-repro-02 source.zip SHA256 `3abed1fb949873c15c65d8723bb68ab4a32b4589538a53fee2d79bfc4706f8f3`.
- Entry: `python -B run_validation.py --phase baseline` then candidate phase after confirmed minimal repair. Runner/logs remain under this directory.
- Cases: historical non-answer admission and rewritten L3 hit, real origin/gateway HTTP and SSE, malformed/error/missing finish/missing DONE/length/tool/role/index/multiple choice/duplicate fields, contract/value/unit negatives, legitimate source and repeat regression; cancellation and singleflight cases added before final pass.
- Classification: development functional/engineering short test only. No formal D/G latency/TPOT claim, no independent blind set.
- Start requires explicit coordinated message and read-only verification of both owning performance-window.json states and live relevant processes. No authority inferred from ETA or RELEASED alone.
- Own `performance-window.json` records exact commands, PID/time, completion and process closure. No changes to either owning window file.
