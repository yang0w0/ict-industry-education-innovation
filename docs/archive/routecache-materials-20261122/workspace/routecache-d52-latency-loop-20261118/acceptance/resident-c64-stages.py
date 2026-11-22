"""Export and audit safe stage censuses for the original resident C64 windows."""

import argparse
from collections import Counter
from hashlib import file_digest, sha256
import json
import math
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit


STAGES_FILE = "resident-c64-stages.safe.json"
FIRST_PASS_FILE = "resident-c64-first-pass.safe.json"
COMMON_SOURCES = ("manifest.json", "analysis.json", "native/command.json", "native-result.json",
                  "requests-audited.jsonl")
FIRST_PASS_SOURCES = (*COMMON_SOURCES, "cache-seeds.json", "planning-residents.json", "gateway.log", "gateway.yaml")
FIRST_PASS_CHECKS = ("count_limited_c64", "same_first_traversal", "complete_native", "drained_and_residents_retained",
                     "quality", "metering_and_timing", "gateway_access_complete", "policy_path")
LANES = ("lookup", "background")
TERMINAL = {"completed", "deadline", "canceled", "failed"}
LIMIT_NS = 50_000_000
RERANK_ENDPOINT = "127.0.0.1:18192"
CUT_FILES = {f"{cut}-{name}" for cut in ("before", "after")
             for name in ("cache.json", "gateway.prom", "collection-status.json")}


def _hash(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def _digest(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def _integer(value, minimum=0):
    return type(value) is int and minimum <= value < 2**63


def _p99_scaled(values):
    if not values:
        return None
    values = sorted(values)
    index, remainder = divmod(99 * (len(values) - 1), 100)
    return (100 - remainder) * values[index] + remainder * values[min(index + 1, len(values) - 1)]


def _metric(values, expected, eligible, *, inclusive):
    p99 = _p99_scaled(values)
    return dict(n=len(values), expected=expected, missing=None if expected is None else expected - len(values),
                mean_ms=sum(values) / (len(values) * 1e6) if values else None,
                p99_ms=None if p99 is None else p99 / 100_000_000, complete=eligible,
                over_threshold=sum(value > LIMIT_NS if inclusive else value >= LIMIT_NS for value in values),
                passed=(p99 <= LIMIT_NS * 100 if inclusive else p99 < LIMIT_NS * 100) if eligible else None)


def _case_source_hashes(case):
    return {name: _hash(case / name) for name in COMMON_SOURCES}


def _export_handoff(case, capture):
    from planning_policy_trial import LABELS
    from primary_veto_report import handoff_window
    from resident_primary_veto_trial import archived_events

    if not capture:
        return {"status": "unavailable"}
    labels = case.parent / "inputs/main.labels.jsonl"
    path = case / "planning-handoff.safe.jsonl.gz"
    receipt_path = case / "planning-handoff-capture.safe.json"
    receipt = capture["receipt"]
    if (capture["path"] != path or _hash(labels) != LABELS or json.loads(receipt_path.read_bytes()) != receipt
            or receipt["status"] != "captured" or receipt.get("lease_released") is not True
            or _hash(path) != receipt["archive_sha256"] or capture["expected_clock"] != receipt["expected_clock"]):
        return {"status": "unbound_capture"}
    summary, times, origins = handoff_window(
        case, labels, archived_events(path), secret=capture["secret"],
        expected_clock=capture["expected_clock"], count=20000, seconds=60, count_limited=False)
    metric = "handoff_to_enqueue_ms"
    witnesses = [[key, round(metrics[metric] * 1e6)] for key, metrics in sorted(times.items()) if metric in metrics]
    completeness = {
        "native_scope": all(summary["evidence"]["checks"].values()),
        "clock": summary["evidence"]["client_monotonic_corroborated"] is True,
        "issue_path": summary["issue_path_complete"] is True,
        "origin_census": ({key for key, _ in witnesses} == origins and len(origins) == summary["audited_true_origins"]
                          == summary["successful_true_origins"] and summary["non_reused_without_backend"] == 0),
    }
    return dict(status="observed", coverage=completeness, samples=witnesses, expected=len(origins),
                capture_sha256=_hash(receipt_path), archive_sha256=receipt["archive_sha256"],
                first_mono_ns=receipt["first_monotonic_ns"], last_mono_ns=receipt["last_monotonic_ns"])


def _export_http(case, gateway_sha, witness):
    import yaml

    from rerank_http_timing_report import _cut_window, _timing_rows, summarize

    if not witness:
        return {"status": "unavailable"}
    config = (case / "gateway.yaml").read_bytes()
    config_sha = sha256(config).hexdigest()
    endpoint = urlsplit(yaml.safe_load(config)["cache"]["l3"]["reranker"]["endpoint"])
    observed = summarize(case, gateway_sha)
    before, after, cuts = _cut_window(case)
    starts, rows, _, log_sha = _timing_rows(case / "gateway.log")
    if (before is None or after is None or len(starts) != 1 or log_sha != observed["gateway_log_sha256"]
            or cuts["files_sha256"] != observed["counter_cuts"]["files_sha256"]):
        return {"status": "unbound_ledger"}
    pid, process_start = starts[0]
    bound = (witness.get("timing_env_enabled") is True and witness.get("pid") == pid
             and witness.get("process_start_time_seconds") == str(process_start)
             and witness.get("gateway_config_sha256") == config_sha
             and endpoint.scheme == "http" and endpoint.netloc == RERANK_ENDPOINT
             and before[0] == after[0] == process_start)
    samples = {lane: [[row["ordinal"], row["elapsed_ns"], row["status"], row["queue_to_submit_ns"]] for row in rows
                      if row["lane"] == lane and row["pid"] == pid and before[1][lane] < row["ordinal"] <= after[1][lane]]
               for lane in LANES}
    return dict(status="observed", coverage={"ledger": observed["full_attempt_coverage"] is True,
                                             "process": bound},
                samples=samples, before=before[1], after=after[1], expected=observed["expected_actual_attempts"],
                gateway_pid=pid, process_start_time_seconds=str(process_start), gateway_log_sha256=log_sha,
                gateway_config_sha256=config_sha, reranker_authority=endpoint.netloc,
                cut_files_sha256=cuts["files_sha256"],
                native_bindings=observed["arm"]["files_sha256"])


def export_stages(case, gateway_sha, handoff_capture, *, http_witness):
    """Run on the source host after the original after-cut and native archive are finalized."""
    sources = _case_source_hashes(case)
    manifest = json.loads((case / "manifest.json").read_bytes())
    if (manifest.get("gateway_sha256") != gateway_sha or manifest.get("role") != "G"
            or manifest.get("concurrency") != 64 or manifest.get("issue_seconds") != 60):
        raise ValueError("Wrong gateway stage source arm")
    handoff = _export_handoff(case, handoff_capture)
    http = _export_http(case, gateway_sha, http_witness)
    if _case_source_hashes(case) != sources:
        raise ValueError("Gateway arm changed during stage export")
    return dict(schema="routecache.resident-c64.stages.v1", arm=case.name, gateway_sha256=gateway_sha,
                input_sha256=manifest["input_sha256"], sources=sources, exporter_sha256=_hash(Path(__file__)),
                handoff=handoff, http=http)


def _audit_handoff(data, origins, bound):
    rows = data.get("samples")
    rows_valid = isinstance(rows, list) and all(isinstance(row, list) and len(row) == 2
                                               and _integer(row[0]) and _integer(row[1]) for row in rows)
    ids = [row[0] for row in rows] if rows_valid else []
    counts_by_id, expected_ids = Counter(ids), set(origins) if isinstance(origins, list) else set()
    values = [duration for session, duration in rows if session in expected_ids and counts_by_id[session] == 1] if rows_valid else []
    counts = isinstance(origins, list) and bool(origins) and len(ids) == len(origins) == data.get("expected")
    coverage = data.get("coverage", {})
    complete = (bound and data.get("status") == "observed" and counts and sorted(ids) == origins
                and isinstance(coverage, dict) and all(coverage.get(k) is True for k in
                                                       ("native_scope", "clock", "issue_path", "origin_census"))
                and all(_digest(data.get(k)) for k in ("capture_sha256", "archive_sha256"))
                and _integer(data.get("first_mono_ns"), 1) and _integer(data.get("last_mono_ns"), 1)
                and data["first_mono_ns"] < data["last_mono_ns"])
    return _metric(values, len(origins) if isinstance(origins, list) else None, complete, inclusive=True)


def _http_samples(data):
    values, queue, terminal = [], [], Counter()
    blocks = [data.get(key) for key in ("samples", "before", "after")]
    if any(not isinstance(block, dict) or set(block) != set(LANES) for block in blocks):
        return [], [], None, terminal, False
    samples, before, after = blocks
    if any(not _integer(before[lane]) or not _integer(after[lane]) or before[lane] > after[lane] for lane in LANES):
        return [], [], None, terminal, False
    expected = sum(after[lane] - before[lane] for lane in LANES)
    exact = True
    for lane, rows in samples.items():
        if not isinstance(rows, list) or any(not isinstance(row, list) or len(row) != 4 or not _integer(row[0], 1)
                                            or not _integer(row[1]) or not isinstance(row[2], str)
                                            or row[2] not in TERMINAL or
                                            (row[3] is not None and not _integer(row[3])) for row in rows):
            return [], [], expected, Counter(), False
        ordered = sorted(rows, key=lambda row: row[0])
        exact &= len(rows) == after[lane] - before[lane] and all(
            row[0] == before[lane] + i for i, row in enumerate(ordered, 1))
        occurrences = Counter(row[0] for row in ordered)
        measured = [row for row in ordered if before[lane] < row[0] <= after[lane] and occurrences[row[0]] == 1]
        values.extend(row[1] for row in measured)
        queue.extend(row[3] for row in measured if row[3] is not None)
        terminal.update(row[2] for row in measured)
    return values, queue, expected, terminal, exact


def _audit_http(data, sources, bound):
    values, queue, expected, terminal, exact = _http_samples(data)
    coverage = data.get("coverage", {})
    cuts = data.get("cut_files_sha256", {})
    bindings = data.get("native_bindings", {})
    start = data.get("process_start_time_seconds")
    complete = (bound and data.get("status") == "observed" and exact and expected == data.get("expected")
                and bool(values) and isinstance(coverage, dict) and coverage.get("ledger") is True
                and coverage.get("process") is True and _integer(data.get("gateway_pid"), 1)
                and isinstance(start, str) and bool(re.fullmatch(r"\d+(?:\.\d+)?(?:[Ee][+-]?\d+)?", start))
                and data.get("reranker_authority") == RERANK_ENDPOINT
                and _digest(data.get("gateway_config_sha256")) and _digest(data.get("gateway_log_sha256"))
                and isinstance(cuts, dict) and set(cuts) == CUT_FILES and all(_digest(digest) for digest in cuts.values())
                and isinstance(bindings, dict) and all(bindings.get(key) == sources.get(key) for key in
                                                       ("manifest.json", "analysis.json", "native-result.json")))
    queue_p99 = _p99_scaled(queue)
    return dict(_metric(values, expected, complete, inclusive=False), terminal_status=dict(terminal),
                queue_to_submit_ms=dict(n=len(queue), expected=expected,
                                        missing=None if expected is None else expected - len(queue),
                                        mean_ms=sum(queue) / (len(queue) * 1e6) if queue else None,
                                        p99_ms=None if queue_p99 is None else queue_p99 / 100_000_000))


def audit_stages(store, base, gateway_sha, gateway_arm):
    """Recalculate both gates over the exact transferred G populations."""
    arm = f"{base}-G"
    path = f"{arm}/{STAGES_FILE}"
    start_m, start_i = len(store.missing), len(store.invalid)
    raw = store.read(path, dict)
    receipt = raw or {}
    manifest = store.read(f"{arm}/manifest.json", dict) if raw is not None else None
    source = {name: store.read_hashes.get(f"{arm}/{name}") for name in COMMON_SOURCES}
    source["requests-audited.jsonl"] = gateway_arm.get("audited_source_sha256")
    bound = (len(store.missing) == start_m and len(store.invalid) == start_i and manifest is not None
             and receipt.get("schema") == "routecache.resident-c64.stages.v1" and receipt.get("arm") == arm
             and receipt.get("gateway_sha256") == manifest.get("gateway_sha256") == gateway_sha
             and receipt.get("input_sha256") == manifest.get("input_sha256")
             and manifest.get("role") == "G" and manifest.get("concurrency") == 64 and manifest.get("issue_seconds") == 60
             and receipt.get("exporter_sha256") == _hash(Path(__file__))
             and all(_digest(value) for value in source.values()) and receipt.get("sources") == source)
    hq, http = (receipt.get(key) for key in ("handoff", "http"))
    hq = _audit_handoff(hq if isinstance(hq, dict) else {}, gateway_arm.get("origin_session_ids"), bound)
    http = _audit_http(http if isinstance(http, dict) else {}, source, bound)
    checks = dict(handoff_to_enqueue_p99_le_50ms=hq["passed"] is True,
                  full_rerank_http_p99_lt_50ms=http["passed"] is True)
    if raw is not None and not bound and len(store.missing) == start_m and len(store.invalid) == start_i:
        store.invalid.append(f"{path}: evidence does not bind the exact gateway arm")
    elif bound:
        if not hq["complete"]:
            store.missing.append(f"{path}: complete true-origin H/Q coverage")
        if not http["complete"]:
            store.missing.append(f"{path}: complete reranker HTTP attempt coverage")
    return checks, dict(evidence=path, evidence_sha256=store.read_hashes.get(path), bound=bound,
                        handoff_to_enqueue_ms=hq, rerank_http_ms=http)


def _first_pass_window(case, gateway_sha):
    from long_window_summary import jsonlines
    from planning_policy_trial import INPUT, LABELS, arm_report

    labels = case.parent / "inputs/main.labels.jsonl"
    workload = {name: _hash(labels.parent / name) for name in
                ("main.jsonl", "main.labels.jsonl", "seed.jsonl", "seed.labels.jsonl")}
    sources = {name: _hash(case / name) for name in FIRST_PASS_SOURCES}
    manifest = json.loads((case / "manifest.json").read_bytes())
    resident = json.loads((case / "planning-residents.json").read_bytes())
    if (workload[labels.name] != LABELS or workload["main.jsonl"] != INPUT
            or manifest.get("gateway_sha256") != gateway_sha or manifest.get("input_sha256") != INPUT
            or manifest.get("role") != "G" or manifest.get("concurrency") != 64
            or not _integer(manifest.get("issue_seconds"), 1)):
        raise ValueError("First-traversal candidate, input, labels or manifest differs")
    report, _, _, _ = arm_report(case, list(jsonlines(labels)), 20000, manifest["issue_seconds"], resident["policy_sha256"])
    rows = list(jsonlines(case / "requests-audited.jsonl"))
    timestamps_known = all(_integer(row.get("start_ns"), 1) and _integer(row.get("end_ns"), 1) for row in rows)
    first = min((row["start_ns"] for row in rows), default=None) if timestamps_known else None
    last = max((row["end_ns"] for row in rows), default=None) if timestamps_known else None
    if sources != {name: _hash(case / name) for name in FIRST_PASS_SOURCES}:
        raise ValueError("First-traversal source changed during export")
    return {key: report[key] for key in ("checks", "requests", "semantic_requests", "correct_l3", "seed_correct",
                                        "new_reused", "failed", "truncated", "metering_errors", "l3_hit_ms",
                                        "l3_nonhit_ms", "l3_lookup_missing", "seed_protocol", "points_after_prime",
                                        "residents_sha256", "normalized_config_sha256")} | dict(
        arm=case.name, sources=sources, policy_sha256=resident["policy_sha256"], namespace=resident["namespace"],
        start_ns=first, end_ns=last, candidate_sha256=gateway_sha, workload_sha256=workload)


def export_first_pass(gateway_sha, cases):
    """Derive an independent safe receipt from finished, count-limited C64 G windows."""
    return dict(schema="routecache.resident-c64.first-pass.v1", gateway_sha256=gateway_sha,
                exporter_sha256=_hash(Path(__file__)), windows=[_first_pass_window(case, gateway_sha) for case in cases])


def _timing_complete(row):
    hit, other, missing = (row.get(key) for key in ("l3_hit_ms", "l3_nonhit_ms", "l3_lookup_missing"))
    def valid(value):
        return type(value) in (int, float) and 0 <= value < 2**63 and math.isfinite(value)

    return (type(missing) is int and missing == 0 and isinstance(hit, dict) and isinstance(other, dict)
            and _integer(hit.get("n")) and _integer(other.get("n")) and hit["n"] + other["n"] == 10000
            and row["correct_l3"] <= hit["n"]
            and all(not dist["n"] or all(valid(dist.get(metric)) for metric in ("p50", "p99"))
                    for dist in (hit, other)))


def _first_pass_evidence(store, row, gateway_sha):
    from accept import INPUT_HASHES, PROTOCOLS

    if not isinstance(row, dict):
        return False
    arm, namespace = row.get("arm"), row.get("namespace")
    sources, checks = row.get("sources"), row.get("checks")
    start, end = row.get("start_ns"), row.get("end_ns")
    return (isinstance(arm, str) and bool(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,100}", arm))
            and isinstance(namespace, str) and bool(namespace)
            and isinstance(sources, dict) and set(sources) == set(FIRST_PASS_SOURCES)
            and all(_digest(digest) and store.hashes.get(f"{arm}/{name}", digest) == digest
                    for name, digest in sources.items())
            and row.get("candidate_sha256") == gateway_sha and row.get("workload_sha256") == INPUT_HASHES
            and row.get("seed_protocol") in tuple(PROTOCOLS.values())
            and all(_digest(row.get(field)) for field in ("residents_sha256", "normalized_config_sha256"))
            and (row.get("policy_sha256") is None or _digest(row.get("policy_sha256")))
            and all(_integer(row.get(field)) for field in ("requests", "semantic_requests", "correct_l3", "seed_correct",
                                                           "points_after_prime", "new_reused", "failed", "truncated",
                                                           "metering_errors"))
            and row["requests"] == 20000 and row["semantic_requests"] == 10000 and row["correct_l3"] <= 10000
            and row["seed_correct"] == row["points_after_prime"] == 64
            and row["new_reused"] == row["failed"] == row["truncated"] == row["metering_errors"] == 0
            and isinstance(checks, dict) and all(checks.get(key) is True for key in FIRST_PASS_CHECKS)
            and _integer(start, 1) and _integer(end, 1) and start < end and _timing_complete(row))


def audit_first_pass(store, gateway_sha):
    """Report 10k semantic first-traversal observations separately from formal pairs."""
    start_m, start_i = len(store.missing), len(store.invalid)
    receipt = store.read(FIRST_PASS_FILE, dict) or {}
    missing, invalid = store.missing[start_m:], store.invalid[start_i:]
    del store.missing[start_m:]
    del store.invalid[start_i:]
    rows = receipt.get("windows")
    bound = (not missing and not invalid and receipt.get("schema") == "routecache.resident-c64.first-pass.v1"
             and _digest(gateway_sha) and receipt.get("gateway_sha256") == gateway_sha
             and receipt.get("exporter_sha256") == _hash(Path(__file__)) and isinstance(rows, list) and bool(rows))
    windows, verified = [], []
    for row in rows if bound else []:
        eligible = _first_pass_evidence(store, row, gateway_sha)
        if eligible:
            verified.append(row)
        if isinstance(row, dict):
            count = row.get("correct_l3")
            windows.append(dict(arm=row.get("arm"), eligible=eligible, semantic_requests=row.get("semantic_requests"),
                                correct_l3=count, correct_l3_fraction=count / 10000 if _integer(count) else None,
                                observed_existing_4000_target=count >= 4000 if eligible else None,
                                l3_hit_ms=row.get("l3_hit_ms"), l3_nonhit_ms=row.get("l3_nonhit_ms"),
                                l3_lookup_missing=row.get("l3_lookup_missing")))
    ordered = sorted(verified, key=lambda row: row["start_ns"])
    profile = ("residents_sha256", "normalized_config_sha256", "policy_sha256", "seed_protocol")
    comparable = (bound and len(ordered) >= 2 and len(ordered) == len(rows)
                  and all(len({row[key] for row in ordered}) == len(ordered) for key in ("arm", "namespace"))
                  and len({row["sources"]["requests-audited.jsonl"] for row in ordered}) == len(ordered)
                  and all(left["end_ns"] < right["start_ns"] for left, right in zip(ordered, ordered[1:]))
                  and all(len({row.get(key) for row in ordered}) == 1 for key in profile))
    counts = [row["correct_l3"] for row in ordered]
    return dict(evidence=FIRST_PASS_FILE, status="observed" if bound else "missing_or_unbound",
                evidence_sha256=store.read_hashes.get(FIRST_PASS_FILE), missing=missing, invalid=invalid,
                windows=windows, verified_windows=len(ordered), comparable_repeated_windows=comparable,
                correct_l3_range=[min(counts), max(counts)] if comparable else None)


def main():
    parser = argparse.ArgumentParser(description="Export a safe receipt from completed first-traversal windows")
    parser.add_argument("gateway_sha", type=str)
    parser.add_argument("cases", type=Path, nargs="+")
    args = parser.parse_args()
    runner = Path(__file__).resolve().parents[1] / "runner"
    if runner.is_dir():
        sys.path.insert(0, str(runner))
    print(json.dumps(export_first_pass(args.gateway_sha, args.cases), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
