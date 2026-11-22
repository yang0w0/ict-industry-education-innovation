"""Small keyed additions to the immutable main extraction; offline only."""
from collections import Counter
import argparse
import importlib.util
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("_phase_main_helpers", HERE/"extract_phase_pairs.py")
core = importlib.util.module_from_spec(spec)
spec.loader.exec_module(core)
CONTEXT = ("prefix_hit_tokens", "prefix_saving_tokens", "service_curve_amplification", "decode_load_exposure")
METRICS = ("gateway_pre_Do_ms", "backend_queue_wall_ms", "backend_prefill_wall_ms",
           "backend_after_prefill_to_first_content_ms", "client_first_body_TTFT_ms")


def sign(value):
    return None if not core.finite(value) else "positive" if value > 0 else "negative" if value < 0 else "zero"


def read_csv_gz(files, path):
    import csv
    import gzip
    with gzip.open(files.track(path), "rt", encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--main-results", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    source, output = args.main_results.resolve(), args.output.resolve()
    if output.exists() or not output.is_relative_to(HERE) or not source.is_relative_to(HERE):
        raise ValueError("Use existing main extraction and fresh output under analysis")
    output.mkdir()
    files = core.Files(output, 4*1024**2)
    files.track(Path(__file__)); files.track(HERE/"extract_phase_pairs.py")
    files.read(source/"SUMMARY.json")
    actual = read_csv_gz(files, source/"all-8738-request-phases.csv.gz")
    actual_by_arm = {i: {r["response_request_id"]: r for r in actual if int(r["arm"]) == i} for i in (1, 2, 3, 4)}
    contexts, all_context = {}, []
    for i in (1, 2, 3, 4):
        records = {}
        for line, event in files.lines(core.CAMPAIGN/f"a{i:02d}/batches/c030-gateway/native/gateway.stdout.log", banners=True):
            rid = event.get("request_id")
            if event.get("msg") != "request" or rid not in actual_by_arm[i]:
                continue
            if rid in records:
                raise ValueError("Duplicate context origin")
            source_row = actual_by_arm[i][rid]
            records[rid] = {"arm": i, "input_id": source_row["input_id"], "response_request_id": rid,
                **{key: event.get(key) for key in CONTEXT}, "source_gateway_line": line,
                "presence": {key: key in event for key in CONTEXT}}
        assert set(records) == set(actual_by_arm[i])
        contexts[i] = records
        all_context.extend(records.values())
    files.rows("all-8738-prefix-amplification.csv.gz", all_context)
    pairs = {}
    paired_context = []
    for number, (oi, pi) in enumerate(core.PAIRS, 1):
        rows = read_csv_gz(files, source/f"pair-{number}-all-common-inputs.csv.gz")
        pairs[number] = {r["input_id"]: r for r in rows}
        for row in rows:
            o, p = contexts[oi][row["O_response_request_id"]], contexts[pi][row["P_response_request_id"]]
            assert o["input_id"] == p["input_id"] == row["input_id"]
            paired_context.append({"pair": number, "input_id": row["input_id"], "comparison_group": row["comparison_group"],
                "node_direction": row["node_direction"], "phase_pair": row["phase_pair"],
                "O_response_request_id": o["response_request_id"], "P_response_request_id": p["response_request_id"],
                **{"O_"+k: o[k] for k in CONTEXT}, **{"P_"+k: p[k] for k in CONTEXT},
                "O_presence": o["presence"], "P_presence": p["presence"]})
    files.rows("all-4139-common-prefix-amplification.csv.gz", paired_context)
    repeated, summaries = [], []
    for stratum in ("FIT_FIT", "CAL_CAL"):
        sides = {}
        for n in (1, 2):
            sides[n] = {label: r for label, r in pairs[n].items() if r["comparison_group"] == "BOTH_MISS_SAME_NODE"
                        and stratum in json.loads(r["phase_strata"])}
        labels = sorted(set(sides[1]) & set(sides[2]))
        local = []
        for label in labels:
            a, b = sides[1][label], sides[2][label]
            assert all(a[k] == b[k] for k in ("frozen_payload_sha256", "text_sha256", "cohort"))
            row = {"phase_stratum": stratum, "input_id": label,
                "pair1_node_direction": a["node_direction"], "pair2_node_direction": b["node_direction"],
                "pair1_O_request_id": a["O_response_request_id"], "pair1_P_request_id": a["P_response_request_id"],
                "pair2_O_request_id": b["O_response_request_id"], "pair2_P_request_id": b["P_response_request_id"]}
            for metric in METRICS:
                x, y = core.number(a["P_minus_O_"+metric]), core.number(b["P_minus_O_"+metric])
                sx, sy = sign(x), sign(y)
                row.update({"pair1_delta_"+metric: x, "pair2_delta_"+metric: y,
                    "sign_pair_"+metric: sx+"/"+sy if sx is not None and sy is not None else None,
                    "same_nonzero_direction_"+metric: sx == sy and sx in ("positive", "negative") if sx is not None and sy is not None else None})
            local.append(row)
        repeated.extend(local)
        summaries.append({"phase_stratum": stratum, "pair1_same_node_population": len(sides[1]),
            "pair2_same_node_population": len(sides[2]), "identical_input_intersection": len(labels),
            "node_directions_across_pairs": dict(Counter(r["pair1_node_direction"]+" | "+r["pair2_node_direction"] for r in local)),
            "metrics": {metric: {"sign_pairs": dict(Counter(r["sign_pair_"+metric] or "null" for r in local)),
                "both_positive": sum(r["sign_pair_"+metric] == "positive/positive" for r in local),
                "both_negative": sum(r["sign_pair_"+metric] == "negative/negative" for r in local),
                "both_zero": sum(r["sign_pair_"+metric] == "zero/zero" for r in local),
                "pair1_delta": core.statistics(r["pair1_delta_"+metric] for r in local),
                "pair2_delta": core.statistics(r["pair2_delta_"+metric] for r in local)} for metric in METRICS}})
    files.rows("repeat-direction-fitcal-samenode.csv.gz", repeated)
    files.write("repeat-direction-summary.json", {"schema": "same_input_repeated_direction_diagnostic_v1", "strata": summaries,
        "scope": "Each pair stays separate; exact label+payload+text+cohort intersection among both-MISS same-node fit-fit/cal-cal populations. No pooled independent N, causal claim, significance test, tail filter or phase inference for HIT."})
    files.write("context-summary.json", {"all_requests": len(all_context), "common_paired_rows": len(paired_context),
        "presence_by_arm": {str(i): {key: {"recorded": sum(r["presence"][key] for r in contexts[i].values()),
            "missing": sum(not r["presence"][key] for r in contexts[i].values())} for key in CONTEXT} for i in contexts},
        "scope": "Raw prefix hit/saving, service-curve amplification, and decode-load exposure preserve observed state only. Missing fields stay null; same-node prefill differences are not assigned to model fitting or cache causality."})
    for path, expected in files.manifest.items():
        stat = Path(path).stat()
        assert (stat.st_size, stat.st_mtime_ns) == (expected["bytes"], expected["mtime_ns"])
    files.write("evidence-sha256.json", files.manifest)
    print(json.dumps({"output": str(output), "encoded_bytes": files.spent,
        "repeat_intersections": [{"phase": r["phase_stratum"], "N": r["identical_input_intersection"]} for r in summaries]}))


if __name__ == "__main__":
    main()
