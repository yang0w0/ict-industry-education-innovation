# v2 implementation handoff

The preserved native pre-fix test failed with `got 1` for two ExtraScopes. Its real Go run is `validation/go-red2/command.log`; the earlier `go-red` adapter error occurred before Go started and is not a defect reproduction. A independently read the assertion. The original red test SHA remains `cbac1df97f82fca3a4c50d7e689bff086a50ec0b1bf81b5ff0d92157da5b8df5`.

`source-freeze.json` freezes the formatted source, public contract, exact targeted command and assigned environment. A ran the authorized three-file gofmt and scoped `git diff --check`, both exit 0; A has not run Go tests, builds or services. Main controls those resource windows. Green and native acceptance results must be separately supplied before claiming verified behavior.

## Minimal production change

- `semantic.go:2067-2081`: v2 domain plus JSON-framed seven scopes, original record key and original Evidence; SHA-256 first128bits with the existing UUID grouping. Answer, vector, derived metadata and times remain outside identity. No normalization, maximum, Evidence chunking or scope derivation changed.
- `semantic.go:875-877`: unchanged common profile writer computes the new ID immediately before the only production semantic store Put. `orchestrator.go:696-707` retains the common public queue and worker entry points.
- `semantic.go:3776`: every newly written Qdrant profile carries the exact string marker `profile_identity_version: v2`.
- `semantic.go:3807-3816`: only an absent marker is legacy; present null, nonstring, empty and unsupported strings are rejected by the shared decoder. Search skips such points, while metadata/vector snapshots fail instead of claiming a complete trusted snapshot.
- `semantic.go:3737` and `semantic_cache_vectors.go:197`: both metadata selectors now request the marker. Reads preserve actual stored IDs, including legacy IDs; no snapshot refresh can silently hide an unsupported marker or relabel/rewrite legacy points.

The formatted production diff is 22 added and 6 removed lines across two files; one added line is gofmt's blank separator before the existing record-key comment. Existing keyword maintenance remains exactly entry kind plus seven scopes; the version marker is not indexed. Existing seven query filters/local fences, TTL, scoring, candidate selection, exact keys, prefix rules, cache policy and production defaults are untouched.

## Verification scope and limits

The targeted command selects 28 top-level tests. Ten belong to this task: the unchanged red test plus nine new green tests, including 19 nested field/marker cases. They exercise native alternating updates and reads, 16 concurrent native writes across two scopes, seven identity dimensions, JSON framing/domain separation, Qdrant UUID text, unchanged chunk inputs, reset/canceled publication, fresh write markers, legacy/v2 coexistence, seven local/server fences, TTL, missing ExtraScope, restored candidate IDs, vector metadata, strict marker behavior on both search paths and both snapshot paths, and preservation of a published index after an unsupported snapshot.

The remaining selected regressions cover canonical rewrites, maximum/ordinal/topic/count separation, existing chunk behavior, write/read reuse, metadata projections and stored candidate IDs, cancellation and generation invalidation. The sequential Reset and memo/vector epoch tests do not establish a new transactional guarantee for a pre-existing in-flight remote write.

Legacy/v2 duplicates remain distinct candidates and may cause `low_margin` safe MISS; there is no deduplication or score adjustment. Migration is not executed. A future shared-store migration needs its own ownership, inventory, provenance, budget and recovery plan. Old overwritten content is not recoverable. Rollback must disable/shadow L3 or isolate the collection before an old writer resumes, because that writer retains the old collision rule.

The executable public compatibility and empty-collection eight-index bootstrap contract is in `docs/interfaces/cache.md`. M16 consumers retain native source IDs and use the declared marker; they do not implement or recompute the M8 hash.
