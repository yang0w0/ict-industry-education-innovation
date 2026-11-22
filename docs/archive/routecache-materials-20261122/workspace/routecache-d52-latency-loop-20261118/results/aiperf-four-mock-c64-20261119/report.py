"""Join the two native AIPerf exports with gateway and Mock stages by request."""

import csv
from collections import Counter, defaultdict
from pathlib import Path
import argparse
import json
import math
import sys

from run import HERE, WORKSPACE, hash_messages, fixture

sys.path.insert(0, str(WORKSPACE / "routecache-joint4030-local-20261118/helpers"))
from analyze import events, metric, parse_raw


PHASES = ("gateway_auth_ms", "gateway_parse_ms", "cache_exact_ms", "cache_semantic_ms",
          "dispatch_ms", "conn_wait_ms", "upstream_headers_ms", "first_token_ms", "decode_ms")
DEPENDENCIES = ("admission", "embedding", "vector", "rerank")
STAGES = {
    "stage1": "L3 本地筛选", "planning_points": "按 ID 点读", "embedding": "Embedding",
    "qdrant": "Qdrant 检索", "rerank": "重排", "scoring": "阈值和分差判定",
    "source_corroboration": "双来源校验", "source_revalidation": "来源复核",
}


def json_rows(path):
    with path.open(encoding="utf-8-sig") as logs:
        for line in logs:
            if line.strip():
                yield json.loads(line)


def access_log(path):
    data = {}
    with path.open(encoding="utf-8") as logs:
        for line in logs:
            if not line.startswith("{"):
                continue
            value = json.loads(line)
            if value.get("msg") == "request" and value.get("path") == "/v1/chat/completions":
                assert value["request_id"] not in data
                data[value["request_id"]] = value
    return data


def ms(end, start):
    return (end - start) / 1_000_000 if type(end) is int and type(start) is int and end >= start else None


def mock_timings(event):
    writes = event["content_flush_perf_ns"]
    assert event["status"] == "complete" and len(writes) >= 2
    first, last = writes[0], writes[-1]
    return {
        "body_parse_ms": ms(event["body_parsed_perf_ns"], event["handler_entry_perf_ns"]),
        "setup_ms": ms(event["queue_start_perf_ns"], event["body_parsed_perf_ns"]),
        "queue_ms": ms(event["prefill_start_perf_ns"], event["queue_start_perf_ns"]),
        "prefill_to_first_flush_ms": ms(first, event["prefill_start_perf_ns"]),
        "receive_to_first_flush_ms": ms(first, event["handler_entry_perf_ns"]),
        "decode_ms": ms(last, first),
        "mock_tpot_ms_per_fragment": ms(last, first) / (len(writes) - 1),
        "stream_finish_ms": ms(event["done_perf_ns"], last),
        "total_ms": ms(event["done_perf_ns"], event["handler_entry_perf_ns"]),
    }


def path_for(event, mock, row):
    names = ["AIPerf"]
    if event:
        names += ["RouteCache", "L1/L2 查找"]
        stages = event.get("l3_diagnostic", {}).get("stages", ())
        names += [STAGES[item["stage"]] for item in stages if item["stage"] in STAGES
                  and item.get("status") != "not_executed"]
        if row["cache_status"] == "HIT":
            names.append(f"{row['cache_layer']} 命中/重放")
        elif row["cache_status"]:
            names.append(f"{row['cache_status']}（{event.get('semantic_reason') or '无 L3 结果'}）")
        if mock:
            names.append(f"选点（{event.get('route_strategy') or '-'}）")
    else:
        names.append("客户端轮询")
    if mock:
        names += [mock["mock_node"], "Mock 收包", "Mock 排队", "Mock 首包", "Mock 流式输出"]
    names.append("客户端接收")
    return " → ".join(names)


def gateway_evidence(event):
    if not event:
        return None
    stages = event.get("l3_diagnostic", {}).get("stages", [])
    return {
        "phase_segments_ms": event.get("phase_segments", {}),
        "semantic_reason": event.get("semantic_reason"), "backend_id": event.get("backend_id"),
        "route_strategy": event.get("route_strategy"), "route_predicted_backend": event.get("route_predicted_backend"),
        "request_runtime_ns": {k: v for k, v in event.items() if k.endswith("_ns") and type(v) is int},
        "gateway_observation": event.get("gateway_observation", {}),
        "semantic_observation": event.get("semantic_observation", {}),
        "l3_stages": stages,
        "filter_trace_version": (stages[0].get("diagnostic_version") if stages else None),
    }


def measure_face(directory, labels, count, issue_seconds):
    src = directory.parent
    expected_command = json.loads((directory / "command.json").read_bytes())
    assert expected_command["concurrency"] == 64 and expected_command["requests"] == count
    if issue_seconds is not None:
        assert "--request-count" not in expected_command["argv"]
        i = expected_command["argv"].index("--benchmark-duration")
        assert int(expected_command["argv"][i + 1]) == expected_command["issue_seconds"] == issue_seconds
    assert expected_command["input_sha256"] == fixture.digest(src / "inputs.jsonl")
    artifacts = directory / "aiperf"
    run = json.loads((artifacts / "profile_export_aiperf.json").read_bytes())
    assert run["is_complete"] and not run["was_cancelled"] and run["aiperf_version"] == "0.13.0"
    native_count = int(run["request_count"]["avg"])
    if count is None:
        assert 0 < native_count < len(labels), "The input supply was exhausted"
    else:
        assert native_count == count
    native_metrics = {x["metadata"]["x_request_id"]: x for x in json_rows(artifacts / "profile_export.jsonl")}
    mock_by_message = defaultdict(list)
    for e in json_rows(directory / "mock.jsonl"):
        mock_by_message[e["message_sha256"]].append(e)
    access = access_log(directory / "gateway.log") if directory.name == "gateway" else {}
    labels_by_hash = {row["payload_sha256"]: row for row in labels}
    measured, spans, credits = {}, [], []
    for raw in json_rows(artifacts / "profile_export_raw.jsonl"):
        row_id = raw["metadata"]["x_request_id"]
        record = native_metrics[row_id]
        row = parse_raw(raw, record, labels_by_hash, "native")
        label = labels_by_hash[row["payload_sha256"]]
        index = label["index"]
        assert row["session_num"] == index and index not in measured
        assert row["kind"] == label["kind"] and hash_messages(raw["payload"]["messages"]) == label["message_sha256"]
        trace = record["trace_data"]
        event = access.get(row["request_id"])
        assert directory.name != "gateway" or event is not None, row["request_id"]
        if event is not None:
            assert not event.get("l3_diagnostic") or event["l3_diagnostic"]["request_id"] == row["request_id"]
        origin_events = mock_by_message.pop(label["message_sha256"], [])
        cache_hit = row["cache_status"] == "HIT"
        if cache_hit:
            assert not origin_events and event
        else:
            assert len(origin_events) == 1, (directory.name, index, len(origin_events), row["error"])
        mock = origin_events[0] if origin_events else None
        stream_times, emitted_ids = [], set()
        for stamp, data in events(raw):
            if data != "[DONE]":
                chunk = json.loads(data)
                emitted_ids.add(chunk.get("id"))
                if any(choice.get("delta", {}).get("content") for choice in chunk.get("choices", [])):
                    stream_times.append(stamp)
        if mock:
            assert emitted_ids == {mock["response_id"]}, (index, emitted_ids, mock["response_id"])
            if not access:
                assert row["backend"] == mock["mock_node"] and mock["incoming_request_id"] == row_id
            else:
                assert event["backend_id"] == mock["gateway_node"]
        assert row["ok"] and row["oracle_ok"] and row["done"] and not row["measurement_errors"], (directory.name, index, row)
        assert row["output_tokens"] == 24
        if not cache_hit:
            assert row["content_chunks"] == 24, (directory.name, index, row["content_chunks"])
        spans.append((raw["start_perf_ns"], max(e["perf_ns"] for e in raw["responses"])))
        credits.append(raw["metadata"]["credit_issued_ns"])
        native_http = {key: metric(record, key, "ms") for key in
                       ("http_req_dns_lookup", "http_req_connecting", "http_req_sending", "http_req_waiting",
                        "http_req_receiving", "http_req_duration")}
        native_http["client_credit_to_start"] = ms(raw["metadata"]["request_start_ns"], raw["metadata"]["credit_issued_ns"])
        native_http["client_client_send_to_headers"] = ms(trace.get("response_headers_received_ns"),
                                                         trace.get("request_send_start_ns"))
        measured[index] = {
            "request": row, "path": path_for(event, mock, row),
            "client_trace": row["trace"], "client_phase_ms": native_http,
            "client_sse_perf_ns": {"request_start": raw["start_perf_ns"], "content_events": stream_times,
                                   "last_response": spans[-1][1]},
            "gateway": gateway_evidence(event),
            "mock": {"event": mock, "phase_ms": mock_timings(mock)} if mock else None,
        }
    assert len(measured) == len(native_metrics) == native_count and not mock_by_message
    if access:
        assert len({v["request"]["request_id"] for v in measured.values()}) == native_count
    active = peak = 0
    for _, step in sorted([item for a, b in spans for item in ((a, 1), (b, -1))]):
        active += step
        assert active >= 0
        peak = max(peak, active)
    assert active == 0
    assert all(type(v) is int for v in credits)
    return measured, {
        "client_http_peak": peak, "native_rps": run["request_throughput"]["avg"], "requests": native_count,
        "mix": dict(Counter(v["request"]["kind"] for v in measured.values())),
        "credit_issue_span_s": (max(credits) - min(credits)) / 1e9,
        "dispatch_span_s": (max(a for a, _ in spans) - min(a for a, _ in spans)) / 1e9,
        "last_dispatch_to_last_completion_s": (max(b for _, b in spans) - max(a for a, _ in spans)) / 1e9,
        "duration_s": (max(b for _, b in spans) - min(a for a, _ in spans)) / 1e9,
    }


def stats(items):
    values = sorted(v for v in items if isinstance(v, (int, float)) and math.isfinite(v))
    if not values:
        return {"n": 0, "mean": None, "p50": None, "p95": None, "p99": None, "max": None}
    def q(p):
        index = (len(values) - 1) * p
        a, b = math.floor(index), math.ceil(index)
        return values[a] + (values[b] - values[a]) * (index - a)
    return {"n": len(values), "mean": sum(values) / len(values), "p50": q(.5), "p95": q(.95),
            "p99": q(.99), "max": values[-1]}


def summarize(entries):
    rows = [val["request"] for val in entries]
    mock_rows = [v for v in entries if v["mock"]]
    r = {k: stats(row.get(k) for row in rows) for k in ("ttft_ms", "native_ttft_ms", "e2e_ms", "decode_ms")}
    r["origin_tpot_ms"] = stats(val["request"]["tpot_ms"] for val in mock_rows)
    r["l3_ms"] = stats(val["gateway"]["phase_segments_ms"].get("cache_semantic_ms")
                       for val in entries if val["gateway"])
    r["counts"] = dict(Counter(val["request"]["cache_layer"] or ("origin" if val["mock"] else "unclassified") for val in entries))
    r["nodes"] = dict(Counter(val["mock"]["event"]["mock_node"] for val in mock_rows))
    r["n"] = len(rows)
    return r


def flatten(pair):
    flat = {"index": pair["index"], "source_index": pair["source_index"], "kind": pair["kind"], "intent_id": pair["intent_id"],
            "payload_sha256": pair["payload_sha256"], "oracle_answer": pair["oracle_answer"]}
    for name in ("baseline", "gateway"):
        e = pair[name]
        if e is None:
            flat[name + "_path"] = None
            continue
        row = e["request"]
        prefix = name + "_"
        flat[prefix + "path"] = e["path"]
        for k in ("request_id", "status", "oracle_ok", "cache_status", "cache_layer", "ttft_ms",
                  "native_ttft_ms", "e2e_ms", "tpot_ms", "decode_ms", "content_chunks"):
            flat[prefix + k] = row.get(k)
        flat[prefix + "node"] = e["mock"]["event"]["mock_node"] if e["mock"] else None
        for k, v in e["client_phase_ms"].items():
            flat[prefix + k] = v
        if e["mock"]:
            flat.update({prefix + "mock_" + k: v for k, v in e["mock"]["phase_ms"].items()})
        if e["gateway"]:
            evidence = e["gateway"]
            flat[prefix + "semantic_reason"] = evidence["semantic_reason"]
            flat[prefix + "route_strategy"] = evidence["route_strategy"]
            for k in PHASES:
                flat[prefix + k] = evidence["phase_segments_ms"].get(k)
            for stage in DEPENDENCIES:
                for field in ("caller_ns", "gate_wait_ns", "work_ns", "wait_ns"):
                    val = evidence["semantic_observation"].get(stage, {}).get(field)
                    flat[prefix + stage + "_" + field.replace("_ns", "_ms")] = val / 1e6 if type(val) is int else None
            local = next((v.get("elapsed_ms") for v in evidence["l3_stages"] if v["stage"] == "stage1"), None)
            flat[prefix + "l3_stage1_ms"] = local
        else:
            flat[prefix + "semantic_reason"] = None
    for metric_name in ("ttft_ms", "e2e_ms"):
        flat["gateway_minus_baseline_" + metric_name] = (
            pair["gateway"]["request"][metric_name] - pair["baseline"]["request"][metric_name]
            if pair["gateway"] is not None and pair["baseline"] is not None else None)
    return flat


def output_csv(path, rows):
    fields = list(dict.fromkeys(k for row in rows for k in row))
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        out = csv.DictWriter(stream, fieldnames=fields)
        out.writeheader()
        out.writerows(rows)


def render(report, pairs):
    def f(x):
        return "—" if x is None else f"{x:.2f}"

    baseline_run, gateway_run = report["baseline_run"], report["gateway_run"]
    window = f"每臂连续发压 {report['issue_seconds']} 秒，结束后排空在途请求。" if report.get("issue_seconds") else (
        f"每臂 {report['requests_per_face']} 条。")
    txt = [
        "# 四 Mock 节点 C64 AIPerf 逐请求对照",
        "",
        window + f"基线实发 {baseline_run['requests']} 条，网关实发 {gateway_run['requests']} 条，有 {report['paired']} 条按派发序号和 payload SHA-256 配对。两臂各通过 64 条种子。基线由 AIPerf 轮询直连。网关启用动态选点、准入、前缀亲和、L1/L2/L3、双来源校验和 r3。",
        "",
        "四台 Mock 实际是四个本地 HTTP 实例。两快的配置为首包 120 ms、分片间隔 8 ms，两慢为 260 ms、14 ms。每次回源输出 24 个模拟分片。在途超过 16 时，每多一条增加 40 ms 的模拟等待，上限 1,500 ms。网关使用本地 Qdrant 与 Mock embedding、重排，开启每请求 L3 诊断。",
        "",
        "## 全窗和分组指标",
        "",
        "| 组 | 基线 n | 基线首字 P50/P99 ms | 网关 n | 网关首字 P50/P99 ms | 基线/网关 E2E P99 ms | 基线/网关回源 TPOT 均值 ms/分片 |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for name, label in (("all", "各自全窗"), ("semantic", "首遍语义"), ("new", "NEW"), ("common", "所有共同键"), ("gateway_hits", "网关 L3 命中同键"),
                        ("both_origin", "两臂均回源同键")):
        a, b = (report["cohorts"][name][k] for k in ("baseline", "gateway"))
        txt.append(f"| {label} | {a['n']} | {f(a['ttft_ms']['p50'])} / {f(a['ttft_ms']['p99'])} | {b['n']} | "
                   f"{f(b['ttft_ms']['p50'])} / {f(b['ttft_ms']['p99'])} | {f(a['e2e_ms']['p99'])} / {f(b['e2e_ms']['p99'])} | "
                   f"{f(a['origin_tpot_ms']['mean'])} / {f(b['origin_tpot_ms']['mean'])} |")
    a, g = baseline_run, gateway_run
    txt += ["", f"实际 HTTP 峰值并发 {a['client_http_peak']}/{g['client_http_peak']}。AIPerf RPS {a['native_rps']:.2f}/{g['native_rps']:.2f}。"
            f"网关正确 L3 {report['correct_l3']} 条、点读命中 {report['point_hits']} 条、NEW 误复用 {report['new_reuse']} 条。两臂传输失败和错答均为 0。",
            "",
            "| 面 | 语义/NEW 实发 | 首末发起间隔 s | 末次发起到末完成 s | 首发到末完成 s |",
            "|---|---:|---:|---:|---:|",
            f"| 基线 | {a['mix']['semantic']} / {a['mix']['new']} | {a['dispatch_span_s']:.3f} | {a['last_dispatch_to_last_completion_s']:.3f} | {a['duration_s']:.3f} |",
            f"| 网关 | {g['mix']['semantic']} / {g['mix']['new']} | {g['dispatch_span_s']:.3f} | {g['last_dispatch_to_last_completion_s']:.3f} | {g['duration_s']:.3f} |",
            "", "## 四节点实际派发",
            "", "| 节点 | 基线语义/NEW | 网关语义/NEW | 基线/网关在途峰值 | 基线/网关 Mock 实测排队 P99 ms |",
            "|---|---:|---:|---:|---:|"]
    for name, values in report["nodes"].items():
        a, b = (values[k] for k in ("baseline", "gateway"))
        mix = lambda v: f"{v['groups'].get('semantic', 0)} / {v['groups'].get('new', 0)}"
        txt.append(f"| {name} | {mix(a)} | {mix(b)} | {a['peak']} / {b['peak']} | "
                   f"{f(a['queue_ms']['p99'])} / {f(b['queue_ms']['p99'])} |")
    if report.get("schedule"):
        txt += ["", "每组八条按 0、1、2、3、5、4、7、6 重排原始序号，消除交替输入与四路轮询的周期重合。明细中的 source_index 是原始请求序号。"]
    if report.get("baseline_archive"):
        txt += ["", f"直连基线复用同输入、同持续时间、同 Mock 计算规则的已核验归档。归档目录为 {report['baseline_archive']}。"]
    if report.get("gateway_mock_metric_scrapes"):
        txt += ["", "| 网关采到的 Mock 指标 | 窗内抓取数 | 运行峰值 | 等待峰值 |", "|---|---:|---:|---:|"]
        for node, items in report["gateway_mock_metric_scrapes"].items():
            txt.append(f"| {node} | {items['n']} | {items['running_max']} | {items['waiting_max']} |")
    txt += ["", "## 网关 L3 和派发阶段",
            "", "| 阶段 | n | P50 ms | P95 ms | P99 ms |", "|---|---:|---:|---:|---:|"]
    for name, v in report["gateway_phase_ms"].items():
        txt.append(f"| {name} | {v['n']} | {f(v['p50'])} | {f(v['p95'])} | {f(v['p99'])} |")
    tail = report["gateway_ttft_tail"]
    txt += ["", "## 优先核对的代码路径", "",
            f"最慢 1% 共 {tail['n']} 条，其中 {tail['origins']} 条回源。"
            f"同一请求比较 L3、Mock 排队和 Mock 预填充到首包，最长段的计数为 "
            + "、".join(f"{name} {number} 条" for name, number in tail["largest_observed_stage"].items()) + "。",
            "",
            "| 语义结果 | 语义组条数 |",
            "|---|---:|"]
    for reason, number in report["gateway_semantic_reasons"].items():
        txt.append(f"| {reason} | {number} |")
    txt += ["", "## 网关首字最慢请求",
            "", "| 请求序号 | 类型 | 首字 ms | L3 ms | Mock 排队 ms | Mock 预填充到首包 ms | 路径 |",
            "|---:|---|---:|---:|---:|---:|---|"]
    for v in sorted((x for x in pairs if x["gateway"]), key=lambda x: x["gateway"]["request"]["ttft_ms"], reverse=True)[:12]:
        g = v["gateway"]
        mocked = g["mock"]["phase_ms"] if g["mock"] else {}
        txt.append(f"| {v['index']} | {v['kind']} | {f(g['request']['ttft_ms'])} | "
                   f"{f(g['gateway']['phase_segments_ms'].get('cache_semantic_ms'))} | {f(mocked.get('queue_ms'))} | "
                   f"{f(mocked.get('prefill_to_first_flush_ms'))} | {g['path']} |")
    txt += [
        "", "## 逐请求证据",
        "",
        "- [requests.csv](requests.csv) 每行给出请求在实际发出它的各臂的路径和阶段时间。共同键可按首字差值筛选，只有单臂发出的请求保留另一臂空值。",
        "- [requests-by-key.jsonl](requests-by-key.jsonl) 保留原始 AIPerf HTTP 时间戳、Gateway 阶段和尝试、L3 候选证据、Mock 队列及每个分片的发送完成时间。",
        "- 基线和回源都有实际 Mock 阶段。缓存重放的 Mock 阶段和回源 TPOT 留空。服务阶段与其外层 HTTP 等待可能重叠，各阶段 P99 按独立分布计算。",
        "- 首字取客户端收到第一段非空 SSE 内容的时间，E2E 使用 AIPerf 原生 request_latency。TPOT 可用于比较模拟分片交付；完整路径包含诊断日志成本。",
        "",
    ]
    return "\n".join(txt)


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("run_dir", type=Path)
    args = cli.parse_args()
    directory = args.run_dir.resolve()
    manifest = json.loads((directory / "manifest.json").read_bytes())
    labels = list(json_rows(directory / "labels.jsonl"))
    count = manifest["requests_per_face"]
    issue_seconds = manifest.get("issue_seconds")
    assert len(labels) == manifest.get("input_rows", count) and fixture.digest(directory / "inputs.jsonl") == manifest["inputs_sha256"]
    baseline, b = measure_face(directory / "baseline", labels, count, issue_seconds)
    gateway, g = measure_face(directory / "gateway", labels, count, issue_seconds)
    pairs = [{"index": i, "source_index": labels[i].get("source_index", i), "kind": labels[i]["kind"], "intent_id": labels[i]["intent_id"],
              "payload_sha256": labels[i]["payload_sha256"], "oracle_answer": labels[i]["answer"],
              "baseline": baseline.get(i), "gateway": gateway.get(i)} for i in sorted(baseline.keys() | gateway.keys())]
    common = [v for v in pairs if v["baseline"] and v["gateway"]]
    assert all(pair["baseline"]["request"]["payload_sha256"] == pair["gateway"]["request"]["payload_sha256"]
               == pair["payload_sha256"] for pair in common)
    hits = [v for v in pairs if v["gateway"] and v["gateway"]["request"]["cache_layer"] == "L3"]
    new_reused = sum(x["kind"] == "new" and x["gateway"] and x["gateway"]["request"]["cache_status"] == "HIT" for x in pairs if x["gateway"])
    assert new_reused == 0
    points = sum(v["gateway"]["gateway"]["semantic_observation"].get("planning_point_hit") is True for v in hits)
    subsets = {"all": pairs, "semantic": [x for x in pairs if x["kind"] == "semantic"],
               "new": [x for x in pairs if x["kind"] == "new"], "common": common,
               "gateway_hits": [x for x in hits if x["baseline"]],
               "both_origin": [x for x in common if x["gateway"]["mock"] and x["baseline"]["mock"]]}
    report = manifest | {"baseline_run": b, "gateway_run": g, "correct_l3": len(hits), "point_hits": points,
                         "new_reuse": new_reused, "diagnostic_l3_requests": sum(bool(v["gateway"]["l3_stages"]) for v in gateway.values()),
                         "paired": len(common), "only_baseline": len(baseline) - len(common), "only_gateway": len(gateway) - len(common),
                         "cohorts": {k: {f: summarize([v[f] for v in vv if v[f] is not None])
                         for f in ("baseline", "gateway")} for k, vv in subsets.items()}}
    report["nodes"] = defaultdict(dict)
    for face, data in (("baseline", baseline), ("gateway", gateway)):
        for node in json.loads((directory / face / "nodes.json").read_bytes()):
            name = node["node"]
            selected = [v for v in data.values() if v["mock"] and v["mock"]["event"]["mock_node"] == name]
            assert node["requests"] == len(selected)
            mix = Counter(v["request"]["kind"] for v in selected)
            if face == "baseline" and count is not None and manifest.get("schedule"):
                assert mix == {"semantic": count // 8, "new": count // 8}, (name, mix)
            report["nodes"][name][face] = node | {"groups": dict(mix),
                                                 "queue_ms": stats(v["mock"]["phase_ms"]["queue_ms"] for v in selected)}
    phases = {k: stats(v["gateway"]["phase_segments_ms"].get(k) for v in gateway.values()) for k in PHASES}
    for stage in DEPENDENCIES:
        for field in ("caller_ns", "wait_ns", "gate_wait_ns", "work_ns"):
            data = [v["gateway"]["semantic_observation"].get(stage, {}).get(field) for v in gateway.values()]
            metric = stats(value / 1e6 for value in data if type(value) is int)
            if metric["n"]:
                phases[stage + "." + field.replace("_ns", "_ms")] = metric
    phases["l3_stage1_ms"] = stats(item.get("elapsed_ms") for v in gateway.values()
                                   for item in v["gateway"]["l3_stages"] if item["stage"] == "stage1")
    report["gateway_phase_ms"] = phases
    if manifest.get("mock_exposes_observed_running_waiting_and_completion_metrics"):
        first = min(v["request"]["start_ns"] for v in gateway.values())
        last = max(v["request"]["end_ns"] for v in gateway.values())
        captured = defaultdict(list)
        for item in json_rows(directory / "gateway/mock-metrics-scrapes.jsonl"):
            if first <= item["at_unix_ns"] <= last:
                captured[item["node"]].append(item)
        assert captured.keys() == report["nodes"].keys() and any(item["running"] or item["waiting"]
                                                                  for items in captured.values() for item in items)
        report["gateway_mock_metric_scrapes"] = {
            name: {"n": len(items), "running_max": max(r["running"] for r in items),
                   "waiting_max": max(r["waiting"] for r in items)} for name, items in captured.items()}
    slow = sorted(gateway.values(), key=lambda x: x["request"]["ttft_ms"], reverse=True)[:math.ceil(len(gateway)/100)]
    largest = Counter()
    for row in slow:
        choices = {"L3": row["gateway"]["phase_segments_ms"].get("cache_semantic_ms")}
        if row["mock"]:
            mock = row["mock"]["phase_ms"]
            choices.update({"Mock 排队": mock["queue_ms"], "Mock 预填充到首包": mock["prefill_to_first_flush_ms"]})
        largest[max((k for k in choices if choices[k] is not None), key=choices.get)] += 1
    report["gateway_ttft_tail"] = {"n": len(slow), "origins": sum(bool(row["mock"]) for row in slow),
                                    "largest_observed_stage": dict(largest)}
    report["gateway_semantic_reasons"] = dict(Counter(
        row["gateway"]["semantic_reason"] or "no_l3_decision" for row in gateway.values()
        if row["request"]["kind"] == "semantic"))
    report["gateway_origin_strategies"] = dict(Counter(
        row["gateway"]["route_strategy"] or "unknown" for row in gateway.values() if row["mock"]))
    fixture.record_rows(directory / "requests-by-key.jsonl", pairs)
    output_csv(directory / "requests.csv", [flatten(x) for x in pairs])
    fixture.write_json(directory / "summary.json", report)
    (directory / "REPORT.md").write_text(render(report, pairs), encoding="utf-8")
    print(json.dumps({"paired": len(common), "gateway_correct_l3": len(hits), "r3_point_hits": points, "new_reuse": new_reused,
                      "baseline_ttft_p99": report["cohorts"]["all"]["baseline"]["ttft_ms"]["p99"],
                      "gateway_ttft_p99": report["cohorts"]["all"]["gateway"]["ttft_ms"]["p99"]}, ensure_ascii=True))


if __name__ == "__main__":
    main()
