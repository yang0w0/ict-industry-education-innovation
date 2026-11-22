# Draft only — await root unfreeze

Files owned by this agent: semantic_cache_vectors.go + semantic_vector_warm_test.go. No source files changed, no Go or HTTP executed.

Owner-only additions in other M8 files:
- SemanticOptions.DisableVectorSnapshotWarm bool, zero false preserves current warm calls.
- SemanticStats flat scalar fields: VectorWarmReady bool `json:"vectorwarm_ready"`; VectorWarmEntries int `json:"vectorwarm_entries"`; VectorWarmAttempts int64 `json:"vectorwarm_attempts"`; VectorWarmSuccess int64 `json:"vectorwarm_success"`; VectorWarmErrors int64 `json:"vectorwarm_errors"`; VectorWarmResult string `json:"vectorwarm_result"`.
- semanticStats: take `warm := s.cacheVectors.warmStats(s.opts.DisableVectorSnapshotWarm)` and map Ready/Entries/Attempts/Success/Errors/Result.

Definition: ready is a complete warm snapshot published in this cache reset generation (empty complete collection is ready). entries is resident vector metadata count and may include local profile additions/expired resident records; it does not prove complete warm or currently valid rows. Local add never sets warm_ready. A failed subsequent refresh preserves a prior published snapshot and ready=true; result describes latest attempt separately.

Attempts count optional loader invocations; success counts accepted complete publications; errors count loader/publication-context errors. Old-generation completions do not update the reset generation. Counters reset with cacheVectors.clear; no change to foreground failures/timeouts/breaker. Counter conservation across discarded work is not promised. Disabled returns ready=false/result=disabled without loader calls; existing local-profile cache entries are retained.

Fixed result vocabulary: not_started / disabled / loading / ready / timeout / canceled / too_large / incomplete / invalid / error / superseded. No raw errors, prompts, answers, scopes, URLs or credentials in stats.

No change to metadata index refresh, native search, same-fence/TTL checks, ranking, margin, candidate proof, existing capacity, QueryBudget or response cap. Existing load(ctx,...generation) becomes bool-returning (all prior expression-statement calls remain valid), permitting publication status accounting.

Draft tests: disabled full-vector load while metadata refresh still succeeds; default successful/empty full publication; bounded failure classifications preserve snapshot and foreground counters; Reset rejects in-flight old completion; local add does not claim warm readiness. Test execution is pending root unfreeze and owner option field addition.
