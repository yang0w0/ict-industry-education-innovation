"""Resource sizing only; main runs after the new native group has fully closed.

One bounded pass of that group's capture sizes snapshot/query records. This does
not rerun source/response/metric proof, contact a service, or mutate old evidence.
"""
import argparse
import base64
import collections
import datetime
import gzip
import hashlib
import json
import math
from pathlib import Path
import statistics
import time


def load(path):
    return json.loads(path.read_bytes())


def utc_ns(value):
    return int(datetime.datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp() * 1e9)


def inventory(path):
    row = load(path)
    if "base_path" not in row:
        files = {item["path"]: item for item in row["files"]}
    else:
        base = path.parent / row["base_path"]
        assert hashlib.sha256(base.read_bytes()).hexdigest() == row["base_sha256"]
        files = {item["path"]: item for item in load(base)["files"]}
        for name in row.get("files_removed", []):
            files.pop(name, None)
        for item in row.get("files_changed", []):
            files[item["path"]] = item
    assert row["logical_bytes"] is not None
    assert sum(item["logical_bytes"] for item in files.values()) == row["logical_bytes"]
    return row, files


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-root", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--formal-seconds", type=int, default=600)
    args = ap.parse_args()
    assert args.run_root.is_absolute() and args.out.is_absolute() and not args.out.exists()
    started, cpu = time.monotonic(), time.process_time()
    run = args.run_root / "run"
    summary = load(run / "summary.json")
    plan = load(run / "frozen-plan.json")
    assert summary["complete"] and summary["first_failure"] is None
    close = summary["stack_close"]
    assert close["all_original_instances_exited"] and not close["cleanup_blocked"]
    assert summary["source_audit"]["evidence_valid"]
    logs = close["gateway_log_gzip"]
    assert logs["state"] == "complete" and logs["closed"]
    assert logs["encoded_cap_bytes"] == 24 * 1048576 and logs["encoded_bytes"] <= logs["encoded_cap_bytes"]
    assert (plan["early_stop_bytes"], plan["hard_limit_bytes"], plan["finish_reserve_bytes"]) == (805306368, 1073741824, 67108864)
    phase = next(row for row in plan["phases"] if row["name"] == "formal")
    formal_rows = [json.loads(line) for line in (run / "formal/responses.jsonl.gz.index.jsonl").read_bytes().splitlines()]
    assert len(formal_rows) == phase["count"]
    first_ns = min(utc_ns(row["http_started_at"]) for row in formal_rows)
    last_ns = max(utc_ns(row["terminal_at"]) for row in formal_rows)
    measured_seconds = phase["count"] / plan["rps"] if "rps" in plan else 200
    assert phase["count"] == 4800 and measured_seconds == 200
    ratio = args.formal_seconds / measured_seconds
    total_ratio = (args.formal_seconds * 24 + 68) / plan["business_chat_cap"]
    captures = run / "native-stack/native-capture"
    capture = load(captures / "capture-summary.json")
    native_path = captures / "native-events.jsonl.gz"
    initial_stamp = native_path.stat()
    max_body = plan["capture_limits"]["max_body_bytes"]
    max_raw = plan["capture_limits"]["max_artifact_bytes"]
    pending, snapshots = {}, []
    grouped = collections.defaultdict(lambda: dict(raw=0, individual_gzip=0, events=0))
    raw_bytes, n_events = 0, 0

    def decode(event):
        body = base64.b64decode(event.get("body_base64", ""), validate=True)
        assert len(body) <= max_body
        headers = {key.lower(): value for key, value in event.get("headers", [])}
        if headers.get("content-encoding") == "gzip":
            body = gzip.decompress(body)
        assert len(body) <= max_body
        return (json.loads(body) if body else None), len(body)

    with gzip.open(native_path, "rb") as stream:
        while True:
            line = stream.readline(2 * max_body + 65537)
            if not line:
                break
            assert len(line) <= 2 * max_body + 65536 and time.monotonic() - started <= 180
            raw_bytes += len(line)
            assert raw_bytes <= max_raw
            event = json.loads(line)
            operation = event["operation_id"]
            if event["kind"] == "native_request":
                target = event["target_path"].split("?")[0]
                is_scroll = target.endswith("/scroll")
                value = decode(event)[0] if is_scroll else None
                group = ("snapshot_request_and_close" if is_scroll else "query" if target.endswith("/query")
                         else "point_put" if event["method"] == "PUT" and "/points" in target else "fixed_preparation")
                pending[operation] = dict(unix_ns=event["event_unix_ns"], group=group,
                                          vector=bool(value.get("with_vector")) if is_scroll else None)
            request = pending[operation]
            group = request["group"]
            if event["kind"] == "native_response" and group == "snapshot_request_and_close":
                group = "vector_snapshot_response" if request["vector"] else "metadata_snapshot_response"
                if request["vector"]:
                    value, decoded_size = decode(event)
                    result = value["result"]
                    assert result.get("next_page_offset") is None
                    snapshots.append(dict(unix_ns=event["event_unix_ns"], points=len(result["points"]),
                                          decoded_bytes=decoded_size))
            period = "formal" if request["unix_ns"] >= first_ns else "prefix"
            row = grouped[group + "/" + period]
            row["raw"] += len(line)
            row["individual_gzip"] += len(gzip.compress(line, compresslevel=9, mtime=0))
            row["events"] += 1
            n_events += 1
    assert n_events == capture["events"] and raw_bytes == capture["raw_canonical_bytes"]
    assert (native_path.stat().st_size, native_path.stat().st_mtime_ns) == (initial_stamp.st_size, initial_stamp.st_mtime_ns)
    formal_snapshots = [row for row in snapshots if row["unix_ns"] >= first_ns]
    assert len(formal_snapshots) >= 2
    cadence = statistics.median((b["unix_ns"] - a["unix_ns"]) / 1e9 for a, b in zip(formal_snapshots, formal_snapshots[1:]))
    point_slope = max(0, formal_snapshots[-1]["points"] - formal_snapshots[0]["points"]) / ((formal_snapshots[-1]["unix_ns"] - formal_snapshots[0]["unix_ns"]) / 1e9)
    projected_snapshots = math.ceil(args.formal_seconds / cadence)
    point_visits = sum(row["points"] for row in formal_snapshots)
    projected_visits = sum(formal_snapshots[0]["points"] + point_slope * cadence * (i + .5) for i in range(projected_snapshots))
    visit_ratio = projected_visits / point_visits
    calibration = capture["event_file_bytes"] / sum(row["individual_gzip"] for row in grouped.values())
    for key, row in grouped.items():
        factor = (1 if key.endswith("/prefix") else visit_ratio if key.split("/")[0] in ("vector_snapshot_response", "metadata_snapshot_response")
                  else projected_snapshots / len(formal_snapshots) if key.startswith("snapshot_request_and_close/") else ratio)
        row.update(factor=factor, projected_raw=math.ceil(row["raw"] * factor),
                   projected_archive_gzip=math.ceil(row["individual_gzip"] * factor * calibration))
    projected_native = sum(row["projected_archive_gzip"] for row in grouped.values())
    projected_native_raw = sum(row["projected_raw"] for row in grouped.values())
    inv_path, = run.glob("inventory/*-before_source_audit.json")
    inv, files = inventory(inv_path)
    categories = collections.Counter()
    for name, row in files.items():
        kind = ("db" if "/runtime/qdrant-storage/" in name else "logs" if "/runtime/logs/" in name
                else "native_gzip" if name.endswith("native-events.jsonl.gz") else "other")
        categories[kind] += row["logical_bytes"]
    actual_gateway_raw = sum(row["raw_bytes"] for row in logs["files"])
    actual_gateway_gzip = logs["encoded_bytes"]
    assert categories["logs"] >= actual_gateway_gzip
    components = dict(db_actual_plus_64MiB_layout=categories["db"] + 64 * 1048576,
        native_archive_gzip=projected_native, other_evidence=math.ceil(categories["other"] * total_ratio),
        other_service_logs=math.ceil((categories["logs"] - actual_gateway_gzip) * total_ratio),
        original_gateway_plain=math.ceil(actual_gateway_raw * total_ratio),
        gateway_gzip_scenario=math.ceil(actual_gateway_gzip * total_ratio))
    running = sum(components[key] for key in ("db_actual_plus_64MiB_layout", "native_archive_gzip", "other_evidence", "other_service_logs", "original_gateway_plain"))
    overlap = running + logs["encoded_cap_bytes"]
    compressed = running - components["original_gateway_plain"] + components["gateway_gzip_scenario"]
    actual_ledger = (run / "source-ledger.json.gz").stat().st_size
    ledger_factor = max(total_ratio, visit_ratio)
    conservative_ledger = math.ceil(actual_ledger * ledger_factor)
    linear_ledger = math.ceil(actual_ledger * total_ratio)
    finish, early = plan["finish_reserve_bytes"], plan["early_stop_bytes"]
    phase_projection = dict(running_plain=running, poststop_plain_gzip_cap_overlap=overlap,
        compressed_before_audit=compressed, poststop_audit_ledger_conservative=compressed + conservative_ledger,
        poststop_audit_ledger_requestlinear_lower_scenario=compressed + linear_ledger,
        historical_max_audit_gate_with_original_estimate=overlap + plan["estimates"]["audit"],
        historical_max_audit_gate_with_conservative_ledger_estimate=overlap + conservative_ledger)
    samples = [json.loads(line) for line in (run / "samples.jsonl").read_bytes().splitlines()]
    measured_samples = {}
    compression_start = min(row["scan_start_unix_ns"] for row in samples if row["stage"] == "before_gzip_closed_gateway_logs")
    audit_start = min(row["scan_start_unix_ns"] for row in samples if row["stage"] == "before_source_audit")
    measured_phase_peaks = collections.defaultdict(lambda: dict(max_logical=None, max_allocated=None, max_partial_logical=None, complete=0, incomplete=0))
    for sample in samples:
        measured_samples[sample["stage"]] = dict(logical=sample.get("logical_bytes"), allocated=sample.get("allocated_bytes"),
            scan_end_unix_ns=sample.get("scan_end_unix_ns"))
        phase_name = ("running_plain" if sample["scan_start_unix_ns"] < compression_start else
                      "poststop_plain_gzip_overlap" if sample["scan_start_unix_ns"] < audit_start else "poststop_audit")
        peak = measured_phase_peaks[phase_name]
        peak["complete" if sample.get("logical_bytes") is not None else "incomplete"] += 1
        for key, field in (("max_logical", "logical_bytes"), ("max_allocated", "allocated_bytes"), ("max_partial_logical", "partial_logical_bytes")):
            value = sample.get(field)
            if type(value) is int:
                peak[key] = value if peak[key] is None else max(peak[key], value)
    report = dict(schema="pd31_B_phased600_resource_sizing_v1", source_run=str(args.run_root),
        summary_sha256=hashlib.sha256((run / "summary.json").read_bytes()).hexdigest(),
        sizing_only_no_source_or_performance_proof=True, all_projections_conditional_not_strict_upper_bounds=True,
        actual=dict(formal_requests=phase["count"], formal_wall_seconds=(last_ns-first_ns)/1e9,
            resources=summary["resources"], phase_sample_peaks=measured_phase_peaks,
            samples_by_stage_last=measured_samples, before_audit_inventory=categories,
            gateway_raw=actual_gateway_raw, gateway_gzip=actual_gateway_gzip, gzip_action_cpu_ns=logs["cpu_ns"],
            gzip_action_wall_ns=logs["wall_ns"], source_ledger_gzip=actual_ledger, native_raw=raw_bytes,
            native_gzip=capture["event_file_bytes"], audit_consumed=summary["source_audit"]["consumed_uncompressed_bytes"]),
        assumptions=dict(formal_seconds=args.formal_seconds, total_request_ratio=total_ratio, formal_ratio=ratio,
            snapshot_cadence=cadence, observed_points_per_second=point_slope, point_visits_ratio=visit_ratio,
            projected_end_points=formal_snapshots[0]["points"]+point_slope*args.formal_seconds,
            last_snapshot_points=formal_snapshots[-1]["points"], last_snapshot_actual_decoded_bytes=formal_snapshots[-1]["decoded_bytes"],
            projected_snapshot_decoded_bytes=math.ceil((formal_snapshots[0]["points"]+point_slope*args.formal_seconds)*formal_snapshots[-1]["decoded_bytes"]/formal_snapshots[-1]["points"]),
            ledger_factor_conservative_scenario=ledger_factor, ledger_factor_has_no_bytewise_upper_bound=True,
            compression_group_calibration=calibration, db_growth_layout_reserve_is_not_guarantee=True),
        native_groups=grouped, projected_components=components,
        phases={key:dict(estimated_bytes=value, with_finish=value+finish, early_headroom=early-value-finish) for key,value in phase_projection.items()},
        resource_limits=dict(early=early, hard=plan["hard_limit_bytes"], finish=finish, gzip_cap=logs["encoded_cap_bytes"]),
        audit_consumed_projection=math.ceil(projected_native_raw+(summary["source_audit"]["consumed_uncompressed_bytes"]-raw_bytes)*total_ratio),
        raw_capture_projection=projected_native_raw,
        boundaries=["Post-stop gzip gives no running-phase reduction.",
            "Every original plaintext byte and full24MiB gzip cap coexist in the overlap scenario.",
            "Runner audit admission currently uses historical diag.maximum, not current compressed root.",
            "Point growth, compression ratio, file layout, optimizer overlap and unsampled transients remain conditional.",
            "No input, Mock curve, success denominator, control gate or resource threshold changed."],
        analysis_cpu_seconds=time.process_time()-cpu, analysis_wall_seconds=time.monotonic()-started)
    encoded = json.dumps(report, ensure_ascii=True, separators=(",", ":"), allow_nan=False).encode()+b"\n"
    assert len(encoded) <= 1048576
    with args.out.open("xb") as dest:
        dest.write(encoded)
    print(json.dumps(dict(out=str(args.out), phases=report["phases"], actual=summary["resources"], analysis_seconds=time.monotonic()-started)))


if __name__ == "__main__":
    main()
