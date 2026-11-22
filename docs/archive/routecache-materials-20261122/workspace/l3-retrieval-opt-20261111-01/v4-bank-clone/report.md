# v4 bank clone and derived-context migration

Target: `opt_n11000_v4`. Both independent scripts exited 0. No background work remains.

- Copied existing 10000 facts / 30000 training expressions from the frozen native export; new facts 0, new embeddings 0, search requests 0. No fresh-v4, heldout, or query files were read.
- Source export SHA256: `e276e07025ca1ef7d5ef45d34f702164dc5e5b476269934bb63ab1c5b2f789c4`; original file unchanged.
- Before migration, all 30000 IDs, complete payloads, and IEEE float32 vector bytes matched source. Source/clone canonical SHA256: `79c1309895dc9062ed97e340bcb4397e86b36b5ce2df30ac21e726f6f0ddbba4`.
- Native AUTO layout retained: 512d Cosine, default float32 RAM, m16, ef_construct100, full_scan_threshold10000KB, indexing_threshold10000KB, target segments1. Index-build/optimizer threads limited to1; actual segments 2. Actual indexed count at clone completion 28416; it is not assumed fully indexed. Eight keyword scope indexes each cover30000.
- Separate migration proved all30000 points satisfy entry_kind=routecache_semantic and actual session/evidence present as strings strictly equal to empty. Missing markers30000; existing true0; conflicting markers0. Only closed_context_free=true was inserted.
- Migration before/after full readbacks each30000 proved ID set, every original payload field, and every float32 vector unchanged. Expected migrated canonical SHA256: `71d863a2b1e19d88e9eda83e49008db76668e8131274a0c06f1c4e9a6aba3421`. Marker only proves empty context; it does not prove task/answer correctness or authorize a cache HIT.
- Final collection points 30000, indexed 28416, segments 2, status green, optimizer ok; collection config unchanged. No retries and explicit no-proxy on every HTTP call.
- Clone elapsed 27.960s; migration elapsed 22.799s. These are preparation times, not retrieval measurements.

Evidence:
- Exact copy receipt: `workspace/l3-retrieval-opt-20261111-01\v4-bank-clone\attempt-20261111T232142572215Z\receipt.json`
- Marker migration receipt: `workspace/l3-retrieval-opt-20261111-01\v4-bank-clone\migration-20261111T232400939213Z\receipt.json`
- Each attempt preserves executed source, HTTP timings/digests, point-proof SQLite, progress and collection metadata. Migration also preserves BEFORE-EXACT.json and predicate-audit.json.
