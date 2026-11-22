# M8 necessary-condition early rejection

Frozen 2026-11-04. This is an engineering candidate, not a measured end-to-end improvement. No production pressure, service startup, Mock edit, commit, or push was performed by this owner.

The previous check skipped scoring only when all candidates had low semantic probability or all candidates had incompatible targets. It missed a mixed pool where each candidate violated at least one of these necessary hit conditions. It also ran before the existing semantic top-k selection, so an otherwise viable candidate that the original budget would discard could unnecessarily prevent rejection.

The new check uses the unchanged top-k batch. If any candidate might pass both necessary local gates, the entire original batch still receives scoring, including ineligible competitors. It never removes an individual competing answer. If no candidate can pass, it returns a local MISS with unmeasured Score/Margin zero and skips final foreground scoring. The previous all-low-score reason stays low_score; other necessary target failures use existing target_mismatch. Prediction uses the same condition only to suppress optional work; real retrieval remains authoritative.

Observer-only provenance reuses rerank.mode. mixed_veto means the full original pool had a mixed proof but neither former uniform proof. shortlist_veto means the full pool had a possibly eligible candidate but the unchanged top-k batch did not. Existing uniform early rejections retain empty mode. Neither tag proves absence of previously launched speculative work. Existing lookup defers still cancel speculation and release the workflow; actual dependency slots retain their original work lifetime. Unknown Caller/Work/GateWait/SharedWait/RPC facts stay null. M11's documented whole-snapshot passthrough already supports these M8 enum values.

Changed files and before/current hashes are in source-hashes.json; before files preserve inherited dirty work. early-reject.patch is the exact increment against those before files, SHA-256 df5e1af75e1587859275bc97da73db8e3e3e221db7f6c0bc70142efacc56fd2f.

Validation (CGO_ENABLED=0, GOMAXPROCS=4, Go 1.27.1):

- targeted-tests.log: original single-cause vetoes, mixed and shortlist HTTP fixtures, potentially viable candidates, and low-score competing answers PASS.
- module-tests.log: cache module before provenance extension PASS, 34.979s.
- targeted-observer-tests.log: mechanism and observer off/on, null facts, existing cancellation/sharing/slot lifetime tests PASS, 0.077s.
- module-observer-tests.log: final complete cache module PASS, 34.742s.
- git diff --check for the four changed paths PASS.

New fixtures use a real loopback HTTP dependency with a controlled store, require one actual search and zero reranker calls, in enforce and shadow modes with observer both off and on. This verifies the mechanism, not BGE quality or production latency. Existing low-score-competitor regression verifies competitors remain present and can force low_margin.

Production coverage remains unmeasured. The previous 20-tail cohort has 19 low_margin and one target_mismatch, but its scalar evidence lacks actual candidate batches/scores. Terminal low_margin does not prove a pre-scoring necessary-condition failure, and new mode coverage needs a fresh separately admitted diagnostic. An honest zero-coverage diagnostic should stop this mechanism's performance investment.

Further analysis: before scoring, each candidate's unknown reranker probability may range from zero to one. Semantic upper bounds alone generally cannot prove low_margin, because a hypothetical winner may receive one and every competing answer zero. Equal input text also does not provide a documented promise of equal per-index returned scores. Existing completed rerank memo already binds the actual query, model/service identity, ordered document batch, and seven fences. It can reuse exact computed scores while still allowing fresh retrieval/decision. Broadening a rejected-decision memo across paraphrases or changed candidate pools lacks the needed equivalence proof. Exact-question negative caching already exists and is conservatively invalidated on any successful write; no extra rejection cache or unsupported cross-input scoring assumption was added.
