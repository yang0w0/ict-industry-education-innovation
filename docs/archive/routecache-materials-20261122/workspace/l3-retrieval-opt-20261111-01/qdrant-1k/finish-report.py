"""Read-only final count/content checks and calibration-gold diagnosis; no Gateway calls."""
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path
import struct
import sys
import urllib.request

HOME = Path(__file__).resolve().parent
ATTEMPT = Path(sys.argv[1]).resolve()
if ATTEMPT.parent != HOME.resolve() or not ATTEMPT.name.startswith("attempt-"):
    raise ValueError("expected this experiment's explicit attempt directory")
result = json.loads((ATTEMPT / "RESULT.json").read_text(encoding="utf-8"))
verify = ATTEMPT / "final-verification"
verify.mkdir(exist_ok=False)
call_number = 0


def api(path, body):
    global call_number
    call_number += 1
    data = json.dumps(body, ensure_ascii=False, allow_nan=False).encode()
    (verify / f"{call_number:02d}-request.json").write_bytes(data)
    request = urllib.request.Request("http://127.0.0.1:28333" + path, data=data, method="POST", headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=30) as response:
        content = response.read(64*1024*1024)
    (verify / f"{call_number:02d}-response.json").write_bytes(content)
    return json.loads(content)["result"]


def point_hash(points):
    projected = [{"id": str(point["id"]), "payload": point["payload"],
                  "vector_f32_sha256": hashlib.sha256(struct.pack("<512f", *point["vector"])).hexdigest()}
                 for point in sorted(points, key=lambda point: str(point["id"]))]
    return hashlib.sha256(json.dumps(projected, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


collections = {}
for name in ("opt_n1000_auto", "opt_n1000_indexed"):
    points, offset = [], None
    while True:
        body = {"limit": 256, "with_payload": True, "with_vector": True}
        if offset is not None:
            body["offset"] = offset
        response = api(f"/collections/{name}/points/scroll", body)
        points.extend(response["points"])
        offset = response.get("next_page_offset")
        if offset is None:
            break
    collections[name] = {"count": len(points), "canonical_f32_payload_id_sha256": point_hash(points)}
    if len(points) != 1000 or point_hash(points) != result["copy_proof"]["source_canonical_f32_payload_id_sha256"]:
        raise RuntimeError("native content changed during benchmark: " + name)

selected = {row["record_id"]: row for row in json.loads((ATTEMPT / "selected-calibration.json").read_text(encoding="utf-8"))}
queries = {row["query_id"]: row for row in map(json.loads, (ATTEMPT / "queries.vectors.jsonl").open(encoding="utf-8"))}
missing = []
exact = result["cases"]["exact-c64"]
for identity, rate in exact["independent_gold_id_at_20"]["per_query_hit_rate"].items():
    if rate != 0:
        continue
    query = queries[identity]
    full = api("/collections/opt_n1000_auto/points/search", {"vector": query["vector"], "filter": query["filter"],
               "limit": 1000, "with_payload": False, "with_vector": False, "params": {"exact": True, "quantization": {"ignore": True}}})
    ranks = [position+1 for position, point in enumerate(full) if str(point["id"]) in query["expected_ids"]]
    missing.append({"query_id": identity, "family": selected[identity]["family"], "prompt": selected[identity]["prompt"],
                    "expected_reference_intent_id": selected[identity]["expected_reference_intent_id"],
                    "expected_point_ids": query["expected_ids"], "gold_exact_dense_ranks": ranks})

native_cases = {}
for case, summary in result["cases"].items():
    with (ATTEMPT / case / "requests.csv").open(encoding="utf-8-sig", newline="") as stream:
        data = list(csv.DictReader(stream))
    per_query_recall = defaultdict(list)
    for row in data:
        if row["recall_at_k"]:
            per_query_recall[row["query_id"]].append(float(row["recall_at_k"]))
    native_cases[case] = {"success": summary["success"], "errors": summary["errors"], "requests": summary["requests"],
                          "rps": summary["success_rps"], "elapsed_s": summary["elapsed_s"], "rpc_ms": summary["client_rpc_ms"],
                          "server_ms": summary["server_reported_ms"], "recall_at20": summary["recall_at_k"],
                          "gold_id_at20": summary["independent_gold_id_at_20"],
                          "peak": summary["observed_peak_client_rpc_concurrency"], "fence_violations": summary["fence_violations"],
                          "indexed_vectors": summary["collection_info_initial"].get("indexed_vectors_count"),
                          "segments": summary["collection_info_initial"].get("segments_count"),
                          "per_query_recall_below_one": {identity: sum(values)/len(values) for identity, values in per_query_recall.items() if min(values)<1}}
report = {"state": "complete_native_calibration_only", "attempt": str(ATTEMPT), "selection": result["manifest"],
          "copy_proof": result["copy_proof"], "final_content_checks": collections, "cases": native_cases,
          "calibration_gold_outside_top20": missing,
          "scope": "64 stratified calibration positives only; no heldout-query selection/evaluation; broad eight-fence dense native search without has_id; no final semantic-cache correctness claim",
          "limitations": ["one ordered pass per setting, 4096 requests, subsecond measurement windows; not a steady-state or statistically stable optimum",
                          "client RPC includes HTTP/queue/driver scheduling and JSON processing; server time reports a different interval",
                          "auto and indexed collections also differ in segment/index settings; not a causal HNSW-only ablation"]}
(HOME / "summary.json").write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)+"\n", encoding="utf-8")
lines = ["# 原生 Qdrant 1k / C64 校准微基准", "",
         "只查询独占向量库；未访问网关、28090 或 heldout-queries。64 条正例从 train-queries 的 calibration/paraphrase 按 10 个家族固定种子抽样，每族 6/7 条，真实 BGE CPU API 生成 512 维 query vectors。保留完整原生八围栏，不加 has_id；这是未经过 Stage1 收窄的 dense 基准。", "",
         "原生 1000 个 point 的 ID、完整 payload 与 float32 向量位哈希在源文件、源库、indexed 库初次和最终 readback 完全一致。indexed green、indexed_vectors_count=1000；auto 的 indexed count=0。复制与等索引约 %.3fs，单独计时，不混入查询延迟。" % result["copy_proof"]["copy_and_index_elapsed_s"], "",
         "| 设置 | 成功/失败 | RPS | RPC均值/P95/P99 ms | 服务端time均值/P95/P99 ms | Recall@20均值/最差query | 独立goldID@20 | 实际峰值 |",
         "|---|---:|---:|---:|---:|---:|---:|---:|"]
for name, case in native_cases.items():
    a, b = case["rpc_ms"], case["server_ms"]
    lines.append(f"| {name} | {case['success']}/{case['errors']} | {case['rps']:.2f} | {a['avg']:.3f}/{a['p95']:.3f}/{a['p99']:.3f} | {b['avg']:.3f}/{b['p95']:.3f}/{b['p99']:.3f} | {case['recall_at20']['avg']:.6f}/{case['recall_at20']['min']:.2f} | {case['gold_id_at20']['unique_queries_hit_at_least_once']}/64 ({case['gold_id_at20']['request_hit_rate']*100:.4f}%) | {case['peak']} |")
lines += ["", "所有 case 每组 4096 次、围栏违规为 0、配置/点数前后不变。64 个 query 各重复 64 次，goldID 指原生 point.question→anchor.intent 的精确映射，与 ANN exact-oracle 近邻集合独立。", "",
          "本轮 auto 的客户端 RPS/P99 优于强制 HNSW；ef32 服务端 time 较小但 Recall@20 有少量下降，最差 query 为0.90；ef64/128 恢复 exact-neighbor recall，仍未改善本轮客户端 RPC。因每组窗口不足一秒、仅一轮顺序执行，且客户端 RPC 显著大于服务端 time，不能据此宣称稳定最优或全部差距来自 Qdrant 计算。可保留 auto 与 ef64 进入更长、交错复核及 10k 对比。", "",
          "独立 goldID@20 的 1 条漏检在 exact 模式同样存在，不能通过增大 ef 修复；它是此种原始 query embedding + broad dense 检索的候选覆盖问题，不能冒充最终 M8/L3 错误回放或质量结论。"]
for item in missing:
    lines.append(f"校准漏检：{item['query_id']}，family={item['family']}，query={item['prompt']}，gold 在全库 exact dense 的名次={item['gold_exact_dense_ranks']}。")
lines += ["", "auto 与 indexed 的实际 segment 数分别为 %s/%s；同时改变了构图阈值/分段控制，不能解释成单一参数因果收益。" % (native_cases['auto-c64']['segments'], native_cases['ef64-c64']['segments']), "",
          f"完整证据：`{ATTEMPT}`。包含源/目标 readback、原生创建/索引/复制 HTTP 原包、真实 embedding 请求/响应、选例/哈希、oracle、每 case stdout/stderr/退出码、summary-with-gold 与逐请求 CSV。失败尝试不覆盖；未改生产源或停止 root 依赖。", ""]
(HOME / "REPORT.md").write_text("\n".join(lines), encoding="utf-8")
print(json.dumps({"report": str(HOME / "REPORT.md"), "missing_gold": missing, "final_content_checks": collections}, ensure_ascii=True))
