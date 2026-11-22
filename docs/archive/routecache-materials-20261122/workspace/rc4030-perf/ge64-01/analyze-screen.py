"""Closed-run arithmetic verification and target-based screening, no runtime work."""
import hashlib
import json
import math
from pathlib import Path
import statistics
import time

ROOT = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def validate_window(arm, ledger):
    folder = ROOT / "runs" / arm["name"]
    rows = read(folder / "requests-audited.json")
    analysis = read(folder / "analysis.json")
    receipt = read(folder / "receipt.json")
    good = [r for r in rows if r["success"]]
    ttft = sorted(r["raw_ttft_ms"] for r in good)
    origin = [r for r in good if r["origin"]]
    value = dict(concurrency=arm["concurrency"], arm=arm["arm"], name=arm["name"],
                 requests=len(rows), errors=len(rows)-len(good),
                 new_reuse=sum(r["cohort"] == "NEW" and r["cached"] for r in rows),
                 p99_ms=ttft[math.ceil(len(ttft)*.99)-1],
                 tpot_all=statistics.mean(r["tpot_ms"] for r in good),
                 tpot_origin=statistics.mean(r["tpot_ms"] for r in origin),
                 rps=analysis["native_request_count"]/analysis["native_benchmark_seconds"],
                 native_window_rps=analysis["native_request_rps"],
                 repeat_requests=sum(r["cohort"] == "REPEAT" for r in rows),
                 repeat_hits=sum(r["cohort"] == "REPEAT" and r["cached"] for r in rows),
                 peak_client_inflight=analysis["audit"]["peak_client_inflight"],
                 dispatch_seconds=analysis["timings"]["request_dispatch_span_seconds"],
                 output_units=sorted(set(r["output_units"] for r in good)), audit=analysis["audit"])
    pool = next(p for p in ledger["pooled"] if p["concurrency"] == arm["concurrency"] and p["arm"] == arm["arm"])
    expected = dict(p99_ms=pool["ttft_ms"]["p99"], **{k: pool[k] for k in ("tpot_all", "tpot_origin", "rps")})
    assert all(math.isclose(value[k], v, rel_tol=1e-12, abs_tol=1e-9) for k, v in expected.items()), arm["name"]
    assert analysis["status"] == "PASS" and receipt["state"] == "complete", arm["name"]
    assert value["errors"] == value["new_reuse"] == 0, arm["name"]
    assert value["peak_client_inflight"] == arm["concurrency"], arm["name"]
    assert value["output_units"] == [128] and all(r["payload_ok"] for r in good), arm["name"]
    processes = read(folder / "processes.json")
    closures = {r["pid"]: r for r in read(folder / "closures.json")}
    assert all(p["pid"] in closures and "exit_code" in closures[p["pid"]] for p in processes), arm["name"]
    value["root_processes_closed"] = len(processes)
    value["forced_stops"] = sum(r.get("forced", False) for r in closures.values())
    value["evidence_sha256"] = {n: sha(folder / n) for n in ("analysis.json", "requests-audited.json", "receipt.json", "closures.json")}
    return value


def compare(c, a, b, source):
    p99 = (1-b["p99_ms"]/a["p99_ms"])*100
    tpot = (1-b["tpot_all"]/a["tpot_all"])*100
    return dict(concurrency=c, baseline=a, gateway=b, source=source,
                p99_reduction_percent=p99, tpot_reduction_percent=tpot,
                rps_gain_percent=(b["rps"]/a["rps"]-1)*100,
                minimum_target_attainment=min(p99/40, tpot/30),
                both_point_thresholds_met=p99>=40 and tpot>=30,
                inference="SINGLE_PAIR_DESCRIPTIVE_NOT_STABLE_ACCEPTANCE")


manifest = read(ROOT / "manifest.json")
ledger = read(ROOT / "ledger.json")
ended = read(ROOT / "runtime-ended.json")
assert ended["complete"] and ledger["completed"] == ledger["planned"] == 10
windows = [validate_window(a, ledger) for a in manifest["arms"]]
cells = []
for c in sorted({w["concurrency"] for w in windows}):
    a, b = [next(w for w in windows if w["concurrency"] == c and w["arm"] == letter) for letter in ("A", "B")]
    cells.append(compare(c, a, b, str(ROOT)))
reference_path = ROOT.parent / "q64-01/quick-result.json"
reference = read(reference_path)
reference_manifest = read(reference_path.parent / "manifest.json")
assert reference["candidate_sha256"] == manifest["candidate_sha256"]
assert all(manifest[k] == reference_manifest[k] for k in ("inputs_sha256", "labels_sha256", "prime_sha256", "mock_sha256", "effective_runner_sha256"))
assert reference["independent_arithmetic_match"]
a, b = [next(w for w in reference["measurements"] if w["arm"] == letter) for letter in ("A", "B")]
cells.append(compare(64, a, b, str(reference_path.parent)))
cells.sort(key=lambda c: c["concurrency"])
ranked = sorted(cells, key=lambda c: c["minimum_target_attainment"], reverse=True)
strict_best = max((c for c in cells if c["concurrency"] > 64), key=lambda c: c["minimum_target_attainment"])
for cell in cells:
    cell["pareto_by_both_gains"] = not any(
        other["p99_reduction_percent"] >= cell["p99_reduction_percent"] and
        other["tpot_reduction_percent"] >= cell["tpot_reduction_percent"] and
        (other["p99_reduction_percent"] > cell["p99_reduction_percent"] or other["tpot_reduction_percent"] > cell["tpot_reduction_percent"])
        for other in cells)
report = dict(status="SCREEN_COMPLETE_NOT_GLOBAL_OPTIMUM_OR_ACCEPTANCE", created_unix=time.time(),
              current_candidate_sha256=manifest["candidate_sha256"], cells=cells,
              ranking=[c["concurrency"] for c in ranked], best_observed_c64_or_above=ranked[0]["concurrency"],
              best_observed_strictly_above_c64=strict_best["concurrency"],
              lowest_gateway_p99_concurrency=min(cells, key=lambda c: c["gateway"]["p99_ms"])["concurrency"],
              lowest_gateway_tpot_concurrency=min(cells, key=lambda c: c["gateway"]["tpot_all"])["concurrency"],
              highest_gateway_rps_concurrency=max(cells, key=lambda c: c["gateway"]["rps"])["concurrency"],
              ranking_rule="min(P99 improvement / 40, TPOT improvement / 30); throughput reported separately",
              new_requests=sum(w["requests"] for w in windows), new_windows=10,
              reference_requests=reference["requests"], reference_sha256=sha(reference_path),
              manifest_sha256=sha(ROOT / "manifest.json"), protocol_sha256=sha(ROOT / "protocol.json"),
              source_and_workload_unchanged=True, arithmetic_checks_passed=True, runtime=ended,
              limits=["One pair per point; timing/order variation and selection uncertainty remain",
                      "C64 is the separately completed q64-01 reference; no same-batch C64 retest was added",
                      "Only the declared concurrency grid was screened; all integer concurrency optima are unproven",
                      "Fixed generation Mock only; TPOT includes replay zeros; no real-model performance claim",
                      "Protocol audits do not certify business truth; prior Mock factual failure preserved",
                      "The separate final target remains concurrency 64 and cannot be replaced by a favorable higher-concurrency result"])
(ROOT / "screen-result.json").write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
lines = ["# 64 及以上并发：当前版本快速筛选", "",
         f"同一候选 `{manifest['candidate_sha256']}`。新增 80/96/128/192/256，各一对 60 秒窗口；64 引用刚完成的 q64-01，不重复施压。",
         "", "| 并发 | 基线→网关 P99 ms | P99 降低 | 基线→网关平均 TPOT | TPOT 降低 | 网关 RPS | 两项最小目标完成比 |",
         "| ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
for c in cells:
    a, b = c["baseline"], c["gateway"]
    lines.append(f"| {c['concurrency']} | {a['p99_ms']:.2f} → {b['p99_ms']:.2f} | {c['p99_reduction_percent']:.2f}% | {a['tpot_all']:.2f} → {b['tpot_all']:.2f} | {c['tpot_reduction_percent']:.2f}% | {b['rps']:.2f} | {c['minimum_target_attainment']:.3f} |")
lines += ["", f"按预先冻结的 min(P99改善/40, TPOT改善/30) 排序，64及以上本次观测最佳为 {ranked[0]['concurrency']}；严格大于64时为 {strict_best['concurrency']}。分别保留两项指标和吞吐，未将不同并发的最佳指标拼接。",
          "", f"新增 {report['new_requests']} 个请求，HTTP/SSE错误0、NEW复用0；逐请求独立重算与台账一致，实际客户端峰值分别达到各设定并发。登记进程均有退出记录，运行结束回执确认实验端口释放。",
          "", "TPOT单位为ms/模拟输出单位，含缓存回放零值。这里只是固定网格、单对窗口的筛选结果，不能宣称全局最优或稳定达到40/30。正式目标仍是64并发；历史循环重复池、不同候选和不同容量的高吞吐结果不参与当前排名。",
          "", "证据：screen-result.json、manifest.json、protocol.json、ledger.csv、runs/*；旧证据保持不变。"]
(ROOT / "REPORT.md").write_text("\n".join(lines)+"\n", encoding="utf-8")
print(json.dumps({k:v for k,v in report.items() if k not in ("cells",)}, ensure_ascii=False, indent=2))
print("CELLS", json.dumps([{k:c[k] for k in ("concurrency", "p99_reduction_percent", "tpot_reduction_percent", "rps_gain_percent", "minimum_target_attainment", "both_point_thresholds_met")} for c in cells], ensure_ascii=False))
