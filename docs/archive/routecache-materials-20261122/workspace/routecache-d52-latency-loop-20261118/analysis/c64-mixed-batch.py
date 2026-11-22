"""Compare sealed 250 ms C64 steady and natural-drain slices on the same replica."""

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path


SCHEMA = "routecache.c64.mixed-batch.v1"
SLICE_NS = 250_000_000
PORTS = {19011, 19012, 19013, 19014}
COUNTERS = ("generation_tokens", "first_output_tokens", "mtp_drafts", "mtp_draft_tokens", "mtp_accepted_tokens")
OCCUPANCY = ("active_decode_min", "active_decode_max", "pending_first_min", "pending_first_max")
METER_SOURCES = {"engine_update", "native_counter"}


def unsigned(value):
    return type(value) is int and value >= 0


def require(condition, message):
    if not condition:
        raise ValueError(message)


def load_grid(evidence):
    digest = hashlib.sha256()
    with evidence.open("rb") as stream:
        head = stream.readline()
        digest.update(head)
        manifest = json.loads(head)
        require(isinstance(manifest, dict) and manifest.get("kind") == "manifest"
                and manifest.get("schema") == SCHEMA, "Expected the C64 mixed-batch manifest")
        start, end, issue = (manifest.get(key) for key in ("start_ns", "end_ns", "last_issue_ns"))
        require(all(map(unsigned, (start, end, issue))) and start < issue < end and (end - start) % SLICE_NS == 0,
                "Invalid fixed-grid or issue boundary")
        replicas = manifest.get("replicas")
        require(isinstance(replicas, list) and len(replicas) == 4 and all(
            isinstance(row, dict) and all(unsigned(row.get(key)) for key in ("port", "gpu", "pid", "birth_ns"))
            and row["pid"] > 0 and row["birth_ns"] > 0 for row in replicas), "Invalid replica identities")
        by_port = {row["port"]: row for row in replicas}
        require(by_port.keys() == PORTS and len({row["pid"] for row in replicas}) == 4
                and Counter(row["gpu"] for row in replicas) == {0: 2, 1: 2}, "Expected four distinct replicas on two GPUs")
        sibling = {port: next(other for other, row in by_port.items() if other != port and row["gpu"] == own["gpu"])
                   for port, own in by_port.items()}
        cells = {}
        for line in stream:
            digest.update(line)
            row = json.loads(line)
            require(isinstance(row, dict) and row.get("kind") == "slice", "Expected a fixed-grid slice row")
            port, left, right = (row.get(key) for key in ("port", "start_ns", "end_ns"))
            require(all(map(unsigned, (port, left, right))) and port in by_port and start <= left < right <= end
                    and right - left == SLICE_NS and (left - start) % SLICE_NS == 0,
                    "Slice is outside its declared fixed grid")
            require((port, left) not in cells, "Duplicate replica slice")
            cells[port, left] = row
    return manifest, by_port, sibling, cells, digest.hexdigest()


def slice_occupancy(row, replica):
    if row.get("occupancy_verified") is not True or any(
            not unsigned(row.get(key)) or row[key] != replica[key] for key in ("pid", "birth_ns")):
        return None
    values = tuple(row.get(key) for key in OCCUPANCY)
    if not all(map(unsigned, values)):
        return None
    lo, hi, pending_lo, pending_hi = values
    return values if lo <= hi <= 32 and pending_lo <= pending_hi else None


def slice_meter(row):
    meter = row.get("meter")
    if not isinstance(meter, dict) or meter.get("complete") is not True or meter.get("source") not in METER_SOURCES:
        return "meter_unverified", None
    before, after = meter.get("before"), meter.get("after")
    for endpoint, cut in ((before, row["start_ns"]), (after, row["end_ns"])):
        if (not isinstance(endpoint, dict) or not all(unsigned(endpoint.get(key))
                for key in ("cut_ns", "sample_ns", "refresh_seq", *COUNTERS))
                or endpoint["cut_ns"] != cut or endpoint["sample_ns"] < cut):
            return "meter_invalid", None
    counts = {key: after[key] - before[key] for key in COUNTERS}
    if (after["refresh_seq"] <= before["refresh_seq"] or not all(map(unsigned, counts.values()))
            or counts["first_output_tokens"] > counts["generation_tokens"]
            or counts["mtp_accepted_tokens"] > counts["mtp_draft_tokens"]):
        return "meter_invalid", None
    counts["post_first_tokens"] = counts["generation_tokens"] - counts["first_output_tokens"]
    return None, (meter["source"], counts)


def inconsistent_edges(cells, meters):
    per_meter = defaultdict(lambda: defaultdict(list))
    for cell, (_, meter) in meters.items():
        if meter is None:
            continue
        port, _ = cell
        source, _ = meter
        for side in ("before", "after"):
            endpoint = cells[cell]["meter"][side]
            per_meter[port, source][endpoint["cut_ns"]].append((cell, tuple(endpoint[k] for k in COUNTERS)))
    invalid = set()
    for edges in per_meter.values():
        previous = []
        for cut in sorted(edges):
            current = edges[cut]
            values = {counters for _, counters in current}
            if len(values) > 1:
                invalid.update(cell for cell, _ in current)
            if previous and (len(values) != 1 or any(now < then for now, then in zip(current[0][1], previous[0][1]))):
                invalid.update(cell for cell, _ in current + previous)
            previous = current
    return invalid


def matching(groups):
    pairs = 0
    exposure_ms = 0
    fields = (*COUNTERS, "post_first_tokens")
    totals = {phase: Counter(dict.fromkeys(fields, 0)) for phase in ("steady", "drain")}
    strata = []
    for key, phases in sorted(groups.items()):
        port, active, source, *sibling = key
        n = min(len(phases["steady"]), len(phases["drain"]))
        strata.append(dict(port=port, active_decode=active, meter_source=source, sibling_state=sibling or None,
                           steady=len(phases["steady"]), drain=len(phases["drain"]), matched_slices_per_phase=n))
        if n == 0:
            continue
        pairs += n
        exposure_ms += n * active * (SLICE_NS / 1e6)
        for phase, samples in phases.items():
            for field in fields:
                totals[phase][field] += n * sum(sample[field] for sample in samples) / len(samples)
    result = {"matched_slices_per_phase": pairs, "matched_decode_request_ms_per_phase": exposure_ms, "strata": strata}
    for phase, total in totals.items():
        tokens = total["post_first_tokens"]
        drafted = total["mtp_draft_tokens"]
        result[phase] = dict(weighted_token_deltas=dict(total),
                             post_first_ms_per_token=exposure_ms / tokens if tokens else None,
                             mtp_acceptance=total["mtp_accepted_tokens"] / drafted if drafted else None)
    if not pairs:
        reason = "no_common_replica_occupancy_with_verified_meter"
    elif any(result[phase]["post_first_ms_per_token"] is None for phase in totals):
        reason = "no_positive_post_first_tokens"
    else:
        reason = None
    result.update(status="unidentifiable" if reason else "matched_diagnostic", reason=reason)
    return result


def compare(evidence: Path):
    manifest, replicas, siblings, cells, sha = load_grid(evidence)
    expected = (manifest["end_ns"] - manifest["start_ns"]) // SLICE_NS * len(replicas)
    clock = manifest.get("clock_verified") is True
    occupancy = {cell: slice_occupancy(row, replicas[cell[0]]) for cell, row in cells.items()}
    meters = {cell: slice_meter(row) if occupancy[cell] is not None else ("occupancy_unknown", None)
              for cell, row in cells.items()}
    conflicts = inconsistent_edges(cells, meters)
    strata = defaultdict(lambda: dict(steady=[], drain=[]))
    sibling_strata = defaultdict(lambda: dict(steady=[], drain=[]))
    exposures = defaultdict(Counter)
    exclusions = Counter()
    meter_quality = Counter()
    largest_lag = None
    for cell, row in cells.items():
        port, left = cell
        right = row["end_ns"]
        own = occupancy[cell]
        meter_reason, measured = meters[cell]
        if cell in conflicts:
            meter_reason = "meter_invalid"
        meter_quality[meter_reason or measured[0]] += 1
        if meter_reason is None:
            lag = max(row["meter"][side]["sample_ns"] - row["meter"][side]["cut_ns"] for side in ("before", "after"))
            largest_lag = lag if largest_lag is None else max(largest_lag, lag)
        if own is None:
            exclusions["occupancy_unknown"] += 1
            continue
        lo, hi, first_lo, first_hi = own
        if right <= manifest["last_issue_ns"] and first_lo > 0:
            phase = "steady"
        elif left >= manifest["last_issue_ns"] and first_hi == 0:
            phase = "drain"
        else:
            exclusions["outside_regimes"] += 1
            continue
        if lo != hi or not lo:
            exclusions["variable_occupancy" if lo != hi else "no_active_decode"] += 1
            continue
        if meter_reason:
            exclusions[meter_reason] += 1
            continue
        source, counts = measured
        if not clock:
            continue
        key = (port, lo, source)
        strata[key][phase].append(counts)
        peer = occupancy.get((siblings[port], left))
        exposures[port, phase][peer] += 1
        if peer is not None and peer[0] == peer[1]:
            sibling_strata[(*key, peer[0], peer[2], peer[3])][phase].append(counts)
    own_matches, same_sibling = matching(strata), matching(sibling_strata)
    blocking = []
    if not clock:
        blocking.append("common_clock_unverified")
    if len(cells) != expected:
        blocking.append("missing_grid_slices")
    if own_matches["reason"]:
        blocking.append(own_matches["reason"])
    adjusted_drain = same_sibling["drain"]["post_first_ms_per_token"]
    return dict(schema=SCHEMA, evidence_sha256=sha, duration_ms=SLICE_NS / 1e6,
                status="unidentifiable" if blocking else "matched_diagnostic", blocking=blocking,
                expected_slices=expected, observed_slices=len(cells), exclusions=dict(exclusions),
                meter_quality=dict(meter_quality), max_meter_sample_lag_ms=largest_lag / 1e6 if largest_lag is not None else None,
                conflicting_meter_slices=len(conflicts), matches=own_matches, same_sibling_matches=same_sibling,
                same_sibling_drain_at_or_below_25=(adjusted_drain <= 25 if not blocking
                    and same_sibling["status"] == "matched_diagnostic" else None),
                sibling_exposure=[dict(port=port, phase=phase, sibling_port=siblings[port],
                                       states=[dict(occupancy=state, slices=count) for state, count in counts.items()])
                                  for (port, phase), counts in sorted(exposures.items())],
                metric_scope="Fixed-slice native post-first token pace and per-replica MTP. Full-request origin TPOT is separate.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    command = commands.add_parser("compare", help="Compare a sealed same-clock native observation grid")
    command.add_argument("--evidence", type=Path, required=True)
    command.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = compare(args.evidence)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


if __name__ == "__main__":
    main()
