"""Read-only, same-request review of the bounded runtime reproduction campaign."""
from __future__ import annotations

import argparse
from collections import Counter
import datetime
import hashlib
import json
from pathlib import Path

import analyze_baseline_ledger as ledger
import diagnose_gateway_runtime as diag
import runtime_evidence as evidence


def quantiles(values):
    return {"n": len(values), "p50": ledger.percentile(values, .50),
            "p95": ledger.percentile(values, .95), "p99": ledger.percentile(values, .99),
            "min": min(values) if values else None, "max": max(values) if values else None}


def phase(record, name):
    segments = record.get("phase_segments") or {}
    return segments.get(name + "_ms", segments.get(name))


def analyze(folder: Path, expected_indices: list[int], review_legacy: bool = False):
    rows = diag.load_client_rows(folder)
    gateway = diag.load_gateway_records(folder)
    clients = {r["request_id"]: r for r in rows}
    records = {key: record for key, record in gateway.items() if key in clients}
    meta = json.loads((folder / "run.json").read_text(encoding="utf-8"))
    audit = evidence.request_audit(folder / "measured/requests.csv", expected_indices)
    if audit != meta["audit"] and not (review_legacy and meta["audit"].get("contract_version") != evidence.AUDIT_VERSION):
        raise ValueError("current CSV request audit differs from the recorded run audit")
    success = [r for r in rows if diag.is_success(r) and r.get("response_complete") == "true"]
    gaps, ingress, written_wait, queue_wait = [], [], [], []
    accept_gaps, accept_fields = [], Counter()
    candidates, confirmed, invalid_windows = [], [], 0
    for row in rows:
        record = records.get(row["request_id"], {})
        client_ttft = ledger.client_ttft(row)
        handler_ttft = record.get("first_visible_ttft_ms")
        valid_window = (row.get("request_written_observed") == "true"
            and row.get("first_response_byte_observed") == "true"
            and row.get("request_write_events") == "1" and row.get("first_response_byte_events") == "1")
        wait = None
        if valid_window:
            wait = (int(row["first_response_byte_elapsed_ns"])-int(row["request_written_elapsed_ns"]))/1e6
            if wait < 0:
                valid_window = False
        if valid_window:
            written_wait.append(wait)
        else:
            invalid_windows += 1
        gap = client_ttft-handler_ttft if client_ttft is not None and handler_ttft is not None else None
        if gap is not None:
            gaps.append(gap)
        if record.get("ingress_ms") is not None:
            ingress.append(record["ingress_ms"])
        if phase(record, "queue_wait") is not None:
            queue_wait.append(phase(record, "queue_wait"))
        if valid_window and wait >= 10000 and gap is not None and gap >= 1000:
            confirmed.append({"request_id": row["request_id"], "written_to_first_byte_ms": wait,
                              "client_minus_handler_ttft_ms": gap})
        if (row.get("status_code") == "0" or (valid_window and wait >= 10000)
                or (gap is not None and gap >= 1000)):
            candidates.append(row["request_id"])
        for key in ("gateway_accept_wait_ns", "gateway_accept_gap_ns", "gateway_accept_to_connctx_ns",
                    "gateway_accept_return_to_active_ns", "gateway_accept_return_unix_ns"):
            if record.get(key) is not None:
                accept_fields[key] += 1
        if (record.get("gateway_accept_return_unix_ns") is not None
                and row.get("connection_established_observed") == "true"
                and row.get("connection_established_unix_ns") not in (None, "")):
            accept_gaps.append((int(record["gateway_accept_return_unix_ns"])
                                -int(row["connection_established_unix_ns"]))/1e6)
    mock_units, mock_tpot = [], []
    for path in folder.glob("mock-*.log"):
        with path.open(encoding="utf-8") as handle:
            for line in handle:
                record = json.loads(line)
                if record.get("request_id") not in clients:
                    continue
                units = record.get("output_work_units")
                mock_units.append(units)
                if units and record.get("status") == "completed" and record.get("decode_wall_ms") is not None:
                    mock_tpot.append(record["decode_wall_ms"]/units)
    runtime = [json.loads(line) for line in (folder / "runtime-samples.jsonl").read_text(encoding="utf-8").splitlines()]
    cpu = [r for r in runtime if r.get("process_cpu_seconds_total") is not None]
    cpu_rates = [(b["process_cpu_seconds_total"]-a["process_cpu_seconds_total"])/(b["unix"]-a["unix"])
                 for a, b in zip(cpu, cpu[1:]) if b["unix"]>a["unix"]]
    tcp = [r["tcp"] for r in runtime if "tcp" in r]
    node_samples = Counter()
    node_peak = Counter()
    node_waiting = Counter()
    with (folder / "load-samples.jsonl").open(encoding="utf-8") as handle:
        for line in handle:
            sample = json.loads(line)
            for node in sample.get("nodes", []):
                if isinstance(node.get("inflight"), (int, float)):
                    node_samples[node["node"]] += 1
                    node_peak[node["node"]] = max(node_peak[node["node"]], node["inflight"])
                    node_waiting[node["node"]] = max(node_waiting[node["node"]], node.get("waiting", 0))
    led = diag.ledger_of(folder, rows, records)
    captures = []
    for capture in meta.get("profile", {}).values():
        if isinstance(capture, dict) and capture.get("started_unix") is not None:
            overlap = []
            for row in rows:
                start = datetime.datetime.fromisoformat(row["started_at"]).timestamp()
                finish = start+int(row["total_elapsed_ns"])/1e9
                if start <= capture["finished_unix"] and finish >= capture["started_unix"]:
                    overlap.append(row["request_id"])
            captures.append({**capture, "overlap_request_ids": overlap,
                             "overlap_anomaly_candidates": sorted(set(overlap)&set(candidates))})
    return dict(folder=folder.name, audit=audit, recorded_audit=meta["audit"],
        legacy_review=review_legacy, ledger=led, gateway_measured_records=len(records),
        ttft_ms=quantiles([ledger.client_ttft(r) for r in success]),
        client_tpot_ms=quantiles([float(r["client_tpot_valid_ms"]) for r in success
                                  if r.get("client_tpot_valid_ms") not in (None, "")]),
        mock_decode_ms_per_work_unit=quantiles(mock_tpot), mock_records=len(mock_units),
        mock_output_units=dict(Counter(mock_units)), invalid_client_window_rows=invalid_windows,
        written_to_first_byte_ms=quantiles(written_wait), paired_client_minus_handler_ttft_ms=quantiles(gaps),
        ingress_proxy_ms=quantiles(ingress), queue_wait_ms=quantiles(queue_wait),
        anomaly_candidates=candidates, confirmed_long_waits=confirmed, captures=captures,
        accept_field_coverage=dict(accept_fields), connection_pairs=len(accept_gaps),
        signed_dial_to_accept_proxy_ms=quantiles(accept_gaps),
        signs=dict(positive=sum(v>0 for v in accept_gaps), zero=sum(v==0 for v in accept_gaps), negative=sum(v<0 for v in accept_gaps)),
        cpu_samples=len(cpu), cpu_core_equivalent_per_sample=quantiles(cpu_rates),
        time_wait_peak=max((r.get("system_states", {}).get("TIME_WAIT", 0) for r in tcp), default=None),
        node_sample_n=dict(node_samples), node_peak_inflight=dict(node_peak), node_peak_waiting=dict(node_waiting),
        host_before=meta["host_before"], host_after=meta["host_after"])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    protocol = json.loads((args.root / "protocol.json").read_text(encoding="utf-8"))
    trace = Path(protocol["trace"]["path"])
    with trace.open("rb") as handle:
        if hashlib.file_digest(handle, "sha256").hexdigest() != protocol["trace"]["sha256"]:
            raise ValueError("frozen trace hash changed")
    contract = evidence.trace_contract(trace, protocol["count"], protocol["rate"])
    groups = [analyze(args.root/f"{protocol['label']}-r{n}-{protocol['rate']:g}rps", contract["indices"])
              for n in range(1, protocol["rounds"]+1)]
    result = dict(groups=groups, retained_bytes=evidence.directory_bytes(args.root),
                  anomaly_reproduced=any(g["ledger"]["transport_error_counts"] or g["confirmed_long_waits"] for g in groups),
                  note="same-request interval review; wall-clock gaps are signed auxiliary proxies, not kernel residency")
    (args.root/"reproduction-audit.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    for group in groups:
        print(json.dumps({key: group[key] for key in ("folder", "audit", "ledger", "ttft_ms", "client_tpot_ms",
            "mock_decode_ms_per_work_unit", "mock_output_units", "paired_client_minus_handler_ttft_ms",
            "written_to_first_byte_ms", "ingress_proxy_ms", "connection_pairs", "signs", "signed_dial_to_accept_proxy_ms",
            "cpu_samples", "cpu_core_equivalent_per_sample", "time_wait_peak", "node_peak_inflight",
            "confirmed_long_waits", "anomaly_candidates")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
