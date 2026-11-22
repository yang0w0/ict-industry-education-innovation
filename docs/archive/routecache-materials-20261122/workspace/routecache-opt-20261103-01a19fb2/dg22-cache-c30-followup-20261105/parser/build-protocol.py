"""Freeze a real-dependency C1 functional protocol, without starting anything."""
from pathlib import Path
import hashlib
import json

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]


def main():
    cfgpath = ROOT / "h30/a02/batches/c030-gateway/native/gateway-config-redacted.json"
    cfg = json.loads(cfgpath.read_text(encoding="utf-8"))
    l3 = cfg["cache"]["l3"]
    ns = 1_000_000
    semantic = {
        "Enabled": l3["enabled"], "Mode": l3["mode"],
        "KnowledgeRevision": l3["knowledge_revision"], "ContextWindowTokens": l3["context_window_tokens"],
        "ChunkTokens": l3["chunk_tokens"], "ChunkOverlapTokens": l3["chunk_overlap_tokens"],
        "DenseCandidates": l3["dense_candidates"], "SparseCandidates": l3["sparse_candidates"],
        "FusedCandidates": l3["fused_candidates"], "RerankCandidates": l3["rerank_candidates"],
        "QueryBudget": l3["query_budget_ms"] * ns, "ProfileQueueCapacity": l3["profile_queue_capacity"],
        "MaxEntries": l3["max_entries"], "TTL": l3["ttl_seconds"] * ns * 1000,
        "ShadowSampleRatio": l3["shadow_sample_ratio"],
        "Score": {key.title(): value for key, value in l3["score"].items()},
        "Stage1": {"Enabled": True, "IndexRefresh": l3["stage1"]["index_refresh_ms"] * ns,
                   "LocalBudget": l3["stage1"]["local_budget_us"] * 1000,
                   "IndexMaxEntries": 10000, "PostingFanout": 64, "RepeatMissTTL": 0, "RepeatMissCapacity": 4096},
        "Tuning": {"MaxConcurrentQueries": l3["max_concurrent_queries"],
                   "AcquireTimeout": l3["acquire_timeout_ms"] * ns, "MinStage2Budget": 20 * ns,
                   "Breaker": {"FailureThreshold": 5, "Open": 3000 * ns},
                   "AnswerDriftCapacity": 2048, "FPSampleCapacity": 64},
        "GracefulIndexSearchRefresh": l3["graceful_index_search_refresh"],
        "GracefulProfileSearchRefresh": l3["graceful_profile_search_refresh"],
        "SuppressAmbiguousWriteback": l3["suppress_ambiguous_writeback"],
    }
    for field, key in [("Embedding", "embedding"), ("Reranker", "reranker")]:
        semantic[field] = {"Endpoint": "runtime-owned-loopback", "Model": l3[key]["model"],
                           "Timeout": l3[key]["timeout_ms"] * ns}
    semantic["VectorStore"] = {"Driver": "qdrant", "Address": "runtime-owned-loopback", "Collection": "runtime-owned-test-collection", "SearchConcurrency": l3["vector_store"]["search_concurrency"]}
    opportunities = json.loads((OUT / "opportunities.json").read_text(encoding="utf-8"))
    primes = list(dict.fromkeys(item["source_question"] for item in opportunities))
    # Preserve the standard four-source order, without selecting by label or ID.
    source_dir = ROOT / "h30/a02/batches/c030-gateway/native/prime"
    primes = [json.loads((source_dir / f"source-{i:02}.json").read_text(encoding="utf-8"))["request"]["messages"][0]["content"] for i in range(1, 5)]
    negative = []
    cases = [
        ("layer", "第二层共享缓存的条目容量上限是多少？"),
        ("property", "进程内一级缓存的默认存活时长是多少？"),
        ("unit", "进程内一级缓存的字节容量上限是多少MB？"),
        ("embedding-norm", "单条嵌入向量的欧氏长度是多少？"),
        ("reranker-output", "重排器单次输出的候选数量上限是多少？"),
        ("reranker-selection", "一次重排筛选后返回的候选条数上限是多少？"),
        ("dimension-value", "嵌入向量的维度配置成768维了吗？"),
        ("ttl-value", "第二层共享缓存默认有效期是30秒吗？"),
        ("entity", "Milvus集合中嵌入向量的维数是多少？"),
        ("condition", "当向量库不可用时，第二层共享缓存默认有效多久？"),
        ("actual-count", "进程内一级缓存当前实际有多少条记录？"),
        ("true-only-range", "只查询华东租户时，第二层共享缓存默认有效多久？我只需要了解这一配置。"),
        ("version-range", "仅2025版的第二层共享缓存默认有效多久？我只需要了解这一配置。"),
        ("new-number-only", "第二层共享缓存默认有效多久？只返回三个数字。"),
        ("compound", "L1缓存的条目容量上限和L2默认有效期分别是多少？"),
    ]
    for kind, query in cases:
        negative.append({"input_id": f"negative-{kind}", "query": query, "source_question": "", "conflict": kind})
    for key, value in [("tenant_override", "test-c30-parser-other"), ("model_override", "test-c30-other-model"),
                       ("revision_override", "test-model-a-r2"), ("max_context_override", "16384"),
                       ("system_prompt_override", "只依据另一知识域回答。"), ("temperature_override", 0.5)]:
        negative.append({"input_id": f"negative-{key}", "query": primes[0], "source_question": "", "conflict": key, key: value})
    bounds={"variant_encoded_bytes":24*1024**2,"control_reserve_bytes":128*1024,
            "max_record_json_bytes":2*1024**2,"max_dependency_body_bytes":256*1024,
            "max_mock_sse_bytes":64*1024,"max_http_attempts":9216,"max_mock_Do":569,"max_visibility_polls":256}
    protocol = {"schema": "c30_parser_function_protocol_v1", "semantic_options": semantic,"output_bounds":bounds,
                "tenant": "test-c30-parser-functional", "client_model": cfg["models"][0]["name"],
                "backend_model": cfg["models"][0]["backend_model"], "model_revision": cfg["models"][0]["cache_revision"],
                "extra": {"max_ctx": str(cfg["models"][0]["max_context"])},
                "prime_questions": primes, "opportunities": opportunities, "hard_negatives": negative,
                "limits": {"concurrency": 1, "variant_wall_seconds": 600, "variants": ["original", "patched"],
                           "requested_budget_seconds_including_failures": 1500, "report_forecast_bytes": 64 * 1024**2,
                           "Go_report_forecast_bytes":48*1024**2,"bootstrap_report_forecast_bytes":16*1024**2,
                           "real_dependency_forecast_bytes": 450 * 1024**2,
                           "maximum_Mock_Do_per_variant": len(primes) + len(opportunities) + len(negative)},
                "source_config": {"path": str(cfgpath), "sha256": hashlib.sha256(cfgpath.read_bytes()).hexdigest()},
                "scope": "Controlled four-prime real-model lookup, not native performance or exact historical-candidate replay. No formal query answer is stored. Recovery is patched correct HIT and original MISS on the same audited occurrence; already-HIT and regressions are separate.",
                "model_input_change": "The minimal typed-relation/closed-vocabulary repair can change actual normalized embedding inputs, hence dense/rerank scores may change. All score thresholds/margin/fences/budgets remain frozen."}
    (OUT / "function-protocol.json").write_text(json.dumps(protocol, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"opportunities": len(opportunities), "unique": len({r['query'] for r in opportunities}), "hard_negatives": len(negative), "maximum_Do_per_variant": protocol['limits']['maximum_Mock_Do_per_variant']}))


if __name__ == "__main__":
    main()
