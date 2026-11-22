"""Check mixed-batch comparison coverage in the sealed C64 safe archive."""

import argparse
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
import gzip
import hashlib
import json
import math
from pathlib import Path
from statistics import correlation, mean, quantiles


NAMES = ("enqueue", "core_first", "last_core_output", "engine_terminal")
WINDOW = 250_000_000
TPOT = "client_origin_delivery_tpot_ms"
HANDOFF = "http_engine_handoff_to_Q_ms"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def tpot(values):
    return dict(n=len(values), mean=mean(values) if values else None,
                p99=quantiles(values, n=100, method="inclusive")[-1] if len(values) > 1 else next(iter(values), None))


def active(intervals):
    changes = Counter()
    for start, end in intervals:
        if start < end:
            changes[start] += 1
            changes[end] -= 1
    times, counts = [-1], [0]
    for stamp, delta in sorted(changes.items()):
        if delta:
            times.append(stamp)
            counts.append(counts[-1] + delta)

    def bounds(start, end):
        selected = counts[bisect_right(times, start) - 1:bisect_left(times, end)]
        return min(selected), max(selected)

    return bounds


def common(steady, drain):
    matches = steady.keys() & drain.keys()
    return dict(steady_samples=sum(steady.values()), drain_samples=sum(drain.values()),
                common_pairs_upper_bound=sum(min(steady[key], drain[key]) for key in matches),
                common_strata=[dict(key=key, steady=steady[key], drain=drain[key]) for key in sorted(matches)])


def coverage(windows, cutoff, steady_after):
    if cutoff is None:
        return None
    by_port = defaultdict(Counter)
    primary, joint = (defaultdict(Counter) for _ in range(2))
    for port, start, own, waiting, peer, peer_waiting in windows:
        if start >= cutoff:
            by_port[port]["after_cutoff"] += 1
            if waiting[1] != 0:
                continue
            label = "drain"
            by_port[port]["after_cutoff_no_pending"] += 1
        elif start >= steady_after and start + WINDOW <= cutoff and waiting[0] > 0:
            label = "steady"
            by_port[port]["steady_pending_entire_window"] += 1
        else:
            continue
        by_port[port][f"{label}_sibling_pending_overlap"] += peer_waiting[1] > 0
        by_port[port][f"{label}_sibling_decode_overlap"] += peer[1] > 0
        if own[0] == own[1]:
            primary[label][port, own[0]] += 1
            if peer[0] == peer[1] and peer_waiting[0] == peer_waiting[1]:
                joint[label][port, own[0], peer[0], peer_waiting[0]] += 1
    return dict(after_cutoff=sum(row["after_cutoff"] for row in by_port.values()),
                after_cutoff_no_pending=sum(row["after_cutoff_no_pending"] for row in by_port.values()),
                by_port=by_port, primary_exact_constant_proxy=common(primary["steady"], primary["drain"]),
                with_sibling_exact_constant_proxy=common(joint["steady"], joint["drain"]))


def arm(path, peers, clock_verified):
    rows = defaultdict(list)
    lifecycle, statuses = Counter(), Counter()
    metrics, sessions = {}, set()
    issues, origin_issues = [], []
    origins = truncated = 0
    with gzip.open(path, "rt", encoding="utf-8") as archive:
        for line in archive:
            row = json.loads(line)
            require(row["role"] == path.name[0], "Request role differs from the archive arm")
            session = row["session_number"]
            issue = row["monotonic_ns"].get("issue")
            require(type(session) is int and session >= 0 and session not in sessions, "Ambiguous paired session")
            sessions.add(session)
            if type(issue) is int:
                issues.append(issue)
            if row["group"] != "origin":
                continue
            origins += 1
            if type(issue) is int:
                origin_issues.append(issue)
            statuses[row["coverage"]["engine_status"]] += 1
            quality, stages = row["quality"], row["stages_ms"]
            truncated += quality["truncated"] is True
            eligible = quality["ok"] is True and quality["done"] is True and quality["truncated"] is False
            if quality["ok"] is True and finite(stages.get(TPOT)) and stages[TPOT] >= 0:
                metrics[session] = stages[TPOT], stages.get(HANDOFF), eligible
            raw = row.get("engine", {}).get("monotonic_ns", {})
            for name in NAMES:
                lifecycle[name] += type(raw.get(name)) is int and raw[name] > 0
            times = tuple(raw.get(name) for name in NAMES)
            port = row.get("engine_port")
            if port in peers and all(type(time) is int and time > 0 for time in times) and tuple(sorted(times)) == times:
                rows[port].append((*times, eligible))
    require(sessions == set(range(len(sessions))), "Missing session in sealed first-pass or wrap data")
    points = [row for values in rows.values() for row in values]
    latest_terminal = max(row[3] for row in points) if points else None
    latest_enqueue = max(row[0] for row in points) if points else None
    complete = len(points) == origins and bool(points)
    issue_cutoff = max(issues) if len(issues) == len(sessions) and clock_verified else None
    origin_issue_cutoff = max(origin_issues) if len(origin_issues) == origins and clock_verified else None
    windows = []
    if complete:
        decoding = {port: active((row[1], row[2]) for row in rows[port]) for port in peers}
        pending = {port: active((row[0], row[1]) for row in rows[port]) for port in peers}
        for port, values in rows.items():
            peer = peers[port]
            for _, first, last, _, eligible in values:
                end = first + WINDOW
                if eligible and end <= last:
                    windows.append((port, first, decoding[port](first, end), pending[port](first, end),
                                    decoding[peer](first, end), pending[peer](first, end)))
    steady_after = min((row[0] for row in points), default=0) + 1_000_000_000
    return dict(requests=len(sessions), origin_requests=origins, truncated_origins=truncated,
                lifecycle_count=dict(lifecycle), lifecycle_ordered_complete=len(points), clock_status=dict(statuses),
                client_engine_clock_corroborated=clock_verified, lifecycle_windows=len(windows),
                last_origin_terminal_minus_last_client_issue_ms=(latest_terminal - issue_cutoff) / 1e6
                if complete and issue_cutoff is not None else None,
                actual_stop_issue=coverage(windows, issue_cutoff if complete else None, steady_after),
                last_true_origin_issue=coverage(windows, origin_issue_cutoff if complete else None, steady_after),
                last_observed_engine_enqueue=coverage(windows, latest_enqueue if complete else None, steady_after),
                full_origin_delivery_tpot_ms=tpot([row[0] for row in metrics.values()]),
                complete_untruncated_origin_delivery_tpot_ms=tpot([row[0] for row in metrics.values() if row[2]])), metrics


def report(archive):
    digests = dict((name, digest) for digest, name in (line.split(maxsplit=1) for line in
                   (archive / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines()))
    names = ("resident-services.safe.json", "summary.json", *(f"{role}-{name}" for role in "DG" for name in
             ("native-command.safe.json", "requests.safe.jsonl.gz")))
    for name in names:
        with (archive / name).open("rb") as stream:
            require(hashlib.file_digest(stream, "sha256").hexdigest() == digests[name], f"Sealed digest differs for {name}")
    read = lambda name: json.loads((archive / name).read_bytes())
    receipt, summary = read("resident-services.safe.json"), read("summary.json")
    require(receipt["retained_runtime_digest_verified"] is True and receipt["gpu_resident_models"] == 6,
            "Resident replica placement is unavailable")
    gpus = {row["port"]: row["gpu_index"] for name, row in receipt["services"].items() if name.startswith("vllm-")}
    require(set(gpus) == {19011, 19012, 19013, 19014} and Counter(gpus.values()) == {0: 2, 1: 2}, "Replica pairing differs")
    peers = {port: next(p for p in gpus if p != port and gpus[p] == gpu) for port, gpu in gpus.items()}
    commands = [read(f"{role}-native-command.safe.json") for role in "DG"]
    require(commands[0]["input_sha256"] == commands[1]["input_sha256"] and all(
        row["resolved"]["concurrency"] == 64 and row["resolved"]["sampling"] == "sequential" for row in commands),
        "Cannot align common input sessions")
    arms, metrics = {}, {}
    for role in "DG":
        clock = summary["arms"][role]["clock"]["corroborated"] is True
        arms[role], metrics[role] = arm(archive / f"{role}-requests.safe.jsonl.gz", peers, clock)
    keys = metrics["D"].keys() & metrics["G"].keys()
    d, g = metrics["D"], metrics["G"]
    pairs = [(g[k][1] - d[k][1], g[k][0] - d[k][0]) for k in keys if finite(g[k][1]) and finite(d[k][1])]
    complete_keys = {key for key in keys if d[key][2] and g[key][2]}
    return dict(schema="routecache.c64.mixed-batch-safe-archive.v1", source_sha256={name: digests[name] for name in names},
                fixed_window_ns=WINDOW, sibling_port=peers, arms=arms,
                common_origin_delivery_tpot_ms={role: tpot([metrics[role][key][0] for key in keys]) for role in "DG"},
                common_complete_untruncated_origin_delivery_tpot_ms={
                    role: tpot([metrics[role][key][0] for key in complete_keys]) for role in "DG"},
                common_origin_delta_handoff_to_enqueue_tpot_pearson=dict(n=len(pairs), r=correlation(*zip(*pairs)) if len(pairs) > 1 else None),
                proxy_scope="Half-open enqueue→first and first→last-core intervals from archived lifecycles. One fixed window per complete, untruncated origin. Steady windows start at least one second after the arm's first enqueue and end before the cutoff. Same-replica and sibling keys count constant proxy occupancy in the entire window. Overlapping windows share one drain episode.",
                tpot_scope="Audited client visible output span per output-token interval, including transport-successful truncations as in the archived all-origin and shared-origin tables.",
                native_250ms_identifiable=False, missing_native_evidence=["continuous_active_decode", "generation_token_increments",
                    "mtp_accepted_increments", "per_boundary_counter_refresh"], formal_acceptance=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = report(args.archive)
    with args.output.open("x", encoding="utf-8") as output:
        json.dump(result, output, ensure_ascii=False, indent=2, allow_nan=False)
        output.write("\n")
