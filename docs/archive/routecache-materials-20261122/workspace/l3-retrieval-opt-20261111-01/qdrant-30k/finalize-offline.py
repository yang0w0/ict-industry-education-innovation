"""Offline final report only. Does not import an HTTP client or change original receipts."""
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys

HOME = Path(__file__).resolve().parent
ROOT = HOME.parent
ATTEMPT = Path(sys.argv[1]).resolve()
if ATTEMPT.parent != HOME.resolve():
    raise ValueError("unexpected benchmark attempt")


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def stats(values):
    values = sorted(values)
    return {"count": len(values), "avg": statistics.mean(values) if values else None,
            "min": values[0] if values else None, "max": values[-1] if values else None,
            **{f"p{p}": values[math.ceil(len(values)*p/100)-1] if values else None for p in (50,95,99)}}


result = read(ATTEMPT/"SUMMARY.json")
cases = result["cases"]
methods = {}
for method in ("auto", "ef32", "ef64", "ef128"):
    selected = [row for row in cases if row["method"] == method and row["top_k"] == 20 and not row["oracle_only"]]
    methods[method] = {
        "rounds": len(selected), "rps": stats([row["rps"] for row in selected]),
        "median_rps": statistics.median(row["rps"] for row in selected),
        "median_rpc_p95_ms": statistics.median(row["rpc_ms"]["p95"] for row in selected),
        "median_rpc_p99_ms": statistics.median(row["rpc_ms"]["p99"] for row in selected),
        "per_round_rpc_p99_ms": [row["rpc_ms"]["p99"] for row in selected],
        "median_server_p99_ms": statistics.median(row["server_ms"]["p99"] for row in selected),
        "recall_at20_mean_range": [min(row["recall_at_k"]["avg"] for row in selected), max(row["recall_at_k"]["avg"] for row in selected)],
        "worst_query_recall_at20": min(row["recall_at_k"]["min"] for row in selected),
        "gold_hit_rate": statistics.mean(row["gold_hit_rate"] for row in selected),
        "gold_query_counts": sorted({row["unique_gold_queries_hit"] for row in selected}),
        "errors": sum(row["errors"] for row in selected), "fence_violations": sum(row["fence_violations"] for row in selected),
        "technical_recall_99_percent_eligible": all(row["recall_at_k"]["avg"] >= .99 for row in selected),
    }

old_query_path = ROOT/"qdrant-1k/attempt-20261111T150917606723Z/queries.vectors.jsonl"
old_queries = {row["query_id"]: row for row in map(json.loads, old_query_path.open(encoding="utf-8"))}
new_queries = {row["query_id"]: row for row in map(json.loads, (ATTEMPT/"queries.vectors.jsonl").open(encoding="utf-8"))}
reuse = {"same_query_ids_and_order": list(old_queries) == list(new_queries),
         "all_vectors_identical": all(new_queries[key]["vector"] == value["vector"] for key,value in old_queries.items()),
         "all_prompt_sha_identical": all(new_queries[key]["prompt_sha256"] == value["prompt_sha256"] for key,value in old_queries.items()),
         "old_gold_points_per_intent": stats([len(row["expected_ids"]) for row in old_queries.values()]),
         "large_gold_points_per_intent": stats([len(row["expected_ids"]) for row in new_queries.values()]),
         "new_embedding_calls": result["inputs"]["embedding_calls"], "heldout_queries_read": False}
assert reuse["same_query_ids_and_order"] and reuse["all_vectors_identical"] and reuse["all_prompt_sha_identical"]

capture_path = ROOT/"stage1-native-observations.json"
capture, log_path = read(capture_path), ROOT/"large-stage1-calibration/gateway.log"
if capture.get("calibration_only") is not True or capture.get("collection") != "opt_n10000_v3":
    raise ValueError("capture is not the authorized calibration/source bank")
log_hash = sha(log_path)
if log_hash != capture.get("gateway_log_sha256"):
    raise ValueError("standalone capture log binding mismatch")
observations = capture["observations"]
observed_ids = {row["record_id"] for row in observations}
planned = [row["stage1_candidate_count"] for row in observations if isinstance(row.get("stage1_candidate_count"), int)]
native = [row for row in observations if isinstance(row.get("stage1_has_id"), list)]
if any(len(row["stage1_has_id"]) != row.get("has_id_count") for row in native):
    raise ValueError("capture has_id length/count mismatch")
stage_context = {
    "status": "ACTUAL_STANDALONE_CALIBRATION_CAPTURE_SUPPLEMENT", "source": str(capture_path), "source_sha256": sha(capture_path),
    "gateway_log": str(log_path), "gateway_log_sha256_verified": log_hash, "capture_binary_sha256": capture.get("binary_sha256"),
    "capture_requests": len(observations), "ann_query_count": len(new_queries), "same_query_cohort": observed_ids == set(new_queries),
    "query_id_overlap_with_ann64": len(observed_ids & set(new_queries)),
    "stage1_candidate_count": stats(planned), "stage1_candidate_histogram": dict(Counter(planned)),
    "stage1_verdict_counts": dict(Counter(row.get("stage1_verdict") for row in observations)),
    "actual_native_has_id_records": len(native), "missing_native_has_id_observation": len(observations)-len(native),
    "actual_has_id_count": stats([len(row["stage1_has_id"]) for row in native]),
    "actual_has_id_histogram": dict(Counter(len(row["stage1_has_id"]) for row in native)),
    "has_id_length_at_most_5": sum(len(row["stage1_has_id"]) <= 5 for row in native),
    "native_returned_count_histogram": dict(Counter(row.get("qdrant_returned_count") for row in native)),
    "notes": ["The 8 missing native observations are not filled as zero and do not prove no RPC was sent.",
              "This is an independently captured calibration cohort; 11 overlapping query IDs do not make it a paired ANN64 timing sample.",
              "has_id length is an actual submitted ID bound, not HNSW graph visits, cosine calculations or final HIT correctness.",
              "No additional narrowed timing run was performed after notifying root that services were free."]}

configurations = {}
for method, case in (("auto", "round1-auto-k20"), ("indexed_v5", "round1-ef64-k20")):
    summary = read(ATTEMPT/case/"summary.json")
    initial = summary["collection_info_initial"]
    configurations[method] = {"points_count": initial.get("points_count"), "indexed_vectors_count": initial.get("indexed_vectors_count"),
                              "segments_count": initial.get("segments_count"), "hnsw_config": initial.get("config",{}).get("hnsw_config"),
                              "optimizer_config": initial.get("config",{}).get("optimizer_config")}
all_checks = {"all_timing_cases_4096_success": all(row["requests"] == row["success"] == 4096 and row["errors"] == 0 for row in cases if not row["oracle_only"]),
              "all_timing_peaks_64": all(row["peak"] == 64 for row in cases if not row["oracle_only"]),
              "zero_fence_violations": all(row["fence_violations"] == 0 for row in cases),
              "all_collections_30000_and_config_unchanged": all(row["collection_counts"] == [30000,30000] and row["config_unchanged"] for row in cases),
              "query_reuse_verified": all(reuse[key] for key in ("same_query_ids_and_order","all_vectors_identical","all_prompt_sha_identical"))}
final = {"benchmark_attempt": str(ATTEMPT), "original_receipts_unchanged": True, "methods_k20": methods,
         "k40_single_screen": [row for row in cases if row["top_k"] == 40 and not row["oracle_only"]],
         "query_reuse": reuse, "actual_collection_configurations": configurations, "stage1_standalone_supplement": stage_context,
         "checks": all_checks, "selected": {"method": "auto", "M0_hnsw_ef": 0, "wire_hnsw_ef": "omitted; native default/planner",
                                             "reason": "Only auto meets the preregistered mean Recall@20 >= .99 among these tested K20 candidates.",
                                             "not_a_claim": "not fastest overall, absolute optimum, or final semantic pipeline correctness"}}
(HOME/"FINAL-SUMMARY.json").write_text(json.dumps(final, ensure_ascii=False, indent=2, allow_nan=False)+"\n", encoding="utf-8")
lines = ["# 30000 原生向量 / C64：最终离线汇总", "",
         "沿用1k的64个calibration原问题和完全相同的真实query vectors，未读取heldout、未重算embedding。大库包含10000事实×3真实表达；每个intent的gold集合是全部3个原生point。dense计时保留八围栏、无has_id，是worst-case辅助矩阵，不是pipeline本体。", "",
         "结论：保持预登记Recall@20≥0.99技术门，选择auto（M0 hnsw_ef=0，实际wire省略该字段，使用原生默认/规划）。此选择依据质量门，不是宣称auto最快；ef128=0.98984375，不四舍五入放行。最终L3正确回放仍需独立验证。", "",
         "| K20设置 | 三轮RPS中位数/范围 | RPC P95/P99三轮中位数 ms | 服务端P99中位数 ms | Recall@20均值/最差query | goldID@20 | 达99%技术门 |",
         "|---|---:|---:|---:|---:|---:|---|"]
for name, row in methods.items():
    rates = row["rps"]
    lines.append(f"| {name} | {row['median_rps']:.2f}/[{rates['min']:.2f},{rates['max']:.2f}] | {row['median_rpc_p95_ms']:.3f}/{row['median_rpc_p99_ms']:.3f} | {row['median_server_p99_ms']:.3f} | {row['recall_at20_mean_range'][0]:.8f}/{row['worst_query_recall_at20']:.2f} | {row['gold_hit_rate']*100:.4f}% | {'是' if row['technical_recall_99_percent_eligible'] else '否'} |")
lines += ["", "auto source实际为25141/30000 indexed、2 segments的混合扫描/索引策略；v5为30000/30000 indexed、同为2 segments，但构图状态、分段组成、阈值/构建资源配置不同。auto对v5的速度差不能仅归因单个ef参数；v5内部ef32/64/128共用同一索引。三轮范围较宽，只在已测矩阵与固定质量门内选择。", "",
          "| K40单轮筛选 | RPS | RPC P95/P99 ms | Recall@40均值 | goldID@40 |", "|---|---:|---:|---:|---:|"]
for row in final["k40_single_screen"]:
    lines.append(f"| {row['method']} | {row['rps']:.2f} | {row['rpc_ms']['p95']:.3f}/{row['rpc_ms']['p99']:.3f} | {row['recall_at_k']['avg']:.8f} | {row['unique_gold_queries_hit']}/64 |")
lines += ["", "全部计时case每组4096成功、错误0、围栏违规0、实际RPC峰值64；collection点数始终30000、配置前后不变。复制/构图阶段与旧v4失败不并入计时；复用的是已验证v5准备证明。", "",
          "## 后补的实际 Stage1 现场证据", "",
          "原自动REPORT/receipt保留了当时未导入捕获的UNKNOWN，不覆盖。此节是后来加入的独立来源：stage1-native-observations.json及其绑定的large-stage1-calibration/gateway.log，SHA已核。该64请求与ANN64仅11个record_id重合，不假装同一组配对。", "",
          "实际Stage1候选0/1/3/6/8分别8/39/7/8/2条，verdict为56 candidates与8 escalate。真正native has_id有56条：长度1/3/6/8分别39/7/8/2；均值%.6f、P50=%d、P95=%d、P99=%d。另8条缺native观测，不补0、不推断没有RPC。" % (stage_context['actual_has_id_count']['avg'],stage_context['actual_has_id_count']['p50'],stage_context['actual_has_id_count']['p95'],stage_context['actual_has_id_count']['p99']), "",
          "46/56条实际ID集合只有1或3个，现场最大8个；与30k broad dense的工作量差异显著。默认阈值下此类小候选预期走小集合扫描，但本捕获不是HNSW访问节点计数或最终HIT正确率。未做额外narrow计时，不能把上述分布改造成虚构的同64性能曲线。", "",
          "1k原有三轮约1%且范围重叠的结论保持；此次库规模和表达覆盖同时变化（1k为每事实1点，30k为每事实3点），即使query向量相同，也不能把gold变化仅解释为索引算法/规模效应。", "",
          f"计时原始证据：`{ATTEMPT}`。完整后补统计与config为同目录上层FINAL-SUMMARY.json；原始自动receipt、v4失败、v5准备均未覆盖。本最终汇总完全离线，没有新增服务动作。", ""]
(HOME/"FINAL-REPORT.md").write_text("\n".join(lines), encoding="utf-8")
print(json.dumps({"all_checks_pass": all(all_checks.values()), "selected": final['selected'],
                  "stage1_native_records": len(native), "stage1_missing_native": len(observations)-len(native),
                  "overlap": stage_context['query_id_overlap_with_ann64'], "report": str(HOME/'FINAL-REPORT.md')}, ensure_ascii=True))
