# Formal validation preflight (proposal only)
Owner local-input/formal_freeze; 2026-11-03. Only this new file is written.
No admission/load/build/test/corpus/reservation by this audit.
R3 short screen complete; formal pairs=0; holdout remains ungenerated.

## Current freeze
constraints-audit.json/formal_acceptance, admission.py/TARGETS, CURRENT.json
and REPORT.md require one candidate, pre-frozen holdout, >=3 independent D/O
pairs and >=600 measured seconds/arm. No executable formal holdout
manifest/N/600s schedule was found in those records.
round-002/screen/protocol.json has formal_acceptance=false, C1024/16workers,
65536/arm, NEW/REPEAT32768each. summary.json has business duration
D164.351800s/O158.953862s and request-start span D161.223284s/O155.809052s.
Process/export wall D214.610s/O224.766s cannot count toward600s.

Authority: ../extreme-load-20261101-084255-7e42/main/
user-time-scale-revision.txt:16-17,21-27,30-37: freeze selection before scores;
keep failures, stop after valid failure, never splice candidate results.
candidate-budget-interpretation-v2.json:75-101 retains old2+slot3/14640s.
load-ledger.jsonl last charge29612/86400s leaves56788s before hold,
42148s after hold. Nothing is released/re-reserved. Deadline2026-11-11
09:59:26+08; last new load2026-11-10 21:59:26+08.

## Native local capability: source inspection only
P=../aiperf-mock-c200-60s-20261103-002925-0bb14c/venv/Lib/site-packages/aiperf;
installed METADATA version0.13.0. No native CLI/package mutation was run.
- P/config/flags/cli_config.py:2100-2128: duration is a MAXIMUM, grace drains;
  :2211-2228 request-count is a maximum.
- P/timing/phase/stop_conditions.py:140-149,196-207,281-292: all send predicates
  must hold. Count OR duration reaching its bound stops issuance; N+600s
  does not enforce both minimums.
- P/dataset/dataset_samplers.py:46-63: sequential wraps indefinitely.
  Single pass needs explicit N=dataset length and complete final ID audit.
- P/config/phases.py:107-175;cli_config.py:2162-2192 support constant rate
  plus concurrency cap. This changes closed-loop immediate dispatch and
  is not substituted for the C1024 protocol.
SHA256 stop_conditions.py:
8a06632f9b532d3f96e47e148a9b185e88a9ef8fde6fd9124b4e4038da5f0538

## Pre-score holdout proposal (not generated/frozen)
Proposed N=262144/arm, NEW=REPEAT=131072, three disjoint repetition files.
N is chosen now as fourfold screen expansion, not from R3 scores. Duration
and resource feasibility are unproved. Never resize N after a formal score.

Before any formal business scoring an independent owner must:
1. Seal generator SHA, normalization/serialization version, vocabulary,
   labels/oracles, exclusion-source hashes and seed202611031601; then generate
   offline once, validate and seal ordered prompt/payload hashes/file SHA.
   This document is not a text-hash freeze.
2. NEW: retain four arithmetic families/distribution/output requirements.
   Use disjoint numeric index ranges starting32768 across repetitions; check
   normalized prompts, numeric facts and expected answers against screen and
   other holdouts. Mock is not asserted to answer the arithmetic correctly.
3. REPEAT: same four prime intents,32768/intent/repetition, unchanged meaning
   and output requirements. Independently author natural grammar:
   16prefixes x16contexts x32core phrasings x16suffixes =131072raw/intent;
   three files need98304 accepted unique/intent. No nonce/UUID/prompt IDs,
   padding, new facts or changed answer format. Existing grammar is exhausted
   at8x8x16x8=8192/intent; increasing workload.py/PAIRS alone is invalid.
4. Normalize NFKC/whitespace/case as existing workload. Exclude overlaps with
   primes, screen/pilots, regression/adversarial/observed tuning examples and
   other files. Retain rejection counts. Independently review grammar
   productions/compositions; never filter by candidate scores/hits/parser
   compatibility. Insufficient natural combinations fails generation.
5. Hash-sort tuples using fixed seed, lexical ties; first98304/intent split
   into three32768 blocks without replacement. Runtime order remains fixed
   NEW then REPEAT, intent cycling, one unique single-turn session_id/row.
   No shuffle/loop/random_pool. Payload DeepSeek33BV3,temperature0,
   max_tokens512,stream=true. D/O read identical frozen bytes.

## Fixed count AND duration
Keep native closed-loop C1024/16workers/sequential/no-fixed-schedule,
--request-count262144; no benchmark-duration, rate or ramp. Preserve full
native raw exports/HTTP trace/metrics and identical storage shim. Each serial
arm gets independent fresh cache/backend state, same four primes,
Mock/seed/config/resources and exact candidate. Predeclare D/O,O/D,D/O order.

All262144 unique IDs/payloads complete exactly once/arm. Score the full
population including startup; no common-prefix, tail trimming or selected
600s slice. Each arm independently requires business span>=600s AND
last-request-start minus first-request-start>=600s, continuous native
dispatch/response coverage and no controller pause. Report both spans and
drain/export separately. Idle waiting or a long final drain cannot pad600s.

No fast-arm early stop, extending N, cycling NEW, extra primes, restarted
windows or unequal D/O counts. Keep900s outer/120s request timeout and resource
early stops. Short/incomplete/stopped arms cannot pass; preserve charges and
evidence. A valid failure ends further formal pairs for that candidate.

N alone cannot guarantee600s for an unknown candidate. N262144 requires
issuance average<=262143/600=436.905req/s for600s start span. Fourfold R2
start spans644.893s/623.236s assume unchanged trajectories; faster O reuse
can violate600s. Before activation require a conservative candidate-independent
lower duration bound; otherwise600s remains unproved and DO NOT admit.
Consulted data supplies no such bound. Unadmitted large load cannot establish
whether duration and resource constraints intersect.

## Resource/semantic intersection: UNKNOWN
collector-resource-model-v2.json's625MiB forecast applies only to65536:
native JSONL142MiB,Qdrant160MiB,audit112MiB,finish64MiB. Scaling just JSONL
fourfold gives568+160+112+64=904MiB before logs/merge/mmap/observer. This is
a rejected illustrative extrapolation, not a measured formal size or bound.
Short-window observed bytes cannot admit a larger holdout. Natural REPEAT
capacity,600s duration and evidence capacity must be proved together.

Preflight must forecast complete native/raw/trace byte-preserving storage,
merge overlap,corpus/labels,dependencies,Qdrant,temp copies and112MiB audit+
64MiB finish for N/full action. Each continuous arm stays below768MiB early/
1GiB hard; splitting/relabeling chunks cannot evade the gate. Global
physical-file-dedup inventory uses max(logical,allocated)+full next-action
forecast below24GiB early/32GiB hard; holdout/archives/evidence all count.
No new inventory was run. Keep8GiB prestart RAM,7GiB live+512MiB next-action
reserve and32GiB free disk reserve. Six900s+10 arms charge5460s; this grants
no activation/reservation and does not prove every selected scenario fits14640s.

## Long stability / memory
Original competition-problem-07-maas-smart-routing-and-multilevel-cache.pdf
page7 specifies50/50 continuous10min; page8 defines direct backend baseline.
Read-only text extraction across8pages found no extra numeric memory-growth,
leak-slope or longer-duration criterion. Consulted time-scale and
cl10/protocol.json:100-120,152-166 provide600s/resource floors.
Extra long-stability memory duration/slope threshold: NOT FOUND; NOT MEASURED.
Do not invent one or call short screens long stability. Admitted600s arms
retain timestamped available-RAM/RSS by role and resource-stop evidence,
disclosing gaps/scope. Floor compliance does not establish leak freedom.

Next: seal generator/vocabulary/selection; prove duration/resource feasibility
offline before large generation. Formal admission remains absent.
