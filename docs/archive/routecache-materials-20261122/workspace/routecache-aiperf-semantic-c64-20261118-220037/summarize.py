
import json
import math
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def read(relative):
    return json.loads((ROOT / relative).read_text(encoding="utf-8-sig"))


def number(value, digits=2):
    return "—" if value is None else f"{value:,.{digits}f}"


def cells(values):
    return " / ".join(number(value) for value in values)


def dist(rows, key):
    values = sorted(row[key] for row in rows if row[key] is not None)
    if not values:
        return {k: None for k in ("mean", "p50", "p95", "p99", "max")}
    return {"mean": statistics.fmean(values), "max": values[-1],
            **{f"p{p}":values[math.ceil(p*len(values)/100)-1] for p in (50,95,99)}}


def group(rows):
    good = [r for r in rows if r["success"]]
    return {"n": len(good), **{key:dist(good,key) for key in ("ttft_ms","tpot_ms","latency_ms")}}


def table(headers, rows):
    return "\n".join(["| " + " | ".join(headers) + " |", "| " + " | ".join(["---"]*len(headers)) + " |",
                      *["| " + " | ".join(str(cell) for cell in row) + " |" for row in rows]])


def totals(arm_name, data, native):
    report = data[arm_name]
    export = native[arm_name]
    durations = report["timings"]
    return [
        report["requests"], report["successes"], report["errors"], report["cancelled"],
        report["cohort_counts"]["REPEAT"], report["cohort_counts"]["NEW"],
        report["audit"]["peak_client_inflight"], report["seed_count"],
        number(durations["request_dispatch_span_seconds"],3), number(durations["receive_span_seconds"],3),
        number(durations["drain_after_configured_window_seconds"],3),
        number(report["native_benchmark_seconds"],3), number(report["native_request_rps"]),
        number(report["success_rps_receive_span"]), number(export["output_token_throughput"]["avg"]),
        number(export["input_sequence_length"]["avg"]), number(export["output_sequence_length"]["avg"]),
        report["origin"]["n"], report["l3_hits"], report["correct_l3_hits"],
        report["audit"].get("truth_answer_mismatch",0), report["audit"].get("new_reused",0),
    ]


data = read("results.json")
native = {name:read(f"runs/{name}/aiperf/profile_export_aiperf.json") for name in ("D","G")}
raw = {name:read(f"runs/{name}/requests-audited.json") for name in ("D","G")}
for name in ("D","G"):
    arm = data[name]
    assert native[name]["is_complete"] and not native[name]["was_cancelled"]
    assert len(raw[name]) == arm["requests"] == int(native[name]["request_count"]["avg"])
    command = read(f"runs/{name}/receipt.json")["aiperf_command"]
    assert command[command.index("--benchmark-duration")+1] == "60"
    assert 0 < arm["timings"]["request_dispatch_span_seconds"] <= 60.1
    assert arm["timings"]["receive_span_seconds"] >= 60
    assert arm["audit"]["peak_client_inflight"] == 64
    assert arm["audit"]["cohort_count_difference"] <= 1
    assert arm["audit"]["complete_input_prefix"] == 1
    assert all(row["stage"]["queue_wall_ms"] == 0 for row in raw[name] if row["stage"])
closed = read("closed.json")
assert closed["lease_released"] and len(closed["ports_free"]) == 10
paired = {name:{row["sequence"]:row for row in records} for name,records in raw.items()}
common = sorted(paired["D"].keys() & paired["G"].keys())
assert all(paired["D"][i]["oracle_request_sha256"] == paired["G"][i]["oracle_request_sha256"] for i in common)
paired_stats = {name:group([rows[i] for i in common]) for name, rows in paired.items()}

total_labels = [
    "请求数", "成功", "失败", "取消", "语义改写", "全新请求", "实测客户端峰值并发", "预热种子",
    "实际首末发起跨度（秒）", "首发到末响应（秒）", "60 秒后排空（秒）", "AIPerf 计量时长（秒）",
    "AIPerf 原生吞吐（req/s）", "含排空成功吞吐（req/s）", "交付吞吐（Mock 工作单位/s）",
    "平均输入长度（Mock usage）", "平均输出长度（Mock 工作单位）",
    "回源响应", "L3 命中", "L3 正确命中", "答案不符", "NEW 误复用",
]
latency = []
for key, label in (("time_to_first_token","客户端首字 TTFT"),
                   ("inter_token_latency","客户端全请求 TPOT"),("request_latency","端到端延迟")):
    for k, alias in (("min","最小"),("avg","均值"),("p50","P50"),("p90","P90"),("p95","P95"),("p99","P99"),("max","最大")):
        latency.append([f"{label} {alias}",*[number(native[name][key][k]) for name in ("D","G")]])
for key,label in (("origin","回源客户端 TPOT"),("actual_origin_decode_tpot_ms_per_unit","Mock 回源 decode TPOT")):
    for quantile,alias in (("mean","均值"),("p50","P50"),("p95","P95"),("p99","P99")):
        latency.append([f"{label} {alias}",*[number(data[name][key]["tpot_ms"][quantile] if key=="origin"
                                                    else data[name][key][quantile]) for name in ("D","G")]])

def group_row(name,label,rows):
    row = group(rows)
    return [name,label,row["n"],cells(row["ttft_ms"][k] for k in ("mean","p50","p95","p99")),
            cells(row["tpot_ms"][k] for k in ("mean","p99")),cells(row["latency_ms"][k] for k in ("mean","p95","p99"))]


cohorts = []
for name in ("D","G"):
    for label,ch in (("语义改写","REPEAT"),("全新请求","NEW")):
        cohorts.append(group_row(name,label,[r for r in raw[name] if r["cohort"]==ch]))
for label in sorted({r["cache_status"]+"/"+r["cache_layer"] for r in raw["G"]}):
    cohorts.append(group_row("G",label.rstrip("/"),[r for r in raw["G"] if r["cache_status"]+"/"+r["cache_layer"]==label]))

coverage = data["G"]
node_rows = [[arm,n["node"],n["completed"],n["failed"],n["peak_inflight"]] for arm in ("D","G") for n in data[arm]["nodes"]]
d,g = data["D"],data["G"]
comparison = {
    "paired_count":len(common),"paired":paired_stats,
    "ttft_p99_relative_pct":(native["G"]["time_to_first_token"]["p99"]/native["D"]["time_to_first_token"]["p99"]-1)*100,
    "all_tpot_mean_relative_pct":(native["G"]["inter_token_latency"]["avg"]/native["D"]["inter_token_latency"]["avg"]-1)*100,
    "origin_tpot_mean_relative_pct":(g["origin"]["tpot_ms"]["mean"]/d["origin"]["tpot_ms"]["mean"]-1)*100,
    "native_rps_relative_pct":(g["native_request_rps"]/d["native_request_rps"]-1)*100,
    "wall_rps_relative_pct":(g["success_rps_receive_span"]/d["success_rps_receive_span"]-1)*100,
}
sections = [
    "# 本地 RouteCache AIPerf C64 复测",
    "AIPerf 0.13.0，先运行本地网关，再运行 AIPerf 原生四 URL 轮询直连。两臂分别发压 60 秒、客户端 C64，语义改写与新请求交错。预热结束后开始计时。",
    "网关为本地 planning-point-lookup-r2，启用 L1/L2 与 L3 enforce，使用本地 Qdrant、GPU Embedding 和 GPU Reranker。四个相同 Mock 的排队阈值设为 0，基础延迟 120 ms，配置 TPOT 8 ms，批处理曲线 legacy，每条固定 128 个 Mock 工作单位。",
    "## 请求、窗口与吞吐",
    table(["指标","直连 D","网关 G"],zip(total_labels,totals("D",data,native),totals("G",data,native))),
    "实际首末发起跨度按逐请求时间戳计算。闭环发压时，末条请求可在 60 秒窗口结束前发出，随后继续等待在途请求完成。",
    f'原始 HTTP 首末事件核对两臂峰值均为 64。直连另有元数据边界峰值 {d["audit"]["metadata_epoch_peak"]}，持续 {d["audit"]["metadata_epoch_over_limit_total_ms"]:.3f} ms。',
    f'网关在语义改写请求中的 L3 命中率为 {coverage["l3_hit_among_repeat"]:.2%}，在全请求中为 {coverage["l3_hit_rate_all"]:.2%}。两臂逐请求核对结果为 D {d["status"]}、G {g["status"]}。',
    "## 延迟",
    "TTFT 和端到端延迟使用 ms，TPOT 使用 ms/Mock 输出工作单位。全请求 TPOT 使用 AIPerf 的首末正文口径，单次缓存回放可为 0。回源 TPOT 使用实际回源样本。整体延迟分位数取 AIPerf 原生导出，分组分位数按最近秩计算。",
    table(["指标","直连 D","网关 G"],latency),
    "## 按负载与缓存路径",
    table(["测试臂","类别","成功数","TTFT 均值 / P50 / P95 / P99","TPOT 均值 / P99","总延迟均值 / P95 / P99"],cohorts),
    "## 相同序号的请求前缀",
    f"两臂共有 {len(common):,} 条同序号、同请求指纹的记录。两臂分别以闭环方式消费同一条输入序列，完成一个请求后补发下一条。",
    table(["指标","直连 D","网关 G"],[
        ["成功数",*[paired_stats[name]["n"] for name in ("D","G")]],
        ["TTFT P99（ms）",*[number(paired_stats[name]["ttft_ms"]["p99"]) for name in ("D","G")]],
        ["全请求 TPOT 均值",*[number(paired_stats[name]["tpot_ms"]["mean"]) for name in ("D","G")]],
        ["端到端 P99（ms）",*[number(paired_stats[name]["latency_ms"]["p99"]) for name in ("D","G")]],
    ]),
    "## Mock 节点",
    table(["测试臂","节点","压测期完成","失败","采样峰值在途"],node_rows),
    "## 原始证据",
    "[配置与构建清单](manifest.json) · [逐请求审计汇总](results.json) · [直连 AIPerf 原生导出](runs/D/aiperf/profile_export_aiperf.json) · [网关 AIPerf 原生导出](runs/G/aiperf/profile_export_aiperf.json) · [直连逐请求](runs/D/requests-audited.json) · [网关逐请求](runs/G/requests-audited.json)",
]
(ROOT / "REPORT.md").write_text("\n\n".join(sections) + "\n", encoding="utf-8")
(ROOT / "comparison.json").write_text(json.dumps(comparison,indent=2)+"\n", encoding="utf-8")
print(json.dumps(comparison))
