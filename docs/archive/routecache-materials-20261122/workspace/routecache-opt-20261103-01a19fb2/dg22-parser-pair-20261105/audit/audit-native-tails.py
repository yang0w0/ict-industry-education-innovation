"""Read-only join of the 169 controlled recovery IDs and native D4/D5 tails."""
from pathlib import Path
import csv
import gzip
import hashlib
import json
from collections import Counter, defaultdict

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]
MAIN = ROOT / "dg22-cache-c30-infra2-20261105/results-recovery-01"
FUNCTION = ROOT / "pf30v2/analysis/paired-recovery"
C6_P99 = 455.778531


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    p = Path(path)
    with (gzip.open(p, "rt", encoding="utf-8") if p.suffix == ".gz" else p.open(encoding="utf-8")) as stream:
        return json.load(stream)


def csv_read(path):
    return list(csv.DictReader(Path(path).open(encoding="utf-8-sig")))


def write_json(name, value):
    (OUT / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_csv(name, rows):
    assert rows
    with (OUT / name).open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        for row in rows:
            writer.writerow({k: json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else "UNKNOWN" if v is None else v for k, v in row.items()})


def gateway_log(path):
    result = {}
    for line_no, line in enumerate(gzip.open(path, "rt", encoding="utf-8"), 1):
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if row.get("request_id"):
            assert row["request_id"] not in result
            result[row["request_id"]] = (line_no, row)
    return result


def raw_packets(path):
    result = {}
    for line_no, line in enumerate(gzip.open(path, "rt", encoding="utf-8"), 1):
        row = json.loads(line)
        meta = row["metadata"]
        identity = meta["x_request_id"]
        first = last = None
        for response in row["responses"]:
            for packet in response.get("packets") or []:
                if packet.get("name") != "data" or packet.get("value", "").strip() == "[DONE]":
                    continue
                value = json.loads(packet["value"])
                for choice in value.get("choices") or []:
                    content = (choice.get("delta") or {}).get("content") or (choice.get("message") or {}).get("content")
                    if isinstance(content, str) and content:
                        first = response["perf_ns"] if first is None else first
                        last = response["perf_ns"]
        assert first is not None and identity not in result
        result[identity] = {"line": line_no, "fixed_input_id": meta["conversation_id"],
                            "start_perf_ns": row["start_perf_ns"], "first_content_perf_ns": first,
                            "last_content_perf_ns": last, "client_request_start_wall_ns": meta.get("request_start_ns"),
                            "query": row["payload"]["messages"][-1]["content"]}
    return result


def classify_scope(identity, recovered, all_tested):
    return "CONTROLLED_RECOVERED_169" if identity in recovered else "CONTROLLED_TESTED_NOT_RECOVERED" if identity in all_tested else "OUTSIDE_297_FUNCTION_INPUTS"


def subset_summary(rows):
    queue = [r["backend_queue_wall_ms"] for r in rows if r["backend_queue_wall_ms"] is not None]
    return {"requests": len(rows), "cohort_cache_status": dict(Counter(r["cohort"] + "/" + r["cache_status"] for r in rows)),
            "functional_scope": dict(Counter(r["functional_input_scope"] for r in rows)),
            "semantic_gate": dict(Counter(r["native_semantic_reason"] for r in rows)),
            "backend": dict(Counter(r["actual_backend_id"] for r in rows)),
            "decode_guard_phase": dict(Counter(r["decode_guard_phase"] for r in rows)),
            "backend_queue_observed": len(queue), "backend_queue_positive": sum(x > 0 for x in queue),
            "backend_queue_min_ms": min(queue) if queue else None, "backend_queue_max_ms": max(queue) if queue else None,
            "native_candidate_ids_unknown": sum(r["native_candidate_point_ids"] is None for r in rows)}


def main():
    paired_path = FUNCTION / "paired-recovery.csv"
    functional_path = FUNCTION / "functional-recovery.json"
    pairs = csv_read(paired_path)
    functional = read(functional_path)
    recovered = {r["input_id"] for r in pairs if r["classification"] == "RECOVERED_CORRECT_HIT"}
    tested = {r["input_id"] for r in pairs}
    assert len(pairs) == 544 and len(recovered) == 169 and len(tested) == 297
    assert functional["classification"]["RECOVERED_CORRECT_HIT"] == 318
    assert functional["unique_recovered_in_any_occurrence"] == functional["unique_recovered_in_every_occurrence"] == 169
    functional_by_id = defaultdict(list)
    for row in pairs:
        functional_by_id[row["input_id"]].append(row)
    manifest = {str(p): digest(p) for p in [paired_path, functional_path, Path(__file__)]}
    id_hash = hashlib.sha256(("\n".join(sorted(recovered)) + "\n").encode()).hexdigest()
    write_json("functional-baseline.json", {"historical_opportunity_occurrences": 544, "controlled_recovered_occurrences": 318,
        "controlled_fixed_input_IDs": 297, "controlled_recovered_fixed_input_IDs": 169,
        "sorted_recovered_ID_list_sha256": id_hash, "recovered_input_IDs": sorted(recovered),
        "source_sha256": {str(p): digest(p) for p in [paired_path, functional_path]},
        "scope": "Frozen controlled four-prime C1 result. Never an observed parser-patched native result."})
    joined = {}
    all_selected = []
    summaries = []
    for arm, expected_n in [(4, 2007), (5, 2159)]:
        arm_dir = MAIN / f"arm-{arm:02}"
        batch = ROOT / f"dgci230/a{arm:02}/batches/c030-gateway"
        requests_path = arm_dir / "requests.csv"
        logs_path = batch / "native/gateway.stdout.log.gz"
        raw_path = batch / "artifacts/profile_export_raw.jsonl.gz"
        cost_path = batch / "backend-cost-verification.json.gz"
        requests = csv_read(requests_path)
        assert len(requests) == expected_n
        logs = gateway_log(logs_path)
        packets = raw_packets(raw_path)
        cost = read(cost_path)
        costs = {r["request_id"]: (i, r) for i, r in enumerate(cost["requests"])}
        stage_path = arm_dir / "request-stage-index.jsonl.gz"
        stage_index = {r["request_id"]: r for r in map(json.loads, gzip.open(stage_path, "rt", encoding="utf-8"))}
        threshold = 479.0 if arm == 4 else C6_P99
        mapping = []
        tail = []
        above479 = []
        selected = []
        for csv_line, request in enumerate(requests, 2):
            identity = request["label_id"]
            ttft = float(request["ttft_ms"])
            if identity not in recovered and ttft <= threshold and ttft <= 479.0:
                continue
            rid = request["response_request_id"]
            log_line, event = logs[rid]
            packet = packets[request["client_uuid"]]
            assert packet["fixed_input_id"] == identity and packet["start_perf_ns"] == int(request["start_perf_ns"])
            actual_ttft = (packet["first_content_perf_ns"] - packet["start_perf_ns"]) / 1e6
            assert abs(actual_ttft - ttft) < 1e-8
            assert hashlib.sha256(packet["query"].encode()).hexdigest() == request["text_sha256"]
            cost_index, c = costs[rid]
            mock_stages = c["raw_stage_records"]
            assert c["Do_calls"] == 1 and len(mock_stages) == 1 and c["statuses"] == ["completed"]
            backend = mock_stages[0]
            assert backend["backend_id"] == event["backend_id"]
            assert request["cache_status"] == event["cache_status"] == "MISS"
            guard = event.get("decode_guard_decision") or {}
            observation = event.get("gateway_observation") or {}
            first_visible = observation.get("upstream_first_visible") or {}
            downstream = observation.get("downstream_first_visible_flush_return") or {}
            functional_cases = [{"old_arm": int(f["arm"]), "historical_case_response_id": f["response_request_id"],
                "classification": f["classification"], "patched_reason": f["patched_reason"],
                "controlled_actual_point_id": f["patched_selected_point_id"], "controlled_score": f["patched_score"],
                "controlled_margin": f["patched_margin"]} for f in functional_by_id.get(identity, [])]
            row = {"native_arm": arm, "configuration": "D/DG22/full-cache/original-parser", "arm_full_denominator": expected_n,
                "fixed_input_id": identity, "native_gateway_request_id": rid, "native_client_uuid": request["client_uuid"],
                "query": packet["query"], "query_sha256": request["text_sha256"], "cohort": request["cohort"],
                "cache_status": request["cache_status"], "cache_layer": request["layer"], "native_TTFT_first_body_ms": ttft,
                "above_479_ms": ttft > 479, "above_arm_specific_guard_ms": ttft > threshold,
                "arm_specific_guard_ms": threshold, "functional_input_scope": classify_scope(identity, recovered, tested),
                "controlled_function_cases": functional_cases,
                "native_semantic_reason": event.get("semantic_reason", "UNKNOWN"),
                "native_stage1_verdict": event.get("request_execution_stage1_verdict", "UNKNOWN"),
                "native_candidate_point_ids": None, "native_selected_point_id": None, "native_semantic_score": None,
                "native_semantic_margin": None, "native_point_scope": "MISS has no replay; retrieval candidate IDs/scores not exposed by frozen gateway",
                "native_semantic_query_ms": event.get("semantic_query_ms"),
                "actual_Do_calls": c["Do_calls"], "actual_Mock_records": c["observed_Mock_records"], "actual_backend_id": event["backend_id"],
                "backend_queue_wall_ms": backend.get("queue_wall_ms"), "backend_prefill_wall_ms": backend.get("prefill_wall_ms"),
                "backend_prefill_end_elapsed_ms": backend.get("prefill_end_elapsed_ms"),
                "backend_first_content_elapsed_ms": backend.get("first_content_elapsed_ms"),
                "backend_prefill_end_to_first_content_ms": backend["first_content_elapsed_ms"] - backend["prefill_end_elapsed_ms"],
                "backend_decode_wall_ms": backend.get("decode_wall_ms"), "backend_generation_done_elapsed_ms": backend.get("generation_done_elapsed_ms"),
                "backend_remote_whole_lifetime_ms": c.get("precise_remote_lifetime_ms"),
                "gateway_handler_enter_unix_ns": event.get("handler_enter_unix_ns"),
                "gateway_upstream_first_visible_unix_ns": first_visible.get("unix_ns"),
                "gateway_downstream_first_visible_flush_unix_ns": downstream.get("unix_ns"),
                "gateway_handler_to_first_visible_ms": event.get("first_visible_ttft_ms"),
                "gateway_before_first_dispatch_ms": stage_index[rid].get("gateway_before_first_dispatch_ms"),
                "gateway_dispatch_to_first_visible_ms": stage_index[rid].get("selection_to_first_visible_body_ms"),
                "native_start_perf_ns": packet["start_perf_ns"], "native_first_content_perf_ns": packet["first_content_perf_ns"],
                "native_last_content_perf_ns": packet["last_content_perf_ns"],
                "decode_guard_phase": guard.get("phase", "UNKNOWN"), "decode_guard_redirected": guard.get("redirected"),
                "decode_guard_reason": guard.get("reason"),
                "decode_guard_visible_node_samples": [{k: node.get(k) for k in ["instance_id", "FitSamples", "CalibrationSamples", "supported"]} for node in guard.get("nodes", [])],
                "native_requests_csv": str(requests_path), "native_requests_csv_line": csv_line,
                "gateway_log": str(logs_path), "gateway_log_line": log_line,
                "raw_native_packets": str(raw_path), "raw_native_packets_line": packet["line"],
                "backend_cost_evidence": str(cost_path), "backend_cost_request_index": cost_index,
                "UNKNOWN_fields": ["native_candidate_point_ids", "native_semantic_score", "native_semantic_margin", "precise_remote_whole_lifetime"],
                "counterfactual_parser_native_HIT_or_latency": "NOT_MEASURED"}
            selected.append(row)
            if identity in recovered:
                mapping.append(row)
                joined[(arm, identity)] = row
            if ttft > threshold:
                tail.append(row)
            if ttft > 479:
                above479.append(row)
        assert len(mapping) == 169 and len({r["fixed_input_id"] for r in mapping}) == 169
        remaining = [r for r in tail if r["fixed_input_id"] not in recovered]
        assert len(tail) == (28 if arm == 4 else 47)
        assert len(remaining) == (27 if arm == 4 else 46)
        assert len(above479) == (28 if arm == 4 else 17)
        write_csv(f"d{arm:02}-169-input-mapping.csv", mapping)
        write_csv(f"d{arm:02}-arm-guard-tail.csv", tail)
        write_csv(f"d{arm:02}-absolute-479-tail.csv", above479)
        write_csv(f"d{arm:02}-remaining-{len(remaining)}.csv", remaining)
        all_selected += selected
        summaries.append({"native_arm": arm, "all_requests": expected_n, "guard_ms": threshold,
            "mapping_169": subset_summary(mapping), "arm_specific_tail": subset_summary(tail),
            "absolute_479_tail": subset_summary(above479), "remaining_after_removing_recovered_169_IDs": subset_summary(remaining),
            "overlap_169_and_arm_specific_tail": [{"fixed_input_id": r["fixed_input_id"], "request_id": r["native_gateway_request_id"],
                                                    "TTFT_ms": r["native_TTFT_first_body_ms"]} for r in tail if r["fixed_input_id"] in recovered]})
        for p in [requests_path, logs_path, raw_path, cost_path, stage_path]:
            manifest[str(p)] = digest(p)
    side_by_side = [{"fixed_input_id": identity, "d04_request_id": joined[(4, identity)]["native_gateway_request_id"],
        "d05_request_id": joined[(5, identity)]["native_gateway_request_id"],
        "d04_cache_status": joined[(4, identity)]["cache_status"], "d05_cache_status": joined[(5, identity)]["cache_status"],
        "d04_TTFT_ms": joined[(4, identity)]["native_TTFT_first_body_ms"], "d05_TTFT_ms": joined[(5, identity)]["native_TTFT_first_body_ms"],
        "d04_over479": joined[(4, identity)]["above_479_ms"], "d05_over479": joined[(5, identity)]["above_479_ms"],
        "d05_over_C6_P99": joined[(5, identity)]["above_arm_specific_guard_ms"]} for identity in sorted(recovered)]
    write_csv("169-input-cross-arm.csv", side_by_side)
    with (OUT / "request-evidence.jsonl.gz").open("wb") as raw:
        with gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as stream:
            for row in all_selected:
                stream.write((json.dumps(row, ensure_ascii=False) + "\n").encode())
    write_json("summary.json", {"controlled_baseline": {"318_of_544": 318, "recovered_IDs_of_297": 169, "ID_list_sha256": id_hash},
        "native_arms": summaries, "new_business_requests": 0, "parser_or_frozen_files_changed": False,
        "limits": ["Original-parser native observations only; controlled 318/544 cannot be added to native HIT counts.",
                   "The D4 27 and D5 46 tails use different thresholds; D5 >479 is separately 17.",
                   "Native candidate IDs/scores/margins are UNKNOWN, not copied from C1 functionality.",
                   "Backend queue/prefill/first-content intervals come from the same actual Mock stage record; remote whole lifecycle remains unknown."]})
    write_json("evidence-sha256.json", manifest)
    text = """# 169个恢复输入与原生D两臂慢尾核对

原受控功能基线保持318/544次正确恢复、169/297个输入ID；来源CSV/JSON和169列表SHA见functional-baseline.json。169个ID在原生D④/D⑤均各出现一次，当时全部MISS，各有一次真实完成回源。没有运行补丁原生负载，也没有更改解析。

|口径|超线请求|与169输入交集|其余|
|---|---:|---:|---:|
|D④首正文TTFT >479ms|28|1|27|
|D⑤首正文TTFT >配对C⑥ P99=455.778531ms|47|1|46|
|D⑤首正文TTFT >479ms|17|0|17|

前两种口径的交集均只有MX1-REPEAT-000016：D④ req_1793875565618_37_57e739f3=536.8239ms；D⑤ req_1793875762457_37_ce317e99=475.8579ms。D⑤此条没有超过479ms，不能把46写成“超过479ms的其余请求”。

其余27条=12 NEW/MISS+15 REPEAT/MISS，均不在297个功能输入中；gate为missing_slot12、low_margin11、admission3、target_mismatch1，实际mock-b25/mock-a2，实际后端排队大于0仅2条。

其余46条=9 NEW/MISS+37 REPEAT/MISS，其中1条在297集合但功能未恢复，另外45条未在该功能集合测试；gate为low_margin22、missing_slot10、target_mismatch7、admission5、low_score2，实际均mock-b，后端queue_wall_ms全部0。不能把所有慢尾归因于后端队列。

逐请求CSV保留实际cache状态、semantic_reason、Stage1结论、Do、节点、Mock队列/预填充/首正文、客户端原始首正文perf时间及网关首可见绝对时间。native候选point/score/margin未由冻结网关暴露，明确UNKNOWN；C1实际pointID只在controlled_function_cases列单独列出，不能冒充原生候选。后端prefill-end到first-content差是同一Mock记录单调边界差，不是总体P99相减，也不声称真实模型token生成加速。

请求表ttft_ms由首个非空SSE正文时间减客户端start_perf_ns直接复核，所有记录匹配。formal原生TTFT P99沿用原AIPerf导出算法；本审计不通过截齐、删除这些请求或假设变为HIT重算胜负。
"""
    (OUT / "AUDIT.md").write_text(text, encoding="utf-8")
    print(json.dumps({"recovered_IDs": 169, "mapping_rows": 338, "selected_evidence_rows": len(all_selected),
                      "arms": summaries}, ensure_ascii=False))


if __name__ == "__main__":
    main()
