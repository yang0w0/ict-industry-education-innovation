# M8 v9 frozen handoff

v8 remains retained: source-v8, patch, candidate receipt, binary and logs were not overwritten. Independent v8 review rejected 1/59 contextual-fallback case; an unsafe HIT was not demonstrated. Root completed v8 module/structure checks with stable source hashes before authorizing v9 changes. `plan-v9.json` records this sequence.

v9 changes only the context-introduction guard, corresponding narrow tests and the cache interface change record. General references such as 上述/前述/以上/先前 and 根据/依据/引用/参考/参照/结合 conservatively retain original quantifiers. The generic-ending whitelist and all fact/row/relation/alias behavior remain as in v8. This finite context vocabulary is still subject to independent adversarial review; no exhaustive contextual-safety claim is made.

- `candidate-v9.json` SHA256: `f40bd932aee8fd89763de8fdec274a426a0cdbf46d4614ceaca61a9b7a84d23d`.
- `gateway-cgo0-v9.exe` SHA256: `da03f402b9a7bd0d93f152555c99129f66651c5a22102a880f0af0a5d7f92b4b`.
- `m8-patch-v9.diff` SHA256: `59ad55fcc1d98c193d020aa86f0b95e4836f3b132e4e166267973f7569c4006c`.
- Patch is cumulative relative to parent v7; chain is v4 + v7 + v9. Rejected v8 is historical evidence, not a required patch layer.
- Twelve frozen source hashes are in `m8-change-v9.json` and `candidate-v9.json`; exact snapshots are in `source-v9/`.
- Build exit0 with go1.27, CGO_ENABLED=0, GOMAXPROCS=4 and task-owned GOTMPDIR. git diff --check passed.

`narrow-v9.jsonl` passed, including the contextual rejection and three independent reference variants. It also reran all32768 frozen REPEAT parsing: S1/S2/S3/S4 Stage1 + full-slots + final-target compatibility remains 5760/7200/960/4800 versus v7 4608/5760/768/3840. Total difference remains3744, strictly parse-only and not HIT/performance. The identity/nonquantifier/keywords/actual-model-input chain remains `d93452a562bdb2dc19bd5c84c79ab291139b64b39d72b4a7d188c9587e3bae11`. See `parse-coverage-v9.json` and `parse-coverage-comparison-v9.json`.

Two observed S3 no-key questions still fail final target mismatch because true once is absent. Query/profile quantifier metadata and corresponding Stage1 postings intentionally change for recognized generic endings, requiring rebuilt L3 state. Raw text/answers, record identity, nonquantifier slots and actual model-input preservation retain the v8 evidence limits and source paths.

No v9 full module/structure check or real load was run by this owner. Source is frozen pending independent review of the original59 plus expanded context cases. Further failure must be retained; do not change expected cases or expand blacklist entries merely to pass the measured workload.
