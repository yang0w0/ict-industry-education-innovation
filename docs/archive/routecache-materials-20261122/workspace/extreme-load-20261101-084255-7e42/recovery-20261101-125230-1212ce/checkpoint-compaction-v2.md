# Recovery checkpoint v2

Goal is active, not complete. Deadline 2026-11-11 09:59:26+08; existing 216/228h and all protocol gates remain unchanged.

Ledger SHA-256: execution 8418f0a5cd45fe4cdeb9dce2e8a2a6600f158e42ae0b55c3adc319e963eb9805; load-time 3c054c63b0b143e0de08ca6d9931f212c9a23a9420032235dbe06b645282aa18. 21/144 arms closed or reused including failures; conservatively billed 4380/86400s, original planned reservation 86370s, diagnostic transfer/charge 0. cov-05 D complete, O remains UNKNOWN/not admitted/not executed.

Candidate 1 formal low-load comparison was a valid joint failure (TTFT -10.15%, NEW +31.57%); keep failures and plan denominator. cov-05 O60 true plan must be frozen through approved entry only. O600 native derived ledger analysis, target growth models, slot/semantic ID fixtures and C review are in this directory. Target resource upper bound remains unproved; 8MiB per-decoded-entity gate cannot be bypassed.

Candidate 2 proposal is isolated Go overlay, not frozen/admitted or a performance result. Unit and existing pure-cache regressions passed; separate stale-vector fixture passed under its stated fake-store conditions. Original race attempt failed before tests with 0xc0000139; no race conclusion. Repo production files unmodified by this work.

Isolated WinLibs archive verified db014a73b71907c6c778fd1c938056cddcae9023f89f8dfff7783d9e45baf975. First extraction failed because tar -T - tried to open a file named dash: race-toolchain-extraction-v1.json sha 04fdc2ce97950e00430f21489c5e84f3fc7f9670089ba5eb7e8e6b538a525c35; 0 files extracted, ledger unchanged. No extraction process running at checkpoint. Preserve failed target and receipt. Next generate an actual list file from audited race-toolchain-members-v1.json and extract into a new separately whitelisted directory, verify all paths/sizes and resources, then run isolated modern-compiler race smoke and, only if successful, relevant overlay race tests serially. Root owns all heavy operations.

Do not reset, clean, commit, push, change protocol, or run an unadmitted workload. Root plus A input/model, B mechanism/test design, C independent review. After each result continue the highest-value authorized work; a phase report is not completion.
