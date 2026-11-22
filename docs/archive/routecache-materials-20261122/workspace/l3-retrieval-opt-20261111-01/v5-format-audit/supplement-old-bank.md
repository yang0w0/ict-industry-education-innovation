# Exposed V4 NEW versus original 10,000 facts

**Result: 0 true complete-task equivalences; all 1,000 exposed NEW rows have a proven role-bound input mismatch against every original same-family fact. There are 0 unresolved same-input candidates.** This supplement resolves the specific original-bank overlap question left UNKNOWN in `REPORT.md`; it does not change raw queries, labels or the original report.

The criterion preserves the complete task: input roles and values, mathematical target, units, complete decision rule, and output contract. Equal computed answers, equal decisions, equal normalized/raw hashes, or interchangeable response bytes were not accepted as task-equivalence proofs.

## Independent evidence

- Read 10,000 original canonical facts and 30,000 expanded stored-question fixtures.
- Independently transcribed all 30 old full-text forms and verified every old canonical/expanded prompt against its typed inputs, including every role, target, unit and format instruction. Each old fact has exactly one instance of each of its three forms. No metadata/text mismatch was found.
- Checked numeric/renderer consistency of all 40,000 old records. This is label consistency only for the old conditional family; its missing sufficient condition is not supplied by generated answers.
- Matched all 30,000 old expanded questions uniquely to 30,000 distinct native points in the frozen 33,000-point bank. Every decoded native full response exactly matches its corresponding fixture response. Thus the compared original facts correspond to actual stored replies.
- Completed 402,015 explicit checks with zero failures. Native bank SHA-256 remains `4e39819099b892c60bd8bcb4ad1889afeea566550a9435530635d7d8d3a8847e`.

## Role-bound exclusion proof

Each row is excluded by at least one complete-task input role, after verifying that role in the complete text and preserving its unit. These are input-domain comparisons, not comparisons of answer values.

| Family | Preserved separating role | Original 1,000 facts | Exposed 100 NEW rows |
|---|---|---:|---:|
| unit_conversion | Original length in centimeters | 2–1,001 | 3,001–3,694 |
| rectangle_area | Largest input dimension, centimeters | 5–41 | 110–209 |
| rectangle_perimeter | Largest input dimension, centimeters | 5–41 | 110–209 |
| mixture_ratio | Red-paint volume, milliliters | 10–1,009 | 1,500–1,797 |
| inventory_replenishment | Existing stock, 件 | 20–116 | 700–1,789 |
| tiered_cost | Base tariff, 元 | 5–21 | 50–80 |
| interval_membership | Lower bound of the complete closed interval | 2–1,001 | 2,000–3,881 |
| time_window | Elapsed duration, minutes | 30–150 | 2,500–3,589 |
| conditional_negation | Minimum quota in the permission predicate | 10–1,009 | 2,000–2,891 |
| set_membership | Requested count | 5–4,001 | 6,503–7,788 |

For rectangles, comparing the largest dimension also rules out a false exclusion caused merely by exchanging length and width. Both old dimensions are at most 41 cm; every NEW rectangle has a dimension at least 110 cm. For sets, changing allow-list order cannot erase the requested-count mismatch. Time output normalization cannot erase the elapsed-duration mismatch. Tariff calculations that happen to give the same fee do not make different complete tariff rules and input roles equal.

Different families have different requested operations/targets, predicates or required response content: area versus perimeter, conversion versus geometry, blue volume versus stock deficit, scalar fee versus decisions, interval bounds versus whitelist versus account/quota conditions. Cross-family answer collisions therefore provide no missing complete-task equivalence candidate.

The per-query proof file `supplement-old-bank-new-proof.jsonl` records all 1,000 separating roles, the NEW value, and the maximum original value. `supplement-old-bank.json` records checks, ranges, hashes and limitations; `supplement-old-format-catalog.json` preserves all old full prompt forms.

## Output-contract and logical limits

Old prompts generally specify the requested quantity and unit, or ask for a decision together with bounds, set or explanation. They generally do **not** impose the exact finite renderer required by the V4 NEW footers. Those complete old instructions were retained and verified; they were not replaced with a scalar answer or silently declared equivalent to the newer format. No same-input candidate survived the role-bound exclusion, so this run did not need to decide whether a less restrictive old output contract permits a particular new exact renderer.

In particular, the old conditional forms state necessary conditions (`只有…才`, `必须`, `须`) and do not explicitly state the sufficient direction. Their generated “allowed” answers do not prove an iff rule. Logical sufficiency of those old conditional prompts remains **UNKNOWN**. It does not create a same-input source for the exposed NEW rows: both their quota-threshold domain and available-quota domain are disjoint. All old accounts are marked active; the NEW set also contains disabled accounts.

This finding does not certify arbitrary natural-language equivalence, equivalence based only on the final numeric result, or the safety of a runtime parser. It applies to these fully inspected fixed forms under the required complete-input criterion. No future V5 reserve was read or generated.

## Consequence for regression and future generation

For these 1,000 exposed V4 NEW rows, a HIT cannot be excused as reuse of a proven equivalent original 10,000 fact under the complete-task criterion. This supplement also relies on the original audit's independent exclusion of the 1,000 newly added V4 facts. A HIT may return identical answer bytes and still lack a proven equivalent source; preserve that distinction when classifying diagnostics.

Copy-ready next-step prompt (recommendation only; it does not authorize execution):

> Use the independent V4 audit and old-bank supplement as exposed diagnostic evidence. For any future V5 reserve, establish semantic non-equivalence against all 11,000 complete stored facts before freezing it: preserve every role-bound input, target, unit, full predicate and renderer; account for valid reordering such as rectangle dimension exchange; do not use answer equality or custom normalization alone. For any genuine complete-task match, classify it as known-positive or exclude it from NEW. Mark unproved output-contract or predicate equivalence UNKNOWN and retain it separately. Keep the reserve inaccessible to implementation work until the source and one-shot acceptance protocol are frozen.

Reproduce with `python -X utf8 audit_old_bank_supplement.py` using its absolute path. The original canonical, expanded and exposed-query files had identical hashes before and after the run. Only this audit directory was written; no source, labels or corpus data were changed, and no HTTP, Go, embedding/model or M8 implementation calls were made.
