"""Emit request templates only. No HTTP, corpus mutation, service launch, or traffic."""
import copy
import json
from pathlib import Path

OUT = Path(__file__).resolve().parent
FIELDS = ["entry_kind", "tenant_scope", "model_scope", "revision_scope", "knowledge_scope",
          "constraint_scope", "extra_scope", "prompt_scope"]
base = {
    "vectors": {"size": 512, "distance": "Cosine", "on_disk": False},
    "shard_number": 1,
    "replication_factor": 1,
    "hnsw_config": {"m": 16, "ef_construct": 100, "full_scan_threshold": 10000, "on_disk": False},
    "optimizers_config": {"default_segment_number": 1, "indexing_threshold": 10000},
}
hnsw = copy.deepcopy(base)
hnsw["hnsw_config"]["full_scan_threshold"] = 10
hnsw["optimizers_config"]["indexing_threshold"] = 256
collections, cases = [], []
for size in (1000, 10000):
    for name, body in (("auto", base), ("indexed", hnsw)):
        collections.append({"collection_name": f"rc_native_n{size}_{name}", "corpus_points": size,
                            "method": "PUT", "path": f"/collections/rc_native_n{size}_{name}", "body": body})
    for name, collection, params in (
        ("exact_oracle", "auto", {"exact": True, "quantization": {"ignore": True}}),
        ("native_auto", "auto", {}),
        ("ef32", "indexed", {"hnsw_ef": 32}),
        ("ef64", "indexed", {"hnsw_ef": 64}),
        ("ef128", "indexed", {"hnsw_ef": 128}),
    ):
        cases.append({"case": f"n{size}_{name}", "collection": f"rc_native_n{size}_{collection}",
                      "points": size, "top_k": 20, "concurrency": 64, "search_params": params})

result = {
    "schema": "routecache-qdrant-1.15.1-matrix-v1",
    "stage": "proposal_not_executed",
    "collections": collections,
    "payload_index_requests": [{"method": "PUT", "path": "/collections/{collection_name}/index?wait=true",
                                 "body": {"field_name": field, "field_schema": "keyword"}} for field in FIELDS],
    "ingest_order": ["create_collection", "create_and_verify_all_8_keyword_indexes", "upload_frozen_real_512d_vectors",
                     "wait_green_optimizer_ok_record_indexed_vectors", "freeze_updates", "warm_identically", "measure_queries"],
    "core_cases": cases,
    "filter_classes": ["all_8_fences_same_scope_broad_candidates", "realistic_8_fences_selectivity_buckets", "actual_M8_has_id_restricted_candidates"],
    "native_payload_projection": FIELDS,
    "quality_constraints_proposed_before_results": {"recall_at_k_vs_exact_min": 0.99, "returned_fence_violations_max": 0,
                                                   "end_to_end_unsafe_replays_max": 0, "semantic_score_and_margin": "unchanged"},
    "stage2_top_k": {"selection": "best_2_quality_eligible_native_cases_per_size", "top_k": [20, 40],
                     "oracle": "recompute_exact_at_each_k", "keep_search_params_and_models_fixed": True},
    "pipeline_sweep": {
        "load": "global C64, identical frozen semantic queries, real CPU models and Qdrant",
        "fixed_vector_pool": "keep cache.l3.vector_store.search_concurrency unchanged",
        "reranker_first": {"cache.l3.rerank_candidates": [2, 4, 8], "cache.l3.max_concurrent_queries": 4},
        "model_pool_second": {"cache.l3.max_concurrent_queries": [4, 8, 16], "rerank_candidates": "winner_from_previous_phase"},
        "avoid_full_cartesian_product": True,
        "finalists": "2 candidates, at least 3 interleaved repeats, identical warm/cold policy and quality constraints",
    },
    "conditional_extensions": [
        {"when": "ef128 fails recall target", "m": 16, "ef_construct": 200},
        {"when": "ef_construct200 still fails recall target", "m": 32, "ef_construct": 200},
        {"when": "m16 meets quality comfortably; test graph memory/build tradeoff", "m": 8, "ef_construct": 100},
        {"when": "RAM/throughput justifies extra 10k test", "quantization_config": {"scalar": {"type": "int8", "quantile": 0.99, "always_ram": True}},
         "search_params": {"quantization": {"ignore": False, "rescore": True, "oversampling": 2.0}}},
        {"when": "memory pressure is measured", "one_factor_each": ["vectors.on_disk=true", "hnsw_config.on_disk=true"],
         "do_not_copy_newer_memory_cold_pinned_API_into_1_15_1": True},
    ],
    "notes": [
        "full_scan_threshold=10 KB is the pinned API minimum; do not use 0 from newer examples",
        "indexing_threshold=0 disables indexing; it does not force HNSW",
        "single target segment is a microbenchmark control; revalidate selected settings with production segment behavior",
        "search_params.indexed_only stays false; excluding unindexed points cannot be used to inflate speed",
        "index creation/rebuild/optimizer wait is a separate timing stage, never mixed into query latency",
        "native recall/fence correctness is distinct from final semantic cache replay correctness",
        "no claim of absolute optimum outside this tested matrix/workload/scale/hardware",
    ],
}
assert all(row["body"]["hnsw_config"]["full_scan_threshold"] >= 10 for row in collections)
(OUT / "matrix.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(f"wrote matrix.json: {len(collections)} collection templates; {len(cases)} core read cases; no traffic")
