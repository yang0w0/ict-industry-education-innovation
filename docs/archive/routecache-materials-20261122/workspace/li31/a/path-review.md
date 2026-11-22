# M8 identity path review

Static review before the v2 implementation; production source remains frozen for the red test.

- `Orchestrator.StoreSemantic` queues one `semanticTask`; `RunSemantic` consumes that queue. Within M8 the sole production `semanticID` call and sole semantic store `Put` call are in `semanticCache.profile`, after `semanticProfileEntries` has selected each Evidence chunk. Fixture, successful MISS and prewarm callers use this public writer contract; their M16/M11 implementations are outside A's ownership.
- `semanticRecordKey` retains existing question canonicalization and the maximum discriminator. `semanticProfileEntries` retains Evidence chunking and slot extraction. The fix changes the ID's framing/domain and includes all seven already-derived scopes; it does not change those inputs.
- Qdrant Search and SearchWithin, metadata Load and vector LoadVectors all decode through `qdrantEntry`; metadata projections must include the identity marker so an unsupported marker cannot be hidden and treated as legacy.
- Search applies the existing server-side entry kind and seven equality filters, followed by local seven-fence and expiration checks. IDs in query responses, restored metadata, Stage1 candidate lists and vector metadata remain the actual stored IDs. There is no reader-side ID recomputation, migration or point write.
- `reset` retains the existing store reset, index reset and memo/vector generation invalidation. The identity change adds no queue, writer or migration worker. Planned verification includes sequential dual-scope Reset, cancellation, and the existing old-generation publication regressions. Generation tests establish their specific memo/vector publication contract, not a new global transactional Reset guarantee.
- Native eight-keyword maintenance is independent of profile IDs and runs even for an empty pre-created collection; its public trigger, bounded retries and observation requirement are in `docs/interfaces/cache.md`. The new version marker is metadata only.

Read-only original defect evidence is `scope6-readonly-review.json`. The separately preserved pre-fix native coexistence test must fail with one stored point before implementation; a runner or compilation failure is not that proof.
