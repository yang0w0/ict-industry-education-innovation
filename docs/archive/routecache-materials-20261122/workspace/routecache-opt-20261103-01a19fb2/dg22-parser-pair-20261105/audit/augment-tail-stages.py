"""Additional read-only per-node stage summaries; never changes native data."""
from pathlib import Path
import csv
import hashlib
import json
import math
import statistics

OUT = Path(__file__).resolve().parent
BASE = OUT.parents[1]
DOC = Path(json.loads((BASE / "dg22-cache-c30-followup-20261105/parser/source-binding.json").read_text(encoding="utf-8"))["source_root"]) / "docs/interfaces/mock-backend.md"
FIELDS = ["native_TTFT_first_body_ms", "native_semantic_query_ms", "gateway_before_first_dispatch_ms",
          "backend_queue_wall_ms", "backend_prefill_wall_ms", "backend_prefill_end_to_first_content_ms",
          "backend_first_content_elapsed_ms", "gateway_dispatch_to_first_visible_ms"]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def dist(values):
    values = sorted(values)
    return {"n": len(values), "min": min(values), "median": statistics.median(values),
            "p95_nearest_rank": values[math.ceil(len(values) * .95) - 1],
            "p99_nearest_rank": values[math.ceil(len(values) * .99) - 1], "max": max(values)}


def main():
    rows = []
    manifests = {str(DOC): sha(DOC)}
    for arm, name in [(4, "d04-remaining-27.csv"), (5, "d05-remaining-46.csv")]:
        path = OUT / name
        data = list(csv.DictReader(path.open(encoding="utf-8-sig")))
        manifests[str(path)] = sha(path)
        for backend in ["ALL", "mock-a", "mock-b"]:
            subset = data if backend == "ALL" else [x for x in data if x["actual_backend_id"] == backend]
            if not subset:
                continue
            for field in FIELDS:
                values = [float(x[field]) for x in subset if x[field] not in {"", "UNKNOWN"}]
                if values:
                    rows.append({"native_arm": arm, "subset": f"remaining-{len(data)}", "backend": backend,
                                 "field": field, "unit": "ms", **dist(values)})
    argv_evidence = []
    for arm in [4, 5]:
        lifecycle = BASE / f"dgci230/a{arm:02}/c030/nt/lifecycle.jsonl"
        events = [(i, json.loads(line)) for i, line in enumerate(lifecycle.open(encoding="utf-8"), 1)]
        manifests[str(lifecycle)] = sha(lifecycle)
        for role, node in [("mock", "mock-a"), ("mock-slow", "mock-b")]:
            prepared_line, prepared = next((i, e) for i, e in events if e.get("event") == "PROCESS_PREPARED" and e.get("name") == role)
            started_line, started = next((i, e) for i, e in events if e.get("event") == "PROCESS_STARTED" and e.get("name") == role)
            status_path = BASE / f"dgci230/a{arm:02}/batches/c030-gateway/native-snapshots/before/{role}-status.txt"
            status = json.loads(status_path.read_text(encoding="utf-8"))
            manifests[str(status_path)] = sha(status_path)
            argv = prepared["argv"]
            def flag(name):
                return argv[argv.index(name) + 1] if name in argv else None
            argv_evidence.append({"native_arm": arm, "node": node, "role": role,
                "lifecycle": str(lifecycle), "prepared_argv_line": prepared_line, "started_line": started_line,
                "pid": started["pid"], "create_time": started["create_time"], "complete_argv": argv,
                "argv_base_latency_ms": flag("-base-latency-ms"), "argv_tpot_ms": flag("-tpot-ms"),
                "argv_queue_threshold": flag("-queue-threshold"), "argv_tpot_batch_threshold": flag("-tpot-batch-threshold"),
                "argv_tpot_batch_slope": flag("-tpot-batch-slope"), "argv_tpot_max_multiple": flag("-tpot-max-multiple"),
                "explicit_TTFT_flag": next((x for x in argv if "ttft" in x.lower()), None),
                "observed_before_status": {k: status.get(k) for k in ["node_id", "base_latency_ms", "tpot_ms", "tpot_duration_ns", "tpot_effective_ms", "queue_threshold", "queue_slope_ms", "tpot_batch_threshold", "tpot_batch_slope", "tpot_max_multiple", "tpot_batch_profile"]},
                "status_receipt": str(status_path),
                "meaning": "base_latency_ms is documented prefill coefficient, not guaranteed visible-body TTFT"})
    with (OUT / "tail-stage-distributions.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0])); writer.writeheader(); writer.writerows(rows)
    (OUT / "tail-stage-distributions.json").write_text(json.dumps({"rows": rows, "median_definition": "statistics.median (middle two averaged for even n)",
        "p95_p99_definition": "nearest rank on this exact request subset, not native AIPerf formal quantiles", "source_sha256": manifests}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (OUT / "mock-argv-evidence.json").write_text(json.dumps(argv_evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    selected = [r for r in rows if r["field"] in ["native_TTFT_first_body_ms", "backend_queue_wall_ms", "backend_prefill_wall_ms", "backend_prefill_end_to_first_content_ms"] and r["backend"] != "ALL"]
    lines = ["# 剩余27/46条：首正文前的直接阶段", "", "|旧臂/节点|n|直接量(ms)|median|P99(最近秩)|", "|---|---:|---|---:|---:|"]
    for r in selected:
        lines.append(f"|D{r['native_arm']}/{r['backend']}|{r['n']}|{r['field']}|{r['median']:.6f}|{r['p99_nearest_rank']:.6f}|")
    lines += ["", "分布只包含准确的remaining-27/remaining-46集合；快节点D④仅2条，P99就是最大值。D⑤集合没有快节点请求，不填造快节点分布。median按通常中位数；此处阶段P99不是正式AIPerf TTFT P99。", "",
        "D④ NEW000002真实Mock记录：queue=0、prefill=240.835ms、first_content_elapsed=484.485ms，故同记录prefill-end→首正文=243.650ms。后者是观察到的首正文前区间，不能改名为queue。", "",
        f"接口契约 [{DOC.name}]({DOC}:62) 区分Mock工作单位与SSE内容事件：首正文前会先走若干生成步；85行明确base-latency-ms是prefill系数，实际TTFT还包含queue、首正文事件的decode步与传输等待；109/111行规定逐工作单位decode、事件可聚合、各elapsed共享Mock内单调起点。该契约支持“prefill完成不等于已产出可见正文”的解释。", "",
        "本次不读M13实现。没有每步sleep/flush/调度等内部边界，不能把该额外区间精确分成各机制或宣称恰好若干单位×配置TPOT；细分机制保持UNKNOWN。也不把16ms配置TPOT当实测成绩。实际argv及运行前/admin/status冻结快/慢prefill120/240、基础TPOT8/16、batch阈值6、slope0.08、max4见mock-argv-evidence.json。未观测到独立TTFT CLI参数。", "",
        "全部数据来自原始阶段记录、原生首正文包和既有lifecycle/status文件；没有新请求、服务或解析修改。"]
    (OUT / "TAIL-STAGES.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(selected, ensure_ascii=False))


if __name__ == "__main__":
    main()
