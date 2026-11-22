"""Compare first-token tail timing and decode on the identical three-arm cohort."""
import argparse
from collections import Counter, defaultdict
import importlib.util
import json
import math
from pathlib import Path
from statistics import fmean

from analyze_origin_occupancy import load, profiled, quantile, records, summary, unique


def decode_api(path):
    spec = importlib.util.spec_from_file_location("frozen_raw_decoder", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.decode


def arm_rows(folder, labels, decode, gateway):
    if gateway:
        _, origins, counts, _ = load(folder)
        if counts["origin"] != len(origins):
            raise ValueError("gateway origin trace does not completely cover the window")
    else:
        origins = None

    def items():
        for raw in profiled(folder / "aiperf/profile_export_raw.jsonl"):
            meta = raw["metadata"]
            key = meta["conversation_id"]
            label = labels[key]
            answer, usage, finish, done, ttft, tpot = decode(raw)
            if (raw["status"] != 200 or finish != "stop" or not done or ttft is None
                    or meta.get("was_cancelled") or raw.get("error")
                    or str(label["expected"]) != answer):
                raise ValueError("invalid answer or incomplete profiled stream")
            yield key, {
                "seq": label["sequence"], "cohort": label["cohort"],
                "ttft": ttft, "tpot": tpot, "tokens": usage.get("completion_tokens"),
                "start": raw["start_perf_ns"], "origin": not gateway or key in origins,
                "backend": origins[key][0] if gateway and key in origins else None,
                "dispatch_ms": origins[key][-1] / 1e6 if gateway and key in origins else None,
            }

    rows = unique(items(), "first-pass session")
    if sorted(row["seq"] for row in rows.values()) != list(range(len(rows))):
        raise ValueError("first pass is not the contiguous frozen prefix")
    return rows


def tail_view(rows, selected, gate):
    first = min(row["start"] for row in rows.values())
    over = [rows[key] for key in selected if rows[key]["ttft"] > gate]
    segments = defaultdict(Counter)
    by_time = Counter()
    for row in over:
        segment = row["seq"] // 500 * 500
        elapsed_bin = (row["start"] - first) // 1_000_000_000
        by_time[elapsed_bin] += 1
        bucket = segments[segment]
        bucket["all"] += 1
        bucket["origin"] += row["origin"]
        if row["dispatch_ms"] is not None:
            bucket["dispatch_alone"] += row["dispatch_ms"] > gate
    near_gate = [row for row in over if row["dispatch_ms"] is not None and row["dispatch_ms"] <= gate]
    return {
        "n": len(over), "origin_n": sum(row["origin"] for row in over),
        "by_sequence_block_start": dict(sorted(segments.items())),
        "by_second_from_first_issue": dict(sorted(by_time.items())),
        "sequence": summary([row["seq"] for row in over]),
        "ms_from_first_issue": summary([(row["start"] - first) / 1e6 for row in over]),
        "excess_ms_when_dispatch_within_gate": summary([row["ttft"] - gate for row in near_gate]),
        "dispatch_ms_when_dispatch_within_gate": summary([row["dispatch_ms"] for row in near_gate]),
        "other_ms_when_dispatch_within_gate": summary([row["ttft"] - row["dispatch_ms"] for row in near_gate]),
    }


def metrics(rows_by_arm, selected):
    labels = tuple(rows_by_arm)
    aligned = [[rows_by_arm[arm][key] for arm in labels] for key in sorted(selected)]
    paired_origin = [group for group in aligned if all(row["origin"] and row["tpot"] is not None for row in group)]
    return {
        "ttft_p99_ms": {arm: quantile([group[index]["ttft"] for group in aligned], 99)
                        for index, arm in enumerate(labels)},
        "common_tpot_n": len(paired_origin),
        "common_tpot_average_ms": {
            arm: fmean([group[index]["tpot"] for group in paired_origin])
            for index, arm in enumerate(labels)
        },
        "common_tpot_cohort": dict(Counter(group[0]["cohort"] for group in paired_origin)),
        "common_tpot_output_tokens_differ": sum(len({row["tokens"] for row in group}) != 1
                                                for group in paired_origin),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("direct", "control", "decode", "labels", "frozen_decoder", "receipt", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    frozen = unique(((label["session_id"], label) for label in records(args.labels)), "label")
    decode = decode_api(args.frozen_decoder)
    rows = {name: arm_rows(getattr(args, name), frozen, decode, name != "direct")
            for name in ("direct", "control", "decode")}
    receipt = json.loads(args.receipt.read_text(encoding="utf-8"))
    assert {name: len(values) for name, values in rows.items()} == {
        "direct": receipt["arms"]["D"]["correct_wire"],
        **{name: receipt["arms"][name]["correct_wire"] for name in ("control", "decode")},
    }
    shared_all = set.intersection(*(set(arm) for arm in rows.values()))
    triple = metrics(rows, shared_all)
    direct_gate = triple["ttft_p99_ms"]["direct"] * 0.70
    result = {
        "shared_three_arm": len(shared_all), "triple": triple,
        "direct_p99_gate_ms": direct_gate,
        "maximum_above_gate": len(shared_all) - math.ceil(len(shared_all) * 0.99),
        "client_ttft_tail": {name: tail_view(values, shared_all, direct_gate)
                             for name, values in rows.items() if name != "direct"},
        "direct_tail_above_own_p95": tail_view(
            rows["direct"], shared_all, quantile([rows["direct"][key]["ttft"] for key in shared_all], 95)),
    }
    for name in ("control", "decode"):
        pair = metrics({"direct": rows["direct"], name: rows[name]}, rows["direct"].keys() & rows[name].keys())
        expected = receipt["arms"][name]["against_D"]
        if (pair["common_tpot_n"] != expected["common_origin_with_tpot"]
                or list(pair["ttft_p99_ms"].values()) != expected["ttft_p99_ms"]
                or any(abs(actual - ref) > 1e-9 for actual, ref in zip(
                    pair["common_tpot_average_ms"].values(), expected["origin_mean_tpot_ms"]))):
            raise ValueError("pair recomputation differs from frozen receipt")
        result[name + "_pair"] = pair

    with args.output.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2)
        handle.write("\n")


if __name__ == "__main__":
    main()
