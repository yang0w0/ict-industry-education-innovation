# Answer followup hit attribution

Request 3–5 minutes of serialized Go development tests only. No persistent native services, real model, blind set, benchmark or existing endpoint access. Source is frozen v7-repro-02 (SHA 3abed1fb949873c15c65d8723bb68ab4a32b4589538a53fee2d79bfc4706f8f3); one new M8 diagnostic test uses only our own public development prompts.

Stages: guard admission vs StoreSemantic enqueue vs actual profile Put; index readiness; candidate recall/rerank; final proof rejection; visible response; exact L1/L2 versus exact-question L3; controlled constant/hash embeddings; single-seed reset versus persistent seed store; guard on/off; positive and hard negative cases. Each request records its own local IDs, source/query/answer hashes and stage trace.

No production repair will duplicate the cache owner's four admission cases. Pure fixture conclusions return to evaluator owner. Start only upon explicit grant and no conflicting heavy process. Existing owners retain priority. Expected Go invocation: `go test ./internal/cache -run ^TestAnswerFollowup -count=1 -v`, followed by narrow existing tests only if a new production defect is demonstrated.
