"""Pair native Mock windows and compare Qdrant connection, phase, and socket evidence."""

import argparse
from bisect import bisect_left
from collections import Counter
from datetime import datetime
import json
from pathlib import Path
import re

from audit_source_wait import compare_direct
from mock_joint_ab import HARNESS, load
from replay import distribution, sha256


def phases(rows):
    if any(not 0 <= row["conn_at_us"] <= row["first_byte_at_us"] <= row["total_us"] for row in rows):
        raise ValueError("A successful query lacks ordered connection and response phase clocks")
    totals = [row["total_us"] / 1000 for row in rows]
    read = [(row["total_us"] - row["first_byte_at_us"]) / 1000 for row in rows]
    return {"total_ms": distribution(totals), "at_least_40ms": sum(x >= 40 for x in totals),
            "connection_wait_ms": distribution(row["conn_at_us"] / 1000 for row in rows),
            "connection_to_first_byte_ms": distribution((row["first_byte_at_us"] - row["conn_at_us"]) / 1000 for row in rows),
            "first_byte_through_decode_ms": distribution(read), "response_phase_at_least_40ms": sum(x >= 40 for x in read)}


def qdrant_service_log(path, start_ns, end_ns):
    prefix = '"POST /collections/local_r3_ab/points/query HTTP/1.1"'
    durations, statuses = [], Counter()
    for line in path.read_text("utf-8").splitlines():
        if prefix not in line:
            continue
        stamp = line.split(" ", 1)[0]
        if not start_ns <= round(datetime.fromisoformat(stamp).timestamp() * 1_000_000_000) <= end_ns:
            continue
        after = line.split(prefix, 1)[1].split()
        statuses[after[0]] += 1
        durations.append(float(after[-1]) * 1000)
    return {"statuses": dict(statuses), "elapsed_ms": distribution(durations)}


def measure_window(directory, reporter, labels, duration, reuse):
    rows, native = reporter.measure_face(directory, labels, None, duration)
    before_path, after_path = (directory / name for name in ("cache-before.json", "cache-after.json"))
    before, after = (json.loads(path.read_bytes())["semantic_l3"] for path in (before_path, after_path))
    old, new = (stats["qdrant_query_transport"] for stats in (before, after))
    prior, complete = old["samples"] or [], new["samples"]
    if new["dropped_samples"] or complete[:len(prior)] != prior:
        raise ValueError(f"Incomplete Qdrant probes at {directory}")
    queries = complete[len(prior):]
    success = [row for row in queries if not row.get("error_stage")]
    errors = [row for row in queries if row.get("error_stage")]
    counts = Counter((row["error_stage"], row["error_kind"], row.get("errno", 0)) for row in errors)
    delta = {name: new[name] - old[name] for name in ("dial_starts", "dial_errors", "fresh_assignments", "reused_assignments")}
    timing_path = directory / "qdrant-timing-window.json"
    log_path = directory / "qdrant.log"
    if timing_path.is_file():
        timing = json.loads(timing_path.read_bytes())
        if timing["socket_sampler_enabled"] is not False:
            raise ValueError(f"Sampler unexpectedly enabled at {directory}")
        window_path = timing_path
        stamps = [timing["begin_ns"], timing["finish_ns"]]
        sockets, pressure = [], {name: timing[name] for name in ("socket_before", "socket_after")}
    else:
        window_path = directory / "qdrant-tcp4.jsonl"
        sockets = list(reporter.json_rows(window_path))
        stamps = [row["start_unix_ns"] for row in sockets]
        if len(stamps) < duration // 2 or stamps != sorted(stamps):
            raise ValueError(f"Incomplete ordered socket samples at {directory}")
        pressure = {field: {"initial": sockets[0][field], "peak": max(row[field] for row in sockets), "final": sockets[-1][field]}
                    for field in ("dynamic_local_ports", "qdrant_peer_dynamic_ports")}
        for side in ("client", "server"):
            pressure[f"peak_qdrant_{side}_time_wait"] = max(row[f"qdrant_{side}_states"].get("TIME_WAIT", 0) for row in sockets)
        pressure["sampling_cost_ms"] = distribution(row["sample_us"] / 1000 for row in sockets)
        pressure["sampled_span_s"] = (stamps[-1] - stamps[0]) / 1e9
    coverage = Counter("inside" if stamps[0] <= row["start_unix_ns"] <= stamps[-1] else "outside" for row in queries)
    socket_errors = []
    for error in sorted(errors, key=lambda row: row["start_unix_ns"]):
        if error.get("errno") != 10048:
            continue
        idx = bisect_left(stamps, error["start_unix_ns"])
        socket_errors.append({"query": error, "adjacent_samples": sockets[max(0, idx - 1):idx + 1]})
    result = {"reuse": reuse, "native": native, "requests": reporter.summarize(list(rows.values())),
              "errors": [{"stage": stage, "kind": kind, "errno": errno, "n": n}
                         for (stage, kind, errno), n in counts.most_common()],
              "transport": delta | {"queries": len(queries), "success": len(success), "time_coverage": coverage,
                                    "fresh": phases([row for row in success if not row["reused"]]),
                                    "reused": phases([row for row in success if row["reused"]]), "all": phases(success)},
              "in_window_socket_sampling": not timing_path.is_file(),
              "socket_pressure": pressure, "winsock_10048": socket_errors,
              "qdrant_service": qdrant_service_log(log_path, stamps[0], stamps[-1]),
              "sha256": {path.name: sha256(path) for path in (before_path, after_path, log_path, window_path,
                                                             directory / "gateway.log", directory / "gateway.yaml")}}
    return result, rows


def paired(close, reuse, reporter):
    ids = sorted(close.keys() & reuse.keys())
    if not ids or any(close[k]["request"]["payload_sha256"] != reuse[k]["request"]["payload_sha256"] for k in ids):
        raise ValueError("Paired windows disagree on request identity")
    origins = [k for k in ids if close[k]["mock"] and reuse[k]["mock"]]
    same_node = [k for k in origins if close[k]["mock"]["event"]["mock_node"] == reuse[k]["mock"]["event"]["mock_node"]]
    scopes = {"all": ids, "both_origin": origins, "same_node_both_origin": same_node,
              "both_l3": [k for k in ids if all(rows[k]["request"]["cache_layer"] == "L3" for rows in (close, reuse))],
              "neither_point_read_hit": [k for k in ids if all(rows[k]["gateway"]["semantic_reason"] != "verified_planning"
                                                              for rows in (close, reuse))]}
    return {scope: {"close": reporter.summarize([close[k] for k in keys]),
                    "reuse": reporter.summarize([reuse[k] for k in keys]),
                    "ttft_delta_ms": distribution(reuse[k]["request"]["ttft_ms"] - close[k]["request"]["ttft_ms"] for k in keys)}
            for scope, keys in scopes.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--compare-archived-direct", action="store_true")
    args = parser.parse_args()
    root = args.root.resolve()
    protocol = json.loads((root / "plan.json").read_bytes())
    for name, expected in protocol["hashes"].items():
        if sha256(Path(name)) != expected:
            raise ValueError(f"Experiment input changed: {name}")
    load("run", HARNESS / "run.py")
    reporter = load("query_transport_reporter", HARNESS / "report.py")
    labels = list(reporter.json_rows(root / "labels.jsonl"))
    windows, requests, conf = {}, {}, set()
    for name, reuse in protocol["qdrant_query_reuse"].items():
        arm = root / name / "gateway"
        windows[name], requests[name] = measure_window(arm, reporter, labels, protocol["seconds"], reuse)
        conf.add(re.sub(r"127\.0\.0\.1:\d+", "127.0.0.1:PORT", (arm / "gateway.yaml").read_text("utf-8")))
    if len(conf) != 1:
        raise ValueError("Named transport arms differ in gateway configuration")
    driver = root / "timing-run.json"
    if driver.is_file():
        expected = json.loads(driver.read_bytes())["driver_sha256"]
        if sha256(Path(__file__).with_name("mock_qdrant_transport_timing.py")) != expected:
            raise ValueError("Timing-only driver changed after the benchmark")
        if any(window["in_window_socket_sampling"] for window in windows.values()):
            raise ValueError("Timing-only and sampled arms mixed")
    pairs = {str(i): paired(requests[f"steady-on-close-{i}"], requests[f"steady-on-reuse-{i}"], reporter) for i in (1, 2)}
    result = {"windows": windows, "paired": pairs, "plan_sha256": sha256(root / "plan.json")}
    if args.compare_archived_direct:
        direct_root = root.parent / "mock-routing"
        for file in ("inputs.jsonl", "labels.jsonl"):
            if sha256(direct_root / file) != sha256(root / file):
                raise ValueError(f"Archived direct input mismatch: {file}")
        direct, _ = reporter.measure_face(direct_root / "direct" / "baseline", labels, None, protocol["seconds"])
        result["matched_archived_direct"] = {name: compare_direct(direct, arm, reporter) for name, arm in requests.items()}
    out = args.out or root / "transport-audit.json"
    with out.open("x", encoding="utf-8") as dest:
        json.dump(result, dest, indent=2, allow_nan=False)
        dest.write("\n")
    print(out)


if __name__ == "__main__":
    main()
