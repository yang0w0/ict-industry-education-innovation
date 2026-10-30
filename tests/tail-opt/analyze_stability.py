#!/usr/bin/env python3
"""Per-round audit for the stability matrix, the scheduling ablation and the TPOT probe.

Reads only the evidence directory produced by run_stability_matrix.py.  Every
number below is recomputed from the raw client CSV, the gateway access log and
the Mock stage logs; nothing is copied from a previous report.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import analyze_baseline_ledger as ledger

def tail_attribution(rows: list[dict], records: dict[str, dict], logs: dict[str, dict]) -> dict:
    """Where does the slow tail actually come from?

    Three candidate sources are separated per request:
      * gateway queue wait (the request waited inside the gateway's own queue),
      * ingress delay (the request was ready to send but the gateway handler had
        not started yet - the listener/accept path),
      * upstream time (prefill and the backend queue on the Mock).
    A request is "first on its connection" when the gateway recorded
    `gateway_accept_to_active_ns`, which it only does for the first request of
    a connection.
    """
    ok = [row for row in rows if row["_ok"] and row["_ttft"] is not None]
    if not ok:
        return {}
    ok.sort(key=lambda row: row["_ttft"])
    tail_n = max(1, math.ceil(len(ok) * 0.01))
    tail = ok[-tail_n:]
    whole = ok

    def summarize(group):
        out = {}
        ingress, queue_wait, upstream = [], [], []
        first_conn = 0
        slow_nodes = 0
        paired = 0
        backends = Counter()
        for row in group:
            record = records.get(row.get("request_id") or "")
            if not record:
                continue
            paired += 1
            if record.get("ingress_ms") is not None:
                ingress.append(record["ingress_ms"])
            segments = (logs.get(row.get("request_id") or "") or {}).get("segments", {})
            if "queue_wait" in segments:
                queue_wait.append(segments["queue_wait"])
            upstream.append((segments.get("upstream_headers") or 0.0))
            if record.get("gateway_accept_to_active_ns") is not None:
                first_conn += 1
            backend = record.get("backend_id") or ""
            if backend in ledger.SLOW:
                slow_nodes += 1
            backends[backend] += 1
        count = len(group)
        out["n"] = count
        out["paired_n"] = paired
        out["ingress_ms"] = ledger.quantiles(ingress)
        out["gateway_queue_wait_ms"] = ledger.quantiles(queue_wait)
        out["gateway_queue_wait_observed_n"] = len(queue_wait)
        out["upstream_headers_ms"] = ledger.quantiles(upstream)
        out["first_request_on_connection_n"] = first_conn
        out["first_request_on_connection_share"] = first_conn / paired if paired else None
        out["slow_node_n"] = slow_nodes
        out["slow_node_share"] = slow_nodes / paired if paired else None
        out["backend_counts"] = dict(backends)
        out["ingress_share_of_mean_ttft"] = (
            sum(ingress) / sum(row["_ttft"] for row in group if row.get("_ttft") is not None)
            if ingress and sum(row["_ttft"] for row in group if row.get("_ttft") is not None) else None)
        return out

    return {"tail_n": tail_n, "tail": summarize(tail), "whole_success": summarize(whole),
            "slow_nodes": sorted(ledger.SLOW), "fast_nodes": sorted(ledger.FAST)}


def tpot_sensitivity(folder: Path, protocol: dict) -> dict:
    """Map the Mock's own decode sleep back onto the effective whole-request inflight.

    The Mock sleeps `base * multiple` per work unit, where multiple is
    1 + slope * (inflight - threshold), capped at max_multiple.  The measured
    sleep per unit therefore identifies the regime the request ran in, and the
    inflight the Mock actually used, without assuming any client-side window.
    """
    mock = protocol.get("mock", {})
    base_ms = mock.get("tpot_duration_ns", 9500000) / 1e6
    threshold = mock.get("batch_threshold", 6)
    slope = mock.get("batch_slope", 0.02)
    cap = mock.get("batch_max_multiple", 2.0)
    stages = [record for record in mock_stage_records(folder)
              if record.get("status") == "completed" and record.get("output_work_units")]
    sleep_per_unit, wall_per_unit, regimes = [], [], {"flat_le_threshold": 0, "sensitive": 0, "capped": 0}
    inferred = []
    for record in stages:
        units = record["output_work_units"]
        sleep = record.get("decode_sleep_sum_ms")
        wall = record.get("decode_wall_ms")
        if sleep is None or units <= 0:
            continue
        per_unit = sleep / units
        sleep_per_unit.append(per_unit)
        if wall is not None:
            wall_per_unit.append(wall / units)
        multiple = per_unit / base_ms
        if multiple <= 1.0 + 1e-6:
            regimes["flat_le_threshold"] += 1
            inferred.append({"bound": "upper", "inflight": threshold})
        elif multiple >= cap - 1e-6:
            regimes["capped"] += 1
            inferred.append({"bound": "lower", "inflight": threshold + (cap - 1.0) / slope})
        else:
            regimes["sensitive"] += 1
            inferred.append({"bound": "exact", "inflight": threshold + (multiple - 1.0) / slope})
    exact = [item["inflight"] for item in inferred if item["bound"] == "exact"]
    lower = [item["inflight"] for item in inferred if item["bound"] == "lower"]
    return {
        "n_completed": len(stages),
        "n_measured": len(sleep_per_unit),
        "base_tpot_ms": base_ms,
        "threshold": threshold,
        "slope": slope,
        "max_multiple": cap,
        "sleep_per_work_unit_ms": ledger.quantiles(sleep_per_unit),
        "wall_per_work_unit_ms": ledger.quantiles(wall_per_unit),
        "regime_counts": regimes,
        "regime_share": {name: (value / len(sleep_per_unit)) if sleep_per_unit else None
                         for name, value in regimes.items()},
        "inferred_inflight_exact": ledger.quantiles(exact),
        "inferred_inflight_lower_bound": ledger.quantiles(lower),
        "note": ("the Mock applies the curve to whole-request inflight, not to a decode batch size; "
                 "exact means the request ran strictly inside the linear band, lower means it was at or above the cap"),
    }


def cross_round(rounds: list[dict]) -> dict:
    """Aggregate per rate across repetitions without merging samples."""
    by_rate = defaultdict(list)
    for record in rounds:
        by_rate[record["rate"]].append(record)
    result = {}
    for rate, group in sorted(by_rate.items()):
        fractions = [record["tail_queue_fraction"]["tail_fraction_mean"] for record in group
                     if record["tail_queue_fraction"]["tail_fraction_mean"] is not None]
        result[rate] = dict(
            repetitions=len(group),
            stable_gate_all_rounds=all(record["stable_gate"] for record in group),
            stable_gate_rounds=sum(1 for record in group if record["stable_gate"]),
            error_rate_mean=sum(record["error_rate"] for record in group) / len(group),
            error_rate_max=max(record["error_rate"] for record in group),
            ttft_p99_per_round=[record["ttft_ms"]["p99"] for record in group],
            mock_tpot_p99_per_round=[record["mock_decode_tpot_ms_per_work_unit"]["p99"] for record in group],
            tail_queue_fraction_per_round=fractions,
            tail_queue_fraction_max=max(fractions) if fractions else None,
            tail_queue_fraction_min=min(fractions) if fractions else None,
        )
    return result


def save(path: Path, value) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def load_rows(folder: Path) -> list[dict]:
    path = folder / "measured" / "requests.csv"
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    keep = []
    for row in rows:
        if row.get("warmup") == "true" or row.get("request_state") == "outside_send_window":
            continue
        row["_ok"] = row.get("status_code") == "200" and row.get("request_state") == "completed"
        row["_ttft"] = ledger.client_ttft(row)
        row["_timeout"] = ledger.is_timeout(row)
        row["_client_tpot"] = ledger.num(row, "client_tpot_valid_ms") if row.get("client_tpot_state") == "valid" else None
        row["_mock_tpot"] = ledger.num(row, "mock_decode_valid_ms_per_work_unit") if row.get("generation_state") == "valid" else None
        row["_prompt"] = ledger.num(row, "prompt_tokens")
        row["_output"] = ledger.num(row, "completion_tokens")
        row["_max_tokens"] = ledger.num(row, "max_tokens")
        keep.append(row)
    return keep


def parse_lines(path: Path) -> list[dict]:
    """Parse every JSON object in a log file, with or without a log prefix.

    The parsers must not depend on the exact separator spacing of the writer,
    so the record is located and parsed rather than matched as a substring.
    """
    if not path.exists():
        return []
    records = []
    with path.open(encoding="utf-8", errors="replace") as handle:
        for line in handle:
            line = line.strip()
            if not line or "{" not in line:
                continue
            start = line.find("{")
            try:
                record = json.loads(line[start:])
            except json.JSONDecodeError:
                continue
            if isinstance(record, dict):
                records.append(record)
    return records


def gateway_records(folder: Path) -> list[dict]:
    return [record for record in parse_lines(folder / "gateway.log") if record.get("msg") == "request"]


def gateway_logs(folder: Path) -> dict[str, dict]:
    """Per-request gateway segments, keyed by request id."""
    logs = {}
    for record in gateway_records(folder):
        request_id = record.get("request_id")
        if not request_id:
            continue
        segments = {}
        raw = record.get("phase_segments")
        if isinstance(raw, dict):
            for key, value in raw.items():
                if isinstance(key, str) and key.endswith("_ms"):
                    try:
                        segments[key[:-3]] = float(value)
                    except (TypeError, ValueError):
                        continue
        logs[request_id] = {
            "segments": segments,
            "retries": int(record.get("retries") or 0),
            "redispatch": int(record.get("queue_redispatch_attempts") or 0),
            "cache_layer": record.get("cache_layer") or "",
            "backend_id": record.get("backend_id") or "",
            "gateway_ttft_ms": ledger.num(record, "first_visible_ttft_ms"),
            "gateway_accept_to_active_ns": ledger.num(record, "gateway_accept_to_active_ns"),
            "gateway_active_to_handler_ns": ledger.num(record, "gateway_active_to_handler_ns"),
            "status": record.get("status"),
            "queue_reject": record.get("queue_reject"),
        }
    return logs


def tail_fraction(rows: list[dict], logs: dict[str, dict]) -> dict:
    """Per request queue_wait / own client TTFT, then the mean over the slowest 1%."""
    usable = sorted(((row["_ttft"], row) for row in rows
                     if row["_ok"] and row["_ttft"] is not None), key=lambda item: item[0])
    if not usable:
        return {"tail_n": 0, "tail_fraction_mean": None, "observed_queue_n": 0}
    tail_n = max(1, math.ceil(len(usable) * 0.01))
    fractions, observed = [], 0
    for _, row in usable[-tail_n:]:
        log = logs.get(row.get("request_id") or "")
        if not log:
            continue
        ttft = row["_ttft"]
        if not ttft or ttft <= 0:
            continue
        if "queue_wait" in log["segments"]:
            observed += 1
        fractions.append(log["segments"].get("queue_wait", 0.0) / ttft)
    return {
        "tail_n": tail_n,
        "tail_pair_n": len(fractions),
        "tail_fraction_mean": sum(fractions) / len(fractions) if fractions else None,
        "observed_queue_n": observed,
        "semantics": "queue_wait / this request's own client TTFT, averaged over the slowest ceil(N*1%) successful requests",
    }


def event_coverage(rows: list[dict]) -> dict:
    flags = ["request_prep_observed", "request_written_observed", "first_response_byte_observed",
             "response_headers_available_observed"]
    counts = {flag: sum(row.get(flag) == "true" for row in rows) for flag in flags}
    return {"counts": counts, "n": len(rows),
            "complete": sum(all(row.get(flag) == "true" for flag in flags) for row in rows)}


def node_distribution(rows: list[dict]) -> dict:
    counts = Counter(row.get("backend_id") or "unassigned" for row in rows)
    total = sum(counts.values()) or 1
    return {"counts": dict(counts), "share": {name: value / total for name, value in counts.items()}}


def mock_stage_records(folder: Path) -> list[dict]:
    found = []
    for path in sorted(folder.glob("mock-*.log")):
        for record in parse_lines(path):
            if record.get("event") != "mock_request_stages":
                continue
            record["_node_file"] = path.name
            found.append(record)
    return found


def analyze_round(folder: Path, protocol: dict) -> dict:
    rows = load_rows(folder)
    logs = gateway_logs(folder)
    records = gateway_records(folder)
    record_map = {record.get("request_id"): record for record in records if record.get("request_id")}
    offered = len(rows)
    success = [row for row in rows if row["_ok"]]
    status_counts = Counter(row.get("status_code") or "" for row in rows)
    state_counts = Counter(row.get("request_state") or "" for row in rows)
    transport_failures = sum(1 for row in rows if row.get("status_code") == "0")
    http_429 = status_counts.get("429", 0)
    http_503 = status_counts.get("503", 0)
    status_200_incomplete = sum(1 for row in rows if row.get("status_code") == "200" and not row["_ok"])
    client_deadline = sum(1 for row in rows if row.get("request_state") == "request_timeout")
    visible_retries = sum(1 for row in rows if int(row.get("client_attempts") or 1) > 1
                           or (logs.get(row.get("request_id") or "") or {}).get("retries", 0) > 0)
    redispatch_rows = [(logs.get(row.get("request_id") or "") or {}).get("redispatch", 0) for row in rows]
    redispatch_positive = sum(1 for value in redispatch_rows if value > 0)
    short_output = sum(1 for row in success if row["_output"] is not None and row["_max_tokens"] is not None
                       and row["_output"] != row["_max_tokens"])
    reject_reasons = Counter(record.get("queue_reject") for record in records
                             if record.get("queue_reject"))
    reject_reasons_by_status = Counter(f"{record.get('status')}/{record.get('queue_reject')}"
                                       for record in records if record.get("queue_reject"))
    failed_rows = [row for row in rows if not row["_ok"]]
    success_queue = [logs[row["request_id"]]["segments"]["queue_wait"]
                     for row in success if row.get("request_id") in logs
                     and "queue_wait" in logs[row["request_id"]]["segments"]]
    failed_queue = [logs[row["request_id"]]["segments"]["queue_wait"]
                    for row in failed_rows if row.get("request_id") in logs
                    and "queue_wait" in logs[row["request_id"]]["segments"]]
    ttft_values = [row["_ttft"] for row in success if row["_ttft"] is not None]
    client_tpot = [row["_client_tpot"] for row in success if row["_client_tpot"] is not None]
    mock_tpot = [row["_mock_tpot"] for row in success if row["_mock_tpot"] is not None]
    dispatch_lag = [ledger.num(row, "dispatch_lag_ns") / 1e6 for row in rows
                    if ledger.num(row, "dispatch_lag_ns") is not None]
    load = ledger.load_rho(folder)
    stages = mock_stage_records(folder)
    completed_stages = [record for record in stages if record.get("status") == "completed"]
    stage_fields = ["queue_threshold", "queue_slope_ms", "max_queue_delay_ms", "batch_profile",
                    "batch_threshold", "batch_slope", "batch_max_multiple"]
    effective = {field: sorted({record.get(field) for record in completed_stages if record.get(field) is not None})
                 for field in stage_fields}
    prompt_values = [row["_prompt"] for row in rows if row["_prompt"] is not None]
    identity = {
        "offered_rows": offered,
        "unique_trace_index": len({row.get("trace_index") for row in rows}),
        "unique_request_id": len({row.get("request_id") for row in rows if row.get("request_id")}),
        "known_request_id": sum(1 for row in rows if row.get("request_id")),
        "duplicate_trace_index": offered - len({row.get("trace_index") for row in rows}),
    }
    identity["valid"] = (identity["unique_trace_index"] == offered
                         and identity["unique_request_id"] == identity["known_request_id"]
                         and identity["duplicate_trace_index"] == 0)
    result = dict(
        folder=folder.name,
        tpot_sensitivity=tpot_sensitivity(folder, protocol),
        offered=offered,
        success=len(success),
        error_rate=(offered - len(success)) / offered if offered else None,
        failure_breakdown=dict(
            transport_failure_status0=transport_failures,
            http_429=http_429,
            http_503=http_503,
            http_200_incomplete=status_200_incomplete,
            client_deadline_timeout=client_deadline,
            other=offered - len(success) - transport_failures - http_429 - http_503
            - status_200_incomplete - client_deadline,
        ),
        status_counts={key: value for key, value in status_counts.items()},
        request_state_counts={key: value for key, value in state_counts.items()},
        queue_reject_reasons=dict(reject_reasons),
        queue_reject_by_status=dict(reject_reasons_by_status),
        visible_application_retry_n=visible_retries,
        queue_redispatch_n=redispatch_positive,
        queue_redispatch_attempts_max=max(redispatch_rows) if redispatch_rows else 0,
        short_output_n=short_output,
        ttft_ms=ledger.quantiles(ttft_values),
        client_tpot_ms=ledger.quantiles(client_tpot),
        mock_decode_tpot_ms_per_work_unit=ledger.quantiles(mock_tpot),
        valid_client_tpot_samples=len(client_tpot),
        valid_mock_tpot_samples=len(mock_tpot),
        dispatch_lag_ms=ledger.quantiles(dispatch_lag),
        gateway_queue_wait_success_ms=ledger.quantiles(success_queue),
        gateway_queue_wait_failed_ms=ledger.quantiles(failed_queue),
        queue_wait_observed_success_n=len(success_queue),
        queue_wait_observed_failed_n=len(failed_queue),
        tail_queue_fraction=tail_fraction(rows, logs),
        tail_attribution=tail_attribution(rows, record_map, logs),
        event_coverage=event_coverage(rows),
        node_distribution=node_distribution(rows),
        load=load,
        prompt_tokens=ledger.quantiles(prompt_values),
        identity=identity,
        mock_effective_params=effective,
        mock_stage_records=len(stages),
        mock_stage_completed=len(completed_stages),
        stable_gate=bool(offered and len(success) == offered and not short_output and identity["valid"]),
    )
    return result


def scheduling_key_discrimination(folder: Path, rounds: list[dict]) -> dict:
    """Does the scheduling key actually differ between candidates in this trace?"""
    classes = ledger.load_trace_class(folder / "trace-120.jsonl") if (folder / "trace-120.jsonl").exists() else {}
    if not classes:
        for path in sorted(folder.glob("trace-*.jsonl")):
            classes = ledger.load_trace_class(path)
            break
    counts = Counter(classes.values())
    nodes = {}
    for record in rounds:
        for name, body in record["load"].get("nodes", {}).items():
            entry = nodes.setdefault(name, {})
            entry["rho_mean"] = body["rho"].get("mean")
            entry["inflight_mean"] = body["inflight"].get("mean")
            entry["inflight_p99"] = body["inflight"].get("p99")
            entry["inflight_max"] = body["inflight"].get("max")
    return {
        "input_class_counts": dict(counts),
        "input_class_total": sum(counts.values()),
        "input_class_discrimination": len(counts) > 1,
        "per_node_load": {name: body for name, body in nodes.items()},
        "node_speed_classes": "node-1/node-3 fast (438ms), node-2/node-4 slow (876ms)",
    }


def markdown_report(out: Path, protocol: dict, rounds: list[dict], summary: dict, summary_note: dict) -> str:
    lines = ["# 稳定区间复验与调度/TPOT 诊断", "",
             f"目的：{protocol.get('purpose')}。arm：{protocol.get('arm')}。"
             f"探索性标记：{protocol.get('exploratory')}。", "",
             "所有分位数为 nearest-rank，按轮分别报告，不合并三轮重算 P99。", "",
             "## 每轮结果", "",
             "| 轮 | RPS | offered | 成功 | 错误率 | status=0 | 429 | 503 | 200但不完整 | 客户端截止超时 | 可见重试 | 复检次数>0 | 输出不足 | 身份审计 | 稳定门槛 |",
             "| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |"]
    for record in rounds:
        failure = record["failure_breakdown"]
        lines.append(f"| {record['round']} | {record['rate']:g} | {record['offered']} | {record['success']} | "
                     f"{ledger.pct(record['error_rate'])} | {failure['transport_failure_status0']} | {failure['http_429']} | "
                     f"{failure['http_503']} | {failure['http_200_incomplete']} | {failure['client_deadline_timeout']} | "
                     f"{record['visible_application_retry_n']} | {record['queue_redispatch_n']} | {record['short_output_n']} | "
                     f"{record['identity']['valid']} | {record['stable_gate']} |")
    lines += ["", "## 延迟与 TPOT", "",
              "| 轮 | RPS | TTFT P99 ms | 客户端 TPOT P99 ms | Mock 完整 decode TPOT P99 ms/单位 | 有效 Mock TPOT 样本 | 派发滞后 P99 ms |",
              "| ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for record in rounds:
        lines.append(f"| {record['round']} | {record['rate']:g} | {ledger.f(record['ttft_ms']['p99'])} | "
                     f"{ledger.f(record['client_tpot_ms']['p99'], 3)} | "
                     f"{ledger.f(record['mock_decode_tpot_ms_per_work_unit']['p99'], 3)} | "
                     f"{record['valid_mock_tpot_samples']} | {ledger.f(record['dispatch_lag_ms']['p99'])} |")
    lines += ["", "## 网关排队（成功与失败分开）", "",
              "| 轮 | RPS | 成功请求 queue_wait P50/P99 ms | 失败请求 queue_wait P50/P99 ms | 尾部排队比例均值 | 尾部配对n |",
              "| ---: | ---: | ---: | ---: | ---: | ---: |"]
    for record in rounds:
        success_q = record["gateway_queue_wait_success_ms"]
        failed_q = record["gateway_queue_wait_failed_ms"]
        tail = record["tail_queue_fraction"]
        lines.append(f"| {record['round']} | {record['rate']:g} | {ledger.f(success_q['p50'])}/{ledger.f(success_q['p99'])} | "
                     f"{ledger.f(failed_q['p50'])}/{ledger.f(failed_q['p99'])} | "
                     f"{ledger.pct(tail['tail_fraction_mean'])} | {tail['tail_pair_n']} |")
    lines += ["", "## 每节点在途与后端等待", "",
              "在途÷max_inflight 是准入槽占比，不是 GPU 利用率。", "",
              "| 轮 | RPS | 集群槽占比均值 | 集群在途均值 | 集群后端等待均值 | 各节点在途均值 |",
              "| ---: | ---: | ---: | ---: | ---: | --- |"]
    for record in rounds:
        load = record["load"]
        per_node = " / ".join(
            f"{name}:{ledger.f(body['inflight']['mean'])}" for name, body in sorted(load.get("nodes", {}).items()))
        lines.append(f"| {record['round']} | {record['rate']:g} | {ledger.pct(load.get('cluster_rho', {}).get('mean'))} | "
                     f"{ledger.f(load.get('cluster_inflight', {}).get('mean'))} | "
                     f"{ledger.f(load.get('cluster_waiting', {}).get('mean'))} | {per_node} |")
    lines += ["", "## 事件覆盖率", "",
              "| 轮 | RPS | 完整窗口n | prep | written | first_byte | headers |", "| ---: | ---: | ---: | ---: | ---: | ---: |"]
    for record in rounds:
        coverage = record["event_coverage"]
        counts = coverage["counts"]
        lines.append(f"| {record['round']} | {record['rate']:g} | {coverage['complete']} | {counts['request_prep_observed']} | "
                     f"{counts['request_written_observed']} | {counts['first_response_byte_observed']} | "
                     f"{counts['response_headers_available_observed']} |")
    lines += ["", "## 跨轮汇总（按档，不合并样本）", "",
              "| RPS | 轮数 | 三轮均通过稳定门槛 | 失败率均值/最大 | 尾部排队比例（各轮） | 尾部排队比例最大 |",
              "| ---: | ---: | --- | ---: | --- | ---: |"]
    for rate, body in summary.items():
        fractions = " / ".join(ledger.pct(value) for value in body["tail_queue_fraction_per_round"])
        lines.append(f"| {rate:g} | {body['repetitions']} | {body['stable_gate_all_rounds']} | "
                     f"{ledger.pct(body['error_rate_mean'])} / {ledger.pct(body['error_rate_max'])} | {fractions} | "
                     f"{ledger.pct(body['tail_queue_fraction_max'])} |")
    lines += ["", "## 尾部来源分解（最慢1%成功请求）", "",
              "ingress = 客户端 ready 到网关 handler 开始的时延；它是**进入网关之前**的一段，"
              "不属于网关排队、选点或上游调用。first-on-conn = 该请求是其连接上的第一个请求"
              "（网关只对连接首请求记录 accept 时标）。", "",
              "| 轮 | RPS | 尾部n | ingress P50/P99 ms | 网关 queue_wait P50 ms | 上游 headers P50 ms | 首请求占比 | 慢节点占比 | ingress 占均值 TTFT |",
              "| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for record in rounds:
        attribution = record.get("tail_attribution") or {}
        tail = attribution.get("tail") or {}
        if not tail:
            continue
        lines.append(f"| {record['round']} | {record['rate']:g} | {tail['n']} | "
                     f"{ledger.f(tail['ingress_ms']['p50'])}/{ledger.f(tail['ingress_ms']['p99'])} | "
                     f"{ledger.f(tail['gateway_queue_wait_ms']['p50'])} | {ledger.f(tail['upstream_headers_ms']['p50'])} | "
                     f"{ledger.pct(tail['first_request_on_connection_share'])} | {ledger.pct(tail['slow_node_share'])} | "
                     f"{ledger.pct(tail['ingress_share_of_mean_ttft'])} |")
    lines += ["", "## 调度键区分度", "",
              f"- 轨迹输入档分布：{summary_note.get('input_class_counts')}（共 {summary_note.get('input_class_total')} 条）",
              f"- 输入档有区分度：{summary_note.get('input_class_discrimination')}；"
              f"节点快慢类别：{summary_note.get('node_speed_classes')}",
              "- 调度键在轨迹中的区分度由输入档分布与各节点实际在途共同决定，二者已在上面的表里逐轮给出。", "",
              "## Mock TPOT 曲线敏感区（由 Mock 自身 decode 睡眠反推生效在途）", "",
              "| 轮 | RPS | 完成样本 | 睡眠/工作单位 P50 ms | 墙钟/工作单位 P50 ms | 持平段(≤阈值) | 线性敏感段 | 封顶段 | 反推在途 P50 |",
              "| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for record in rounds:
        sens = record["tpot_sensitivity"]
        share = sens["regime_share"] or {}
        lines.append(f"| {record['round']} | {record['rate']:g} | {sens['n_measured']} | "
                     f"{ledger.f(sens['sleep_per_work_unit_ms']['p50'], 3)} | "
                     f"{ledger.f(sens['wall_per_work_unit_ms']['p50'], 3)} | "
                     f"{ledger.pct(share.get('flat_le_threshold'))} | {ledger.pct(share.get('sensitive'))} | "
                     f"{ledger.pct(share.get('capped'))} | "
                     f"{ledger.f(sens['inferred_inflight_exact']['p50'], 1)} |")
    lines += ["", "封顶段与持平段只给出在途的上下界；线性敏感段内可以反推 Mock 当时看到的全请求在途量。", ""]
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("--label", default="STABILITY")
    args = parser.parse_args()
    out = args.directory.resolve()
    protocol = json.loads((out / "protocol.json").read_text(encoding="utf-8"))
    runs = json.loads((out / "runs.json").read_text(encoding="utf-8"))["runs"] if (out / "runs.json").exists() else []
    rounds = []
    for meta in runs:
        record = analyze_round(out / meta["folder"], protocol)
        record["round"] = meta["round"]
        record["rate"] = meta["rate"]
        record["arm"] = meta["arm"]
        rounds.append(record)
    summary = cross_round(rounds)
    summary_note = scheduling_key_discrimination(out, rounds)
    audit = dict(protocol=protocol, rounds=rounds, cross_round=summary,
                 scheduling_key=summary_note)
    save(out / "stability-audit.json", audit)
    (out / f"{args.label}.md").write_text(markdown_report(out, protocol, rounds, summary, summary_note), encoding="utf-8")
    print(json.dumps(dict(rounds=len(rounds), out=str(out)), ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
