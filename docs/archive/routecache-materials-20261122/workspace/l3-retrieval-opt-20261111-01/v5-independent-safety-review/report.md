# V5 independent safety review

Conclusion: NO OUTSTANDING PROVED BLOCKER in the final hash-bound reviewed V5 scope (body 52C6C777B2457887F91D687403A4AAEDB1F0E21060F2020A7FFA797A171F3286). Two concrete findings were repaired and rechecked. This is bounded source review plus small adversarial unit validation, not proof of arbitrary natural-language equivalence, real-model quality, population coverage, or formal acceptance.

Source: workspace/routecache-final-engineering-20261106/internal/cache. Review performed read-only; no source, bank, payload, vector, future reserve, HTTP service, model, benchmark, threshold, route, metric, or external system was modified or exercised. Artifacts were written only to this review directory. No reserve was opened. No answer-label/ID-specific matching was inspected or introduced.

## Resolved blocker

Initial semantic_task_body.go (start SHA256 D7CE5634A2E3C9260023802117E49ED87880CCA86C9220909B949B96BDD1F4FE) placed `规则规定[:：]账户...` inside v5AccountIffA with an optional explicit-IFF tail. semanticV5AccountBody assigned scope=iff after that match, and the output binder could therefore bind a three-branch definitive decision to a body that had not proved sufficiency.

Counterexample body: `规则规定：账户未停用且额度不少于61。当前账户未停用，可用额度79。请给出判断。` combined with the recognized three-branch account renderer in adversarial_test.go. The body has no explicit sufficient direction; renderer text must not supply it.

Reported to the M8 source owner. Owner split v5AccountIffC and made `两项同时成立当且仅当允许操作` mandatory at current semantic_task_body.go:412; v5AccountIffA now contains only explicit IFF prefixes at :411. Rechecked current body and independent overlay test: bare-rule and necessary-only bodies are rejected; explicit complete disabled-state control remains accepted. No outstanding blocker from this finding.

## Resolved elliptical extra-target blocker

At the later reviewed body hash 366CFE6000A5FA654337F58F391C876807CCE97A7DEE50CF05CA0038F368276B, appending `多少红色颜料？` before a complete blue-quantity output format introduced an additional red target without matching any of the bounded ask regexes. The remainder accepted `多少` plus isolated `红色颜料`, so the complete blue-only relation was unchanged. This was a real unconsumed-target failure, rather than an answer/model-quality question.

The M8 owner reproduced it before the repair: epoch-v5/body-proof/extra-target-before.log records TestExternalV5ExtraColorTarget FAIL, package 0.115s, `additional red quantity request collapsed into blue-only request`. Earlier candidate `所需红色颜料` was separately disproved because the `需` branch detects a second ask; this correction was communicated before claiming the later counterexample.

The final repair removes only isolated `红色颜料` from v5RatioRemainder at semantic_task_body.go:287, requiring all color mentions to be owned by an explicit rule/known/request role. Independent byte-level check in ratio-tightening-diff-proof.json restored only that deleted term and reproduced exact previous hash 366CFE..., proving the last production delta has no hidden expansion. Current body hash is 52C6C777B2457887F91D687403A4AAEDB1F0E21060F2020A7FFA797A171F3286. All other primary production hashes are unchanged.

Current owner regression TestSemanticTaskV5EveryColorMentionHasARole covers `所需红色颜料。`, `多少红色颜料？`, and `红色颜料多少？`; inspected epoch-v5/body-proof/targeted-tightened.log records targeted plus exposed structural-overlay tests passing (package 4.361s). This verifies bounded rejection after tightening, not model quality. No outstanding blocker remains from this finding.
## Reviewed safety paths

- semantic_task_body.go:40-105: independently extracted named roles detect conflicting repeated facts, bounded match counts, anchored residual grammar, required facts, exact bounded numeric normalization. No wildcard residual Chinese text. Current domain detection :164-191 treats multi-domain and detected incomplete tasks as UNKNOWN.
- semantic_task_body.go:107-160: body proof precedes renderer binding; invalid explicit output does not provide missing world facts. Unknown additional clauses/numbers/output instructions stay unconsumed or invalidate the explicit output. Relation includes complete fact map plus full renderer contract.
- semantic_task_output.go:39-71, :117-207, :324-471: strict final output parsing, numeric echoes checked against the independently parsed body, account required state/scope, interval endpoint policy, finite-set complete membership, time origin/asked event, scalar label/units/roles, and all supported output branches preserved. Renderer text remains in relation identity; no computation-result equivalence is used.
- semantic_task_view.go:15-27, :118-151: projection requires explicit context-free proof and actual empty Evidence/Session. Typed projection replaces only enumerated lexical kinds after a complete proof; independent full fact map/relation retains roles, units, policy, polarity, request and output contract. Concrete configuration fact is not erased.
- semantic_question_fact.go:256-282 and semantic.go:2007, :2074: candidate slots are rederived from that candidate's actual question. Missing/nonempty context cannot reuse stored typed projection, even if stored slots claim it.
- semantic.go:3900-3949: complete typed relation comparison is the final symmetric target gate. Its early return before generic scenario/form heuristics depends entirely on the bounded complete-body/output proof, so any future grammar expansion must be independently safety-reviewed.
- semantic.go:3984-3998: target memo key includes actual Question, Evidence, Session and context-proof state, preventing sparse metadata results from being carried across a changed actual profile/context state.
- semantic.go:4182-4238, :4250-4298, :4333-4361; semantic_stage1.go:270-281; semantic_cache_vectors.go:118-120, :187-251, :294-329: actual typed-task search requests full session information; metadata keeps only independently derived proof, marker conflicts/types/nonempty actual fields revoke it, marker absence needs both original fields explicitly present and empty. Snapshot predictions do not authorize final replay; actual remote candidates are independently re-gated before scoring and the winner is target-checked.

## Final changes rechecked during review

The body changed while under review: mandatory IFF tail fix above, widened tariff/set detection, account closing request variant, and removal of a standalone ask-phrase requirement for complete set decisions at semantic_task_body.go:489-495. The set-decision change remains bounded by independently complete allow-iff-members rule, actual request, full residual coverage, all renderer numeric echoes and both decision branches; the renderer supplies only requested decision form, never world facts. These detection additions cannot by themselves establish body proof. A final strict ratio residual tightening is detailed above and independently bound by exact previous-hash restoration. Output helper changed only by adding the exact `答案格式为` marker; strict whole-output parsing and binder remain in force. Current four primary source hashes are recorded in hashes-end.json. Integration file final hashes are in integration-hashes-end.json. No claim of hash stability from initial to final; initial and final manifests intentionally differ for owner fixes.

## Validation

Pure Go overlay only, source file absent from checkout and replaced by review-directory artifact:
`go -C <project> test -overlay <review>/overlay.json ./internal/cache -run ^TestIndependentV5 -count=1 -v`

Go 1.27.4, GOTOOLCHAIN=local, GOENV=off, GOPROXY=off, GOSUMDB=off, existing offline module/build caches. Independent pre-ratio-tightening rerun at body hash 366CFE... exited 0; package result `ok maas-smart-gateway/internal/cache 0.181s`; first test elapsed 0.02s and complete-set test 0.01s. Final log: adversarial-final.log (initial run retained as adversarial.log). Source: adversarial_test.go. Overlay mapping: overlay.json.

Cases: all nine complete domain controls; additional workday/negative clauses before format; explanation suffix after format; scalar N→literal 0; split-number variants where applicable; bare/necessary-only rule rejection; explicit disabled account control. Both direct proof and full slot+target pair rejection were checked for mutations. The final-source rerun also proves complete set/request/renderer equivalence without a separate ask phrase; eight negatives cover missing closed-rule converse, missing request, request-only fragment, set-only fragment, extra condition, wrong request echo, wrong member echo, and missing branch. The exact-marker and SetBody deltas were statically rechecked and included in that independent rerun. The reviewer did not rerun Go after the final strict ratio residual deletion; its unique delta was verified by exact hash restoration, and the owner before/after failure/pass logs and three targeted negatives were independently read. The overlay now also contains TestIndependentV5EllipticalExtraRatioTarget for a later optional independent rerun; that appended third reviewer test was not executed by this reviewer. The M8 owner owns the final full module/race/vet checks.

## Limits

This review did not run HTTP, a model, Qdrant, a reserve, bank comparison, population coverage, race/vet, a full suite or performance measurement. The finite residual-word grammar was manually inspected and tested against a small independently chosen adversarial set; the absence of another counterexample is not an exhaustive proof. It cannot establish real PPU/Qwen correctness/latency or formal acceptance. Future changes to residual terms, optional connectors, role normalization or renderer branches require re-audit. Freeze eligibility still depends on owner checks and the parent validation protocol.
