# Historical C30 missing_slot audit

This offline audit starts no services or load. Labels/IDs and finite wording families are used only to verify the historical trace. No matcher or thresholds were changed.

A SAFE_RECOVERABLE row is a counterfactual correct replay of an already-profiled source answering the same question within the Mock protocol. It is not evidence that the failed lookup actually returned a candidate or that Mock knows the configuration fact. Actual selected candidate IDs were not logged and stay null.

The retained final payload establishes exact source content; availability is separately proved by all four pre-run source completions, profile hold completion, ready index with four entries, and stable four-point convergence before the request. Only these four pre-run sources are used. Future native entries are never used as availability evidence. A shared already-written prime can serve many later requests; no uncommitted competing write is counted.

|Arm|All requests|REPEAT/MISS|missing_slot|SAFE_RECOVERABLE|MUST_ORIGIN|UNKNOWN|Safe/all|Equal-weight TPOT opportunity (ms/unit)|
|---|---:|---:|---:|---:|---:|---:|---:|---:|
|2|1918|463|282|282|0|0|14.702815%|2.387143019|
|3|1698|489|262|262|0|0|15.429918%|2.570545995|

Occurrence denominator: 544; fixed-input-ID union: 297. Each arm retains its original full-request denominator; IDs are not deduplicated across arms when computing per-arm opportunity.

TPOT opportunity = sum(observed TPOT_i - hypothetical complete-replay TPOT_i=0 for safe rows) / all requests in that arm. It freezes every other historical event. This cannot predict closed-loop load, MISS timing, or a real parser patch's resulting HIT rate.

All reviewed stems ask one of four unchanged configuration facts. Prefixes are courtesy, context clauses explicitly refer to current configuration, and suffixes only request presentation. They introduce no new numeric value, unit, entity, version or applicability condition. The stem inventory is offline review evidence, not a matching allowlist.

The rows' own final profiles are diagnostic only: question_fact='?' despite an explicit requested fact demonstrates incomplete extraction. An 'only' quantifier can originate from the closing '我只需要了解这一配置' clause. These later profiles do not establish availability for an earlier request and do not justify lowering similarity/score/margin gates. SAFE_RECOVERABLE establishes content/time/isolation applicability, not that a parser patch would pass unchanged dense/rerank/margin gates or actually turn all such rows into HITs.

Representative positives:
- MX1-REPEAT-000016: 请说明，关于这套系统的配置值，跨实例共享的缓存项在默认情况下能有效多长时间？我只需要了解这一配置。 → 跨副本共享缓存层里的条目，默认会保留多长时间？; SAFE_RECOVERABLE.
- MX1-REPEAT-000281: 这里有个配置问题：按这里所采用的参数，这里的嵌入集合把向量长度配置为几维？我只需要了解这一配置。 → 存放嵌入向量的集合，每条记录的向量长度配置成了多少？; SAFE_RECOVERABLE.
- MX1-REPEAT-000038: 这里有个配置问题：按这里所采用的参数，单批重排候选的条目数最大允许是多少？我只需要了解这一配置。 → 调用重排接口时，一次最多会带上多少条候选？; SAFE_RECOVERABLE.
- MX1-REPEAT-000071: 这里有个配置问题：关于这套系统的配置值，L1缓存的最大条目容量设置成了多少？请用一句话回答。 → 进程内那一级缓存最多允许保留多少个条目？; SAFE_RECOVERABLE.

Hard negatives are retained actual inputs/prime pairs outside the target subset, listed in hard-negatives.json. They do not inflate MUST_ORIGIN counts in the audited 282/262 rows. L2 lifetime cannot reuse L1 capacity; embedding dimension cannot reuse reranker count; new arithmetic cannot reuse any configuration answer.

Artifacts: per-arm missing-slot CSVs plus combined CSV and fixed-input dedup CSV; recovered payload JSONL; prime-source-proof.json; audit-summary.json; SHA manifest. Re-run: python -X utf8 audit_missing.py. No load was charged.
