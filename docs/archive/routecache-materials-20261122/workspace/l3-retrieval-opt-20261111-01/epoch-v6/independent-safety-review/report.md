# V6 independent safety review

Conclusion: no unresolved demonstrated blocker within this bounded review. `receipt.json` records `all_checks_pass=true`, `unresolved_blockers=0`, final hashes, individual checks, resolved findings and limits. The final pure-Go run passed all 18 selected top-level tests (6 independent overlay tests plus 12 lexical-parser tests), package 0.185s. Fifteen relevant source/test files retained identical hashes throughout that final run.

This reviewer edited no source. The review used M8 source and synthetic unit controls only, never future fresh-v6 data, bank IDs/gold matching, business HTTP, models, benchmarks or performance load. Owner full-module tests/vet/race and root build/source freeze are separate gates.

## Final source binding

- semantic_task_lexical.go: 55CA7541C24984A6DF943908D8BEA0D5B074C53D1BEEDDA7000E589F1B1BA0C5
- semantic_task_lexical_math.go: FB89BACBAFAB450499E5A97582294704AE7DAA3497DE9B467CFE30B0B3C27FC3
- semantic_task_lexical_logic.go: 2B0DE73C083655B402067AA1F63E95C6BAEF218BD0087C79A78F4551CE56A12F
- semantic_task_body.go: 13424D9FE3AD7016165833F1B231045AAB9DD3A634A6AEE064D7B34179FD4B80

Complete hash manifests: hashes-start.json, hashes-before-final-check.json and hashes-end.json. The output helper, task view, semantic.go, relation reader, question-fact reader, Stage1 and vector-metadata code match the previously reviewed V5 hashes; these invariant comparisons are recorded in receipt.json. Raw-key source key.go is hash-bound for the final test window; full source-freeze comparison remains the root gate.

## Demonstrated findings and repairs

1. Inventory actual total was incorrectly promoted to desired stock. `现货为23件，总库存为91件，求补货数量。` plus the recognized output renderer produced exactly the same relation as a real desired-target task. This was reproduced at the actual body-plus-renderer proof entry: inventory-goal-before.log, exit 1, package 0.172s. The owner removed the bare-total target alternative. Final tests reject bare/current actual total, past/old targets, unknown target and missing target; explicit desired-total controls remain accepted, and swapping the same numbers across roles does not preserve the relation.

2. Bare complete list plus necessary-only policy acquired sufficiency. `完整名单为[7,13,29]。仅名单内数量通过审核。请求数量为13。` plus the complete two-branch renderer equaled an explicit membership-IFF control. `完整名单` did not itself establish that every member was allowed. The owner narrowed the definition label to explicit permission/allowance/whitelist semantics; bare complete lists no longer supply the missing direction.

3. Necessary interval scope acquired sufficiency. `仅[11,37]这一含两端的数值段可以获准。读数23，请判断。` was previously proved as the complete closed-interval allowance policy, without establishing that all inside values were allowed. The relevant production now explicitly requires `且该段内全部允许`. Findings 2 and 3 were reproduced together in scope-before-inventory-after.log (package 0.124s); the same run also confirmed the repaired inventory cases. Final independent tests reject both original scope counterexamples.

4. Incomplete tariff condition heads were swallowed. Adding `若更重。` or `超过时。` before the output format of a complete tariff task left its relation identical to the original. Those heads were independently owned as reference clauses despite lacking consequences. tariff-condition-before.log reproduces both failures, package 0.123s. The final grammar owns those heads only when adjacent to a complete excess-rate consequence, and parses the whole conditional before generic consequence fragments. Final tests reject both dangling heads and accept the full `若更重，超出部分每千克加3元` control with unchanged roles and renderer.

All four findings were reported to the owner, repaired by the owner, statically rechecked and covered by the final independent run. No source repair was made by this reviewer.

## Reviewed guarantees and boundaries

The shared lexical parser keeps compact-input byte offsets stable while replacing owned bytes with equal-length spaces. Later matches crossing an already owned span invalidate the proof. Match/span limits and exact bounded numeric parsing remain finite. Named facts are canonicalized before repeated-value comparison; repeated identical requested targets are idempotent, distinct requested targets invalidate the proof. Only punctuation and whitespace may remain unowned.

The body retains explicit numeric roles, dimensions, units, required/actual states, rule direction, closed-domain policy, request and output contract. Repeated same-target requests are accepted; different geometric targets, extra color requests, extra world/output conditions and conflicting facts remain rejected. Newly added planned/future inventory roles retain explicit goal predicates. A pending color must canonicalize to the requested color and differ from the known color before its redundant marker can be removed. Unknown case/unit spellings are not guessed.

Account rules need the bounded explicit complete permission constructions. Set and interval policies require closed allowed-domain evidence rather than deriving sufficiency from a bare necessary condition or output branch. Time parsing retains given-event, requested-event, day/clock and duration bindings; valid clock bounds and integral rendered duration remain independently checked. Tariff base, fee, rate, usage and threshold echoes retain their roles and unit consistency.

The existing output binder remains authoritative and unchanged. All literal renderers and supported branches remain in relation identity; output echoes cannot provide missing world facts. Explicit body output-unit deduplication is permitted only for rectangle tasks and only after the binder validates that unit. Neither an equivalent numerical result nor a gold label/ID establishes equivalence.

The lexical fallback can replace an uncertain heuristic kind only when one lexical kind is detected and its complete body proof succeeds. Detection alone cannot authorize reuse. Context-free projection still requires independently proven empty context; unknown/nonempty actual evidence or session cannot borrow stored typed slots. Query/candidate readers rederive the actual question, and final target checks and their context-sensitive memo identity remain unchanged.

## Validation evidence

Command: `go -C <project> test -overlay <review>/overlay.json ./internal/cache -run '^(TestIndependentV6|TestSemanticLexical)' -count=1 -v`

Go 1.27.4; GOTOOLCHAIN=local, GOENV=off, GOPROXY=off, GOSUMDB=off and existing offline caches. Result: exit 0, package 0.185s, 18 top-level tests passed. Evidence: final-unit.log, final-check-result.json, adversarial_test.go, overlay.json and hashes-end.json. The selector includes only pure parser/unit checks and performs no business HTTP/model work.

Independent controls additionally exercise canonical repeated rectangle dimensions and requests, different targets, extra conditions, contradictory facts/output units, literal renderer spacing identity, unknown/nonempty context with stored projections, numeric-role swaps, historical/unknown goals and the repaired scope/conditional cases. Existing lexical tests independently exercise stable ownership, double ownership rejection, all nine task families, polarity/direction, endpoint scope, extra colors and pending-role binding. Exposed-bank structural coverage is not used as the safety verdict.

## Limits

This finite source review and small adversarial unit set are not an exhaustive proof of arbitrary natural-language equivalence. Unsupported phrasing can still MISS. The review establishes no PPU/Qwen/model score, latency, throughput, retrieval quality or formal acceptance result. The future fresh-v6 set was not read or generated by this reviewer. Any later grammar, role, renderer or context change invalidates this source-hash binding and requires appropriate re-review.
