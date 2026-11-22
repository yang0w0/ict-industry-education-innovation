# Independent offline V4 corpus and output-format audit

Result: **PASS for the bounded, already exposed V4 corpus**. No corpus repair is needed for the 2,000 positives. This is not an independent V5 acceptance result.

The audit independently transcribed 60 complete prompt forms, then checked all 6,000 anchor/query strings against those forms using their typed inputs. No generator, generator audit/proof implementation, M8 implementation, HTTP service, Go command, embedding model, or LLM was used. Every word and repeated number in the task and its footer was retained. Arithmetic and exact Chinese response rendering were independently specified in `audit_offline.py`.

## Evidence

| Check | Result |
|---|---:|
| Fresh facts | 1,000; ten families × 100 |
| Native-training anchors | 3,000; canonical/training_1/training_2 exactly once per fact |
| Positive queries | 2,000; variants 0/1 exactly once per fact |
| Exposed NEW diagnostic queries | 1,000 |
| Full prompt forms checked | 60; 50 anchor/positive forms plus ten exposed NEW forms |
| Independent arithmetic and exact renderer checks | 7,000 fact/anchor/query records |
| Exact prompt-to-native matches | 3,000; one native point per anchor, all point IDs distinct |
| Native response checks | All 3,000 decoded full response JSON objects equal the corresponding anchor and seed-fixture response; content also equals the independent renderer |
| Native bank | 33,000 points; SHA-256 `4e39819099b892c60bd8bcb4ad1889afeea566550a9435530635d7d8d3a8847e` |
| Failures | 0 across 116,011 explicit checks |

For each positive, the complete typed input tuple, rule, target, units, predicate, output contract, single user message, request options and tenant/model scope match its fresh fact and all three corresponding native anchors. Positive stated ground truth references that same fact only and declares a hit permissible; this agrees with the independent bounded-template comparison. This conclusion uses complete task equivalence, not answer equality.

All 3,000 fresh native points have the expected SHA-256-prefix scope values for tenant `test-retrieval`, model `test-retrieval-opt`, revision `opt-r1`, and knowledge scope `opt-corpus-v1`; their semantic/context/content-type metadata also agrees. The supplied post-AIPerf fingerprint receipt is internally consistent: before and after both contain 33,000 points and fingerprint `d79991d69af85351ecce40822d06062a093a62960e0225cb546b7bac3280fa6b`. Its unchanged claim is receipt evidence; this offline audit did not independently interrogate a live Qdrant collection.

## Format and condition catalog

The machine-readable `format-catalog.json` contains every full form, exact contract and observed count. Every form has 100 rows. `native-correspondence.jsonl` records the 3,000 anchor/fact/native-point correspondences and response hashes.

| Family | Complete task and renderer requirements |
|---|---|
| unit_conversion | Centimeters to millimeters, ×10; exact label `换算结果为 N 毫米。` |
| rectangle_area | Rectangle area, length × width in cm; exact square-centimeter result label |
| rectangle_perimeter | Entire rectangle boundary, 2 × (length + width); centimeters and perimeter label |
| mixture_ratio | Blue/red volume ratio direction retained; red volume × blue-per-red ratio; blue-paint label and mL |
| inventory_replenishment | Target total minus existing stock; additional units in 件; every observed target exceeds stock |
| tiered_cost | Base fee includes the stated initial weight; only positive excess weight adds rate × excess; total fee in 元 |
| interval_membership | Allow iff low ≤ reading ≤ high, with inclusive endpoints; renderer repeats reading and both bounds and explicitly defines the negative-prefix branch |
| time_window | Start clock is on day 0; add elapsed minutes and preserve day carry; exact day-zero-relative output, 24-hour clock and two-digit HH:MM |
| conditional_negation | Allow iff account is not disabled AND quota ≥ threshold; three response branches, with disabled reason taking precedence; allow/insufficient branches copy quota and threshold |
| set_membership | Pass iff requested number belongs to the complete whitelist; renderer repeats requested number and the exact ordered displayed list, plus the negative-prefix branch |

`答复沿用以下格式` is therefore part of the full task contract. Its scalar labels/units distinguish targets; its interval/set clauses define two result branches; its conditional clause defines three branches and repeats condition values. Its time clause fixes day-zero and HH:MM rendering. Removing this footer is not justified by this audit.

Conditional positive bodies explicitly express sufficient and necessary conditions: `充要条件` or both “only when” and “when both hold, definitely allow.” Anchor bodies likewise use `当且仅当`, `必要且充分`, or both directions. Reducing these predicates to a merely necessary condition changes the task. There were no hidden body/footer conflicts in any of the 6,000 fully checked strings.

## Observed branch coverage

| Family | Fresh-fact coverage; each fact has three anchors and two positives |
|---|---|
| tiered_cost | 91 above included weight; 9 within included weight |
| interval_membership | 24 below; 27 at lower endpoint; 9 strictly inside; 20 at upper endpoint; 20 above |
| time_window | 32 finish on day 0; 60 on day 1; 8 on day 2 |
| conditional_negation | 44 allowed; 37 disabled; 19 active but insufficient quota |
| set_membership | 50 pass; 50 fail |
| inventory_replenishment | Minimum observed positive deficit: 19 |

## Answer equality is insufficient evidence

Within the 1,000 fresh facts alone, 51 exact-answer groups contain 154 distinct complete input signatures. Examples include area 18×50 and area 20×45, both rendering `面积为 900 平方厘米。`; all 37 disabled-account facts render the same disabled response despite different quotas/thresholds. Some distinct signatures, such as exchanged rectangle dimensions, can have a separate valid equivalence argument. This audit does not infer semantic equivalence or non-equivalence solely from signature or answer equality. Details are in `same-answer-different-facts.json`.

The exposed positive metadata lists multiple same-answer source intents for 500/2,000 positives. Independently, those same 500 expected answers occur at more than three native points, while the other 1,500 answers each occur at three. These are answer-byte collisions, not proofs of complete-task equivalence. All 2,000 positives' declared proven-equivalent source lists contain only their own audited fresh fact.

## Proven scope and unknowns

**Proven within these finite forms:** all 2,000 positives preserve the complete task and exact renderer of their 1,000 fresh facts; the corresponding 3,000 seed/native stored replies exactly satisfy those contracts. All 1,000 exposed NEW rows also match their complete forms and independent arithmetic/renderer; their inputs differ from the 1,000 fresh fact signatures, and their stated GT requires a miss.

**UNKNOWN / outside this audit:** whether every exposed NEW fact lacks equivalent facts among the earlier 30,000 points; general natural-language equivalence outside these fixed forms; safety of any implementation's parser, normalization or guard; cache retrieval/hit behavior, recall, latency, concurrent operation, live-bank state and real-model performance. Earlier 30,000 points were decoded to count answer multiplicities, not independently given a full task-semantic audit. No conclusion about those unknowns follows from identical output bytes.

V4 has already been used and inspected diagnostically. Neither its positive set nor its NEW set may be described as a future unseen/independent holdout. No future V5 reserve was opened or generated by this audit.

## Reproduction and integrity

Run `python -X utf8 audit_offline.py` from any directory using this script's absolute path. The script reads existing corpus/native-bank files and writes only this audit directory. Source and production data were not edited. All three input JSONL hashes matched before and after the audit; `counts.json` records those hashes and all check counts.

Next-step execution prompt (reviewable recommendation only; it does not authorize changes):

> Use `v5-format-audit/format-catalog.json` and `REPORT.md` as exposed V4 diagnostic evidence. Implement only complete, bounded task comparisons that preserve all input values, target, units, both directions of iff predicates, day-zero conventions and the complete output renderer. Return UNKNOWN on unmatched or conflicting text. Do not use answer equality as an equivalence proof or discard `答复沿用以下格式` globally. Verify source/tenant/model/revision/knowledge scope before reuse. Keep future V5 reserve unopened until the parser and acceptance protocol are frozen, then evaluate it once under the authorized protocol; retain wrong-hit/error counts and latency evidence.
