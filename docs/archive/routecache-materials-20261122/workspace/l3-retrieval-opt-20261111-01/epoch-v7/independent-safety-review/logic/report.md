# V7 independent logic review

Status: no outstanding proved safety blocker in the reviewed bounded logic grammar. Final overlay passed (6 top-level tests, package 0.138s, exit 0). Production files were not modified; all six bound production/test hashes were unchanged across both runs.

The reviewer authored the mathematical domain and did not author the reviewed logic domain. Tests call the actual full body-plus-renderer proof entry, with separate new-AST controls, rather than accepting a role map assembled by the test.

Reviewed boundaries:

- Account authorization requires explicit IFF or proved forward and converse implications. Necessary-only and sufficient-only rules, a persuasive “complete/double-direction” header without the converse, and missing actual state stay rejected. The renderer cannot supply the missing actual state or threshold.
- Set acceptance needs an extensional allowed-domain definition or both inside/outside branches. A bare complete list, a partial list, only an inside branch, a necessary-only direction, and a prohibited-set policy are rejected.
- Intervals retain endpoint inclusion, lower/upper direction, the outside branch, and ordered bounds. Missing endpoint proof, exclusive endpoints and strict inequality mutations are rejected.
- Tariffs retain the inclusive base band, excess-only scope, a complete per-unit rate and additive base fee. One-time surcharges, a denominator of two, whole-weight pricing, wrong units and dangling conditions are rejected.
- Time retains given/requested event roles, origin day, exact bounded duration-unit conversion, and the tie from an external timer to task completion. Reversed or repeated targets, missing end tie, delayed completion and extra daily schedules are rejected.
- All Finish functions validate semantic attributes before canonical facts are emitted. Unknown conditions cannot be discharged by a familiar-word residue list. The existing output binder still checks literal/echo/branch requirements.

Known recall limitation: an independently authored correct account rule using a comma immediately before the consequent (“if condition, then allow; otherwise reject”) was rejected. The first run failed only that positive control (0.143s); its raw log is preserved as `unit-first-false-negative.log`. The final safety run used the equivalent supported “if condition 时 allow” positive control and passed. No production fix was made and the unsupported construction is not claimed as covered.

The evidence establishes these finite source-bound checks only. It does not establish arbitrary Chinese equivalence, empirical cache hit rate, model latency or universal zero wrong reuse. No model, HTTP, bank mutation or future fresh-v7 data was used.
