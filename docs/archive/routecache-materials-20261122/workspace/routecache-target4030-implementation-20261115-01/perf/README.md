# Focused fixed-Mock preparation

Only the root operator runs `run --execute`. Preparation, import and `plan` start no Go command, service or workload. Old evidence is read-only, including Python bytecode suppression.

The original `Arm.execute`, priming, 60-second native AIPerf command, payload/output/source auditing and cleanup are reused. The sole runner-source patch replaces its fixed reranker `16/16/16/4096` assertion with the frozen runtime profile and **256 context tokens per slot**. This script does not call the old 72-window main, report or verifier.

1. `cache-recheck`: C32 ISO_CACHE and C128 FULL_CACHE, each **4 adjacent pairs**, ABBA then BAAB; 16 windows total. Flags remain explicitly OFF. This measures the current engineering changes; it does not claim that disabled cost controls were tuned.
2. `threads`: CPU threads and batch threads **8, 12, 16**, always 16 slots and 4096 total context; 6 single windows across the two cells. The 16-thread anchor is retained. Screening is descriptive and cannot establish stable gain.
3. `slots`: explicitly selected thread budget, **4, 8, 16** slots and 1024/2048/4096 total context; 6 single windows. Model, candidate count, all gateway query/vector limits and per-slot context stay fixed.
4. `features`: only one of `canonical` or `coalesce` per named campaign; both cache arms ON, A flags OFF, B only the selected flag ON. Each cell has 4 pairs. Prepare only until root authorizes this stage.

Every stage has a separate immutable manifest, input/tool/candidate hashes, full semantic flag values, runtime/config hashes, protocol, raw run folders, quality ledger and phase timings. Any failure stops the campaign and preserves evidence; no partial resume, overwrite or silent retry exists. Use a new name with `--supersedes` after inspecting failure. `choose` records an explicit manual selection and does not start another stage.

Run commands from this folder. Replace `<new-gateway>` and `<new-source-receipt>` with root's newly built binary and build/source receipt after its checks finish.

```powershell
python screen.py plan --stage cache-recheck
python screen.py prepare --stage cache-recheck --name cache-recheck-01 --gateway <new-gateway> --source-receipt <new-source-receipt>
python screen.py run --name cache-recheck-01 --execute

python screen.py prepare --stage threads --name threads-01 --gateway <new-gateway> --source-receipt <new-source-receipt>
python screen.py run --name threads-01 --execute
python screen.py choose --name threads-01 --value 12 --reason "Root decision after P99, origin TPOT, RPS and quality review"

python screen.py prepare --stage slots --name slots-01 --gateway <new-gateway> --source-receipt <new-source-receipt> --selection campaigns/threads-01/manual-selection.json
python screen.py run --name slots-01 --execute
python screen.py choose --name slots-01 --value 8 --reason "Root decision after screen ledger review"

# Features remain PREPARED only; these are two separate experiments.
python screen.py prepare --stage features --feature canonical --name canonical-01 --gateway <new-gateway> --source-receipt <new-source-receipt> --selection campaigns/slots-01/manual-selection.json
python screen.py prepare --stage features --feature coalesce --name coalesce-01 --gateway <new-gateway> --source-receipt <new-source-receipt> --selection campaigns/slots-01/manual-selection.json
```

The example selection values 12/8 are placeholders, **not recommendations or observed winners**. The script never chooses them automatically.

`ledger.json` reports each window and pooled cell/arm nearest-rank P99/P95/P55, all-request TPOT including replay zeros, origin TPOT, native RPS, correct denominators, quality and resource counters. Four-pair comparisons call the original paired calculation (nominal t95, df3, unadjusted). `phase-times.csv` retains startup, warmup, dispatch/client, drain, teardown and analysis timing fields. Source/model/Mock inference and independent semantic correctness remain separate; these runs do not certify the final 40%/30% target or real-model speed.
