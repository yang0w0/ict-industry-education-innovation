# V4 33k AUTO versus exact: narrow native-vector check

Collection `opt_n11000_v4`, 33000 vectors. Frozen old calibration queries64; no fresh-v4, answers, heldout, or embeddings read.

AUTO hnsw_ef omitted, eight exact scopes, no has_id, K20. Mean Recall@20 0.94687500; worst query 0.00000000. Unchanged technical gate >=0.99: FAIL.

Exact gold-intent coverage 60/64; AUTO 57/64. Scope violations exact/auto 0/0; errors 0/0. Counts and collection config unchanged: True.

Actual indexed count start/end: 28416/28416; segments 2. AUTO concurrency observed 64.

This is a single narrow 64-query quality check. RPC timings are preserved in each summary but are not stable performance estimates. Dense no-has_id search does not measure the actual narrowed pipeline or semantic replay quality.

Input SHA256 `a95979435badf2cd952810796c8ef62f012e7257c28dfe3e1f9cf51df2100971`. Full per-query IDs, scores, scope checks and gold coverage are preserved in exact/requests.csv and auto/requests.csv; oracle.jsonl binds exact results to each query/filter/topK hash.
