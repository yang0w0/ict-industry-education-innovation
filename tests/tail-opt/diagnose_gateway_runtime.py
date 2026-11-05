#!/usr/bin/env python3
"""Recompute the gateway ingress / tail attribution from raw evidence only.

The input is an evidence directory produced by `run_stability_matrix.py` (or by
`run_gateway_diagnosis.py`): one sub directory per round, each holding the
client CSV (`measured/requests.csv`) and the gateway access log (`gateway.log`).

Everything below is recomputed from those two raw files.  Nothing is copied
from a previous report, and no number is inherited from the prose.

Why this script exists
-----------------------
The previous report called the client-side `ingress_ms` window "the delay
between the request being sent and the gateway handler starting".  The code
says otherwise:

  * `tools/loadgen/main.go` stamps `X-Client-Ready-Unix-Nano` **before**
    `client.Do`, so the stamp is taken *before* connection acquisition, dial
    and request write.  `internal/api/server.go` subtracts that stamp from the
    handler start, so `ingress_ms` is "client ready -> gateway handler start",
    which still contains every client-side wait.
  * The gateway only stamps `gateway_accept_to_active_ns` for the *first*
    request of a connection, and it is taken **after** `Accept` returned.
    Kernel-side queueing before `Accept` is therefore invisible to it.

This script separates the client-side windows (all measured with the Go
monotonic clock inside the loadgen process) so that the client wait and the
server wait can be attributed instead of guessed.

Output is a single JSON document; `--markdown` also writes a human-readable
summary table.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import analyze_baseline_ledger as ledger

MS = 1_000_000.0
SLOW_NODES = ledger.SLOW
FAST_NODES = ledger.FAST


# --------------------------------------------------------------------------
# raw readers
# --------------------------------------------------------------------------
def load_client_rows(folder: Path) -> list[dict]:
    """Read the client CSV into rows with the observation flags kept apart.

    A missing observation (the client never saw the event) and a measured zero
    are different facts and must not collapse into the same value.
    """
    path = folder / "measured" / "requests.csv"
    with path.open(encoding="utf-8-sig", newline="") as handle:
        raw = list(csv.DictReader(handle))
    rows = []
    for row in raw:
        if row.get("warmup") == "true":
            continue
        if row.get("request_state") == "outside_send_window":
            continue
        rows.append(row)
    return rows


def load_gateway_records(folder: Path) -> dict[str, dict]:
    """Gateway access-log records keyed by request id.

    Two shapes are accepted: the raw access log (`msg == "request"`) and the
    report-scoped trim produced by `compact_for_report.py`, which drops `msg`
    but keeps `request_id`, `status` and `ts`.
    """
    path = folder / "gateway.log"
    records: dict[str, dict] = {}
    if not path.exists():
        return records
    with path.open(encoding="utf-8", errors="replace") as handle:
        for line in handle:
            start = line.find("{")
            if start < 0:
                continue
            try:
                record = json.loads(line[start:])
            except json.JSONDecodeError:
                continue
            if not isinstance(record, dict):
                continue
            if record.get("msg") != "request":
                if not (record.get("request_id") and "status" in record):
                    continue
            request_id = record.get("request_id")
            if request_id:
                records[request_id] = record
    return records


# --------------------------------------------------------------------------
# transport error taxonomy
# --------------------------------------------------------------------------
TRANSPORT_PATTERNS = (
    ("connection_refused", re.compile(r"connection refused|actively refused|\brefused\b", re.I)),
    ("connection_reset", re.compile(r"connection reset|reset by peer|winsock.*reset", re.I)),
    ("eof", re.compile(r"\bEOF\b|unexpected end of file", re.I)),
    ("dial_timeout", re.compile(r"dial tcp .*(timeout|timed out)|context deadline exceeded.*dial", re.I)),
    ("read_timeout", re.compile(r"(Client\.Timeout|context deadline exceeded)", re.I)),
    ("broken_pipe", re.compile(r"broken pipe", re.I)),
    ("connection_closed", re.compile(r"connection.*closed|server closed", re.I)),
)


def classify_transport_error(text: str) -> str:
    """Classify a `status=0` row by its actual error text.

    `status=0` only means "no HTTP status was obtained".  The concrete reason
    has to be read from the error string; anything that does not match a known
    pattern stays `unknown` instead of being folded into a guessed class.
    """
    if not text:
        return "empty_error"
    for name, pattern in TRANSPORT_PATTERNS:
        if pattern.search(text):
            return name
    return "unknown"


# --------------------------------------------------------------------------
# client-side window decomposition
# --------------------------------------------------------------------------
def _int(row: dict, key: str):
    raw = row.get(key)
    if raw is None or raw == "":
        return None
    try:
        return int(raw)
    except ValueError:
        return None


def _observed(row: dict, flag: str) -> bool:
    return row.get(flag) == "true"


def client_windows(row: dict) -> dict:
    """Split the client-side timeline into monotonic windows.

    The loadgen records, all relative to `StartedAt` inside one process:
      prep        : StartedAt -> ready stamp (JSON encode + request build)
      conn_wait   : GetConn -> GotConn (pool wait **or** dial)
      wrote       : StartedAt -> WroteRequest
      first_byte  : StartedAt -> GotFirstResponseByte
      total       : StartedAt -> end

    `server_think` = first_byte - wrote is the window in which the request was
    already fully on the wire and the client was still waiting for the first
    response byte.  It contains the kernel accept queue wait and the gateway's
    own read/parse/queue time, and it is the only *same-process monotonic*
    measurement that covers that stretch.
    """
    prep = _int(row, "request_prep_elapsed_ns")
    conn_wait = _int(row, "connection_wait_ns")
    wrote = _int(row, "request_written_elapsed_ns")
    first_byte = _int(row, "first_response_byte_elapsed_ns")
    total = _int(row, "total_elapsed_ns")

    out = {
        "prep_ms": prep / MS if prep is not None else None,
        "conn_wait_ms": conn_wait / MS if conn_wait is not None else None,
        "conn_wait_observed": _observed(row, "connection_wait_observed"),
        "wrote_ms": wrote / MS if wrote is not None else None,
        "first_byte_ms": first_byte / MS if first_byte is not None else None,
        "total_ms": total / MS if total is not None else None,
        "write_events": _int(row, "request_write_events"),
        "first_byte_events": _int(row, "first_response_byte_events"),
    }
    if wrote is not None and first_byte is not None:
        out["server_think_ms"] = (first_byte - wrote) / MS
    else:
        out["server_think_ms"] = None
    # Time spent between the connection was obtained and the request was written.
    if wrote is not None:
        base = 0.0
        if prep is not None:
            base += prep / MS
        if conn_wait is not None:
            base += conn_wait / MS
        out["write_phase_ms"] = (wrote / MS) - base
    else:
        out["write_phase_ms"] = None
    return out


# --------------------------------------------------------------------------
# grouping helpers
# --------------------------------------------------------------------------
def is_success(row: dict) -> bool:
    return row.get("status_code") == "200" and row.get("request_state") == "completed"


def client_ttft(row: dict):
    value = ledger.client_ttft(row)
    return value if value and value > 0 else None


def quantiles(values: list[float]) -> dict:
    if not values:
        return {"n": 0, "p50": None, "p95": None, "p99": None, "max": None, "mean": None}
    return {
        "n": len(values),
        "p50": ledger.percentile(values, 0.50),
        "p95": ledger.percentile(values, 0.95),
        "p99": ledger.percentile(values, 0.99),
        "max": max(values),
        "mean": sum(values) / len(values),
    }


def summarize_group(rows: list[dict], records: dict[str, dict]) -> dict:
    """Aggregate the client and gateway windows of one request group."""
    ingress, server_think, conn_wait, write_phase, prep = [], [], [], [], []
    accept_to_active, active_to_handler, queue_wait, upstream = [], [], [], []
    first_conn = 0
    paired = 0
    slow_node = 0
    backends: Counter = Counter()
    ingress_minus_client = []
    for row in rows:
        windows = client_windows(row)
        for key, bucket in (("server_think_ms", server_think), ("conn_wait_ms", conn_wait),
                            ("write_phase_ms", write_phase), ("prep_ms", prep)):
            value = windows.get(key)
            if value is not None:
                bucket.append(value)
        record = records.get(row.get("request_id") or "")
        if not record:
            continue
        paired += 1
        ingress_value = record.get("ingress_ms")
        if isinstance(ingress_value, (int, float)):
            ingress.append(float(ingress_value))
            client_total = 0.0
            complete = True
            for key in ("conn_wait_ms", "write_phase_ms", "server_think_ms"):
                value = windows.get(key)
                if value is None:
                    complete = False
                    break
                client_total += value
            if complete:
                ingress_minus_client.append(float(ingress_value) - client_total)
        if record.get("gateway_accept_to_active_ns") is not None:
            accept_to_active.append(record["gateway_accept_to_active_ns"] / MS)
            first_conn += 1
        if record.get("gateway_active_to_handler_ns") is not None:
            active_to_handler.append(record["gateway_active_to_handler_ns"] / MS)
        segments = record.get("phase_segments")
        if isinstance(segments, dict):
            if isinstance(segments.get("queue_wait"), (int, float)):
                queue_wait.append(float(segments["queue_wait"]))
            if isinstance(segments.get("upstream_headers"), (int, float)):
                upstream.append(float(segments["upstream_headers"]))
        backend = record.get("backend_id") or "unassigned"
        backends[backend] += 1
        if backend in SLOW_NODES:
            slow_node += 1
    return {
        "n": len(rows),
        "paired_n": paired,
        "client_ttft_ms": quantiles([client_ttft(r) for r in rows if client_ttft(r)]),
        "client_total_ms": quantiles([w for w in (client_windows(r).get("total_ms") for r in rows) if w]),
        "ingress_ms": quantiles(ingress),
        "client_conn_wait_ms": quantiles(conn_wait),
        "client_write_phase_ms": quantiles(write_phase),
        "client_server_think_ms": quantiles(server_think),
        "client_prep_ms": quantiles(prep),
        "gateway_accept_to_active_ms": quantiles(accept_to_active),
        "gateway_active_to_handler_ms": quantiles(active_to_handler),
        "gateway_queue_wait_ms": quantiles(queue_wait),
        "gateway_upstream_headers_ms": quantiles(upstream),
        "ingress_minus_client_windows_ms": quantiles(ingress_minus_client),
        "first_request_on_connection_n": first_conn,
        "first_request_on_connection_share": (first_conn / paired) if paired else None,
        "slow_node_n": slow_node,
        "slow_node_share": (slow_node / paired) if paired else None,
        "backend_counts": dict(backends),
    }


# --------------------------------------------------------------------------
# ledger: counts, failures, 503 accounting
# --------------------------------------------------------------------------
def ledger_of(folder: Path, rows: list[dict], records: dict[str, dict]) -> dict:
    status_counts: Counter = Counter()
    state_counts: Counter = Counter()
    transport_errors: Counter = Counter()
    transport_samples: dict[str, str] = {}
    http_errors: Counter = Counter()
    timeouts = 0
    inflight = 0
    output_incomplete = 0
    success = 0
    for row in rows:
        status = row.get("status_code") or ""
        status_counts[status] += 1
        state_counts[row.get("request_state") or ""] += 1
        if row.get("in_flight") == "true":
            inflight += 1
        if is_success(row):
            success += 1
            if row.get("response_complete") != "true":
                output_incomplete += 1
            continue
        error = row.get("error") or ""
        if status == "0":
            category = classify_transport_error(error)
            transport_errors[category] += 1
            transport_samples.setdefault(category, error)
        elif status:
            http_errors[status] += 1
            if ledger.is_timeout(row):
                timeouts += 1
    # 503 accounting: which reject reason, and how many rechecks were used.
    rejects: Counter = Counter()
    redispatch_max = 0
    redispatch_values = []
    for record in records.values():
        reject = record.get("queue_reject")
        if reject:
            rejects[str(reject)] += 1
            value = record.get("queue_redispatch_attempts")
            if isinstance(value, (int, float)):
                redispatch_values.append(int(value))
                redispatch_max = max(redispatch_max, int(value))
    return {
        "offered": len(rows),
        "success": success,
        "failed": len(rows) - success,
        "status_counts": dict(status_counts),
        "request_state_counts": dict(state_counts),
        "transport_error_counts": dict(transport_errors),
        "transport_error_samples": transport_samples,
        "http_error_counts": dict(http_errors),
        "client_timeout_rows": timeouts,
        "in_flight_rows": inflight,
        "http_200_but_incomplete": output_incomplete,
        "gateway_records": len(records),
        "queue_reject_counts": dict(rejects),
        "queue_redispatch_max": redispatch_max,
        "queue_redispatch_p50": (ledger.percentile(redispatch_values, 0.50) if redispatch_values else None),
        "queue_redispatch_n": len(redispatch_values),
    }


# --------------------------------------------------------------------------
# per-group analysis
# --------------------------------------------------------------------------
def select_tail(rows: list[dict]) -> tuple[list[dict], int]:
    """The tail of one round: the slowest ceil(N*1%) **successful** requests.

    "Slowest" is ranked by the client's own TTFT.  Failed rows are never part
    of the tail, because a failed request has no latency to be slow about.
    """
    successes = [row for row in rows if is_success(row)]
    scored = sorted(((client_ttft(row), row) for row in successes if client_ttft(row)),
                    key=lambda item: item[0])
    if not scored:
        return [], 0
    tail_n = max(1, math.ceil(len(scored) * 0.01))
    return [row for _, row in scored[-tail_n:]], tail_n


def analyze_group(folder: Path) -> dict:
    rows = load_client_rows(folder)
    records = load_gateway_records(folder)
    successes = [row for row in rows if is_success(row)]
    tail_rows, tail_n = select_tail(rows)
    return {
        "folder": folder.name,
        "ledger": ledger_of(folder, rows, records),
        "tail": {
            "definition": "slowest ceil(N*1%) successful requests by client TTFT",
            "tail_n": tail_n,
            "summary": summarize_group(tail_rows, records),
        },
        "whole_success": summarize_group(successes, records),
    }


def analyze_matrix(root: Path, only: list[str] | None = None) -> dict:
    folders = sorted(path for path in root.iterdir() if path.is_dir())
    if only:
        folders = [path for path in folders if path.name in only]
    groups = [analyze_group(folder) for folder in folders]
    return {
        "evidence_dir": str(root),
        "groups": groups,
    }


def markdown(result: dict) -> str:
    lines = ["# 逐组重算结果（原始数据）", ""]
    lines.append("| 组 | offered | 成功 | 传输失败分类 | HTTP 错误 | 尾部n | 尾部首请求占比 | ingress P50 | 客户端 conn_wait P50 | 客户端 server_think P50 | accept→active P50 |")
    lines.append("| --- | ---: | ---: | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |")
    for group in result["groups"]:
        led = group["ledger"]
        tail = group["tail"]["summary"]
        transport = ", ".join(f"{k}×{v}" for k, v in sorted(led["transport_error_counts"].items())) or "-"
        http = ", ".join(f"{k}×{v}" for k, v in sorted(led["http_error_counts"].items())) or "-"
        lines.append(
            f"| {group['folder']} | {led['offered']} | {led['success']} | {transport} | {http} | "
            f"{group['tail']['tail_n']} | {ledger.pct(tail['first_request_on_connection_share'])} | "
            f"{ledger.f(tail['ingress_ms']['p50'])} | {ledger.f(tail['client_conn_wait_ms']['p50'])} | "
            f"{ledger.f(tail['client_server_think_ms']['p50'])} | {ledger.f(tail['gateway_accept_to_active_ms']['p50'])} |")
    lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("evidence_dir", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--markdown", type=Path)
    parser.add_argument("--group", action="append")
    args = parser.parse_args()
    result = analyze_matrix(args.evidence_dir.resolve(), args.group)
    text = json.dumps(result, ensure_ascii=False, indent=2)
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    if args.markdown:
        args.markdown.write_text(markdown(result), encoding="utf-8")
    if not args.out and not args.markdown:
        print(text)


if __name__ == "__main__":
    main()
