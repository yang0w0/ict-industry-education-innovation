"""Measure prefill pressure during decode on profiled upstream streams."""
from argparse import ArgumentParser
from bisect import bisect_right
from collections import defaultdict
import json
from pathlib import Path
from statistics import fmean

from analyze_ab_tail import arm_rows, decode_api
from analyze_origin_occupancy import load, records, unique


def integrals(origins):
    deltas = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    for backend, dispatch, first, end, _ in origins.values():
        deltas[backend][dispatch][0] += 1
        deltas[backend][first][0] -= 1
        deltas[backend][first][1] += 1
        deltas[backend][end][1] -= 1
    result = {}
    for backend, events in deltas.items():
        points, area, level = [], [0, 0], [0, 0]
        previous = min(events)
        for now, delta in sorted(events.items()):
            for index in range(2):
                area[index] += level[index] * (now - previous)
                level[index] += delta[index]
            if min(level) < 0:
                raise ValueError("invalid origin timeline")
            points.append((now, *area, *level))
            previous = now
        result[backend] = ([point[0] for point in points], points)
    return result


def area_at(indexed, at):
    times, points = indexed
    point = points[bisect_right(times, at) - 1]
    when, p_area, d_area, pending, decoding = point
    return p_area + pending * (at - when), d_area + decoding * (at - when)


def metrics(rows):
    return {
        "n": len(rows),
        "pending_during_decode_mean": fmean(row[0] for row in rows),
        "other_decoding_mean": fmean(row[1] for row in rows),
        "gateway_tpot_mean_ms": fmean(row[2] for row in rows),
        "direct_tpot_same_inputs_mean_ms": (fmean(row[3] for row in rows) if rows[0][3] is not None else None),
    }


def analyze(folder, labels, decode, direct):
    _, origins, _, _ = load(folder)
    index = integrals(origins)
    samples = arm_rows(folder, labels, decode, gateway=True)
    groups = defaultdict(list)
    for sid, (backend, _, first, end, _) in origins.items():
        row = samples[sid]
        if row["tpot"] is None:
            continue
        if direct is None:
            baseline = None
        else:
            matched = direct.get(sid)
            if matched is None or matched["tpot"] is None:
                continue
            baseline = matched["tpot"]
        p0, d0 = area_at(index[backend], first)
        p1, d1 = area_at(index[backend], end)
        pending = (p1 - p0) / (end - first)
        decoding = (d1 - d0) / (end - first) - 1
        value = (pending, decoding, row["tpot"], baseline)
        groups["all"].append(value)
        groups[f"pending_{int(pending)//2*2}_to_{int(pending)//2*2+2}"].append(value)
        groups[f"decoding_{int(decoding)//4*4}_to_{int(decoding)//4*4+4}"].append(value)
        groups[f"card_{backend}"].append(value)
        groups["first_100_inputs" if row["seq"] < 100 else "after_first_100_inputs"].append(value)
        groups[row["cohort"]].append(value)
    return {key: metrics(group) for key, group in sorted(groups.items())}


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("labels", type=Path)
    parser.add_argument("frozen_decoder", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--direct", type=Path)
    parser.add_argument("--gateway", action="append", required=True, help="label=window directory")
    args = parser.parse_args()
    labels = unique(((row["session_id"], row) for row in records(args.labels)), "label")
    decode = decode_api(args.frozen_decoder)
    direct = arm_rows(args.direct, labels, decode, gateway=False) if args.direct else None
    result = {"coverage": "profiled successful native TPOT measurements, matched to direct when provided",
              "clock": "client visible decode within access log's approximate dispatch-to-handler-finish interval",
              "arms": {}}
    for gateway in args.gateway:
        name, folder = gateway.split("=", 1)
        result["arms"][name] = analyze(Path(folder), labels, decode, direct)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2)
        stream.write("\n")


if __name__ == "__main__":
    main()
