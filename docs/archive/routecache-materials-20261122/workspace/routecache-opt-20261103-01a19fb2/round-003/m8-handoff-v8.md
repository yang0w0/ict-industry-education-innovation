# M8 v8 frozen handoff

Parent is HEAD `2c4bdebb1a6efdbe46070e05ae35f86b4d6475ac` plus Round001 v4 and Round002 v7 patches. The original nine files were hash-checked against candidate-v7 and copied byte-for-byte to `parent-v7/` before changes. `plan.json` and `plan-amendment.json` retain the scope and known failed-R2 evidence. Current twelve owned files are frozen in `source-v8/`; all hashes are in `m8-change-v8.json` and `candidate-v8.json`.

- Incremental patch relative to v7: `m8-patch-v8.diff`, SHA256 `01ed7e869fc865569d808e06b601badfa418d3cd56465424e86118f1ec7f3c57`.
- Binary: `gateway-cgo0-v8.exe`, SHA256 `fab36907de1dbb6017b36c6011aade42c2a99428d49952d83e96ce6d73b0b0e0`.
- Candidate receipt SHA256: `ed20f963a475cd347436b8d29735a2bfc8eab15d92fef52031d26c4c6475ebd7`.
- Build: go1.27, CGO_ENABLED=0, GOMAXPROCS=4, task-owned GOTMPDIR; exit0. Parent v4+v7 patch chain is retained in the receipt.

Only a single question followed by a complete closed generic ending such as `只需回答这一项` or `我只需要了解这一配置` loses the ending's task-quantifier `only`. Quotes/code/multiline, context/history reference, multiple/empty questions, unknown endings and concrete formatting/count/value/unit constraints keep existing behavior. Body only, true once, total, per-call and per-batch scope are retained. Actual question/documents/output instructions are not rewritten.

This intentionally changes recognized query/profile quantifier metadata, Stage1 quantifier postings and final claim interpretation together; rebuild the old L3 state before any measurement. Other slots, keywords and record identity retain their source paths. The v7 embedding template explicitly keeps its previous raw-regexp quantifier value so this parser change does not also alter actual embedding model input. Fact/row/relation/alias logic, scoring, candidates, thresholds and margin were not changed.

Validation: `narrow-v8-frozen.jsonl` passed 17 tests/subtests, zero failures/skips, using `^TestSemantic(OutputOnly|EmbeddingFact|QuestionFactCandidateRelationshipBoundaries|NegationWindowKeepsClaimScope)`; git diff --check passed. Two observed S3 no-key questions still return final `target_mismatch` because output-only removal does not invent true once. An independent equal-once fixture traverses actual loopback embedding/rerank and store lookup before HIT. The dependency services and store in these tests are synthetic, not real BGE/Qdrant quality or performance evidence.

`parse-coverage-v7.json` uses original v7 semantic.go/embedding_question.go overlays. `parse-coverage-v8-frozen.json` uses current frozen files. Both evaluate all 32768 REPEAT questions against the four actual prime questions using real parsing, Stage1 and final target logic, with identical synthetic fences and no learned profiles. Offline LocalBudget=0 makes this parsing comparison deterministic; no embedding/vector/rerank call, score or margin is measured.

| Intent | v7 Stage1 + full slots + target | v8 | Delta |
| --- | ---: | ---: | ---: |
| S1 | 4608 | 5760 | 1152 |
| S2 | 5760 | 7200 | 1440 |
| S3 | 768 | 960 | 192 |
| S4 | 3840 | 4800 | 960 |
| Total | 14976 | 18720 | 3744 |

The shared identity/non-quantifier-slots/keywords/actual-model-input chain digest is `d93452a562bdb2dc19bd5c84c79ab291139b64b39d72b4a7d188c9587e3bae11` for both revisions. Eight representative parse-improved IDs were joined back to the closed classified CSV: all were actual MISS with valid client-ID join/prompt hash. See `parse-opportunity-classified-examples.json`. This does not identify their actual competing candidates or prove quantifier was their sole runtime cause. `parse-coverage-comparison.json` binds the exact current source hashes and limits.

No full module suite, real load, new admission or performance claim was made. Source is frozen for independent review. Root should review/retest before selecting any scored execution; retain S3 negative results and reconstruct L3 state rather than reusing v7 metadata.
