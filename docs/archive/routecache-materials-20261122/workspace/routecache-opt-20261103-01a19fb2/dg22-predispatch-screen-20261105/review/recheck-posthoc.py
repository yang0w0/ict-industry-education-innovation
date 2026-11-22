"""Independent full-denominator metric attachment after the decision lock."""
import gzip
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT.parent
LOCKED_SHA = "8d4a2ff3cb9c75286b3e128d0b1ce7f45fa6b1438aa751dff0cc970ebeec135c"
bindings = {}


def path_for(path):
    path = Path(path)
    path = path if path.exists() else Path(str(path)+".gz")
    bindings[str(path)] = hashlib.sha256(path.read_bytes()).hexdigest()
    return path


def read(path, jsonl=False):
    path = path_for(path)
    with (gzip.open(path, "rt", encoding="utf-8-sig") if path.suffix == ".gz" else path.open(encoding="utf-8-sig")) as stream:
        return [json.loads(line) for line in stream if line.strip()] if jsonl else json.load(stream)


def percentile(values):
    values = sorted(values)
    index = .99*(len(values)-1)
    lo, hi = math.floor(index), math.ceil(index)
    return values[lo] + (values[hi]-values[lo])*(index-lo)


def close(a, b):
    assert math.isclose(a, b, rel_tol=1e-12, abs_tol=1e-10), (a, b)


def main():
    locked_path = path_for(ROOT/"analysis/decisions-01/all4599-locked-decisions.jsonl.gz")
    assert bindings[str(locked_path)] == LOCKED_SHA
    locked = {(r["arm"], r["request_id"]): r for r in read(locked_path, True)}
    assert len(locked) == 4599
    protocol = read(ROOT/"PROTOCOL.json")
    evaluated = read(ROOT/"analysis/evaluation-01/SUMMARY.json")
    attached = {(r["arm"], r["request_id"]): r for r in read(ROOT/"analysis/evaluation-01/all4599-posthoc-reference-evaluation.jsonl.gz", True)}
    assert attached.keys() == locked.keys()
    helper = path_for(BASE/"independent_verify.py")
    spec = importlib.util.spec_from_file_location("native_metric_decoder", helper)
    native = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(native)
    results = []
    for i, arm in enumerate((2, 3)):
        batch = BASE/f"dp30v3/a{arm:02d}/batches/c030-gateway"
        aggregate = read(batch/"artifacts/profile_export_aiperf.json")
        traces = {r["metadata"]["x_request_id"]: r for r in read(batch/"artifacts/profile_export.jsonl", True)}
        raw = read(batch/"artifacts/profile_export_raw.jsonl", True)
        assert len(traces) == len(raw) == protocol["full_request_denominators"][i]
        ttfts, body_ttfts, tpots, covered, uncovered, above_count, eligible = [], [], [], 0, 0, 0, 0
        for record in raw:
            trace = traces[record["metadata"]["x_request_id"]]
            headers = {k.lower(): str(v) for k, v in trace["trace_data"]["response_headers"].items()}
            key = (arm, headers["x-request-id"])
            assert trace["metadata"]["conversation_id"] == record["metadata"]["conversation_id"] == locked[key]["input_id"]
            outcome = native.decode_sse(record)
            assert not outcome["errors"] and math.isfinite(outcome["tpot_ms"]) and math.isfinite(outcome["ttft_ms"])
            ttft = native.native_value(trace, "time_to_first_token")
            assert math.isfinite(ttft)
            ttfts.append(ttft); body_ttfts.append(outcome["ttft_ms"]); tpots.append(outcome["tpot_ms"])
            decision = locked[key]["EMPIRICAL_JUDGABLE"] is True
            above = ttft > protocol["P99_reference_ms"][i]
            above_count += above; eligible += decision
            covered += above and decision; uncovered += above and not decision
            row = attached[key]
            assert row["native_TTFT_ms"] == ttft and row["client_body_TTFT_ms"] == outcome["ttft_ms"]
            assert row["delivery_TPOT_ms_per_Mock_unit"] == outcome["tpot_ms"]
            assert row["EMPIRICAL_JUDGABLE"] == decision and row["above_reference_posthoc_only"] == above
            assert row["qualified_covered_reference_request"] == (above and decision)
            assert row["oracle0_TTFT_ms_fixed_trajectory_only"] == (0 if decision else ttft)
            assert row["oracle0_TPOT_ms_fixed_trajectory_only"] == (0 if decision else outcome["tpot_ms"])
            if headers["x-cache-status"] == "HIT": assert outcome["tpot_ms"] == 0
        assert eligible == 0
        n, p99, mean = len(ttfts), percentile(ttfts), math.fsum(tpots)/len(tpots)
        summary = next(r for r in evaluated["arms"] if r["arm"] == arm)
        close(p99, aggregate["time_to_first_token"]["p99"])
        close(p99, summary["native_linear_P99_recomputed_ms"])
        close(p99, summary["registered_eligible_only_oracle0_P99_ms"])
        close(mean, summary["baseline_request_equal_mean_TPOT_ms"])
        close(mean, summary["registered_eligible_only_oracle0_mean_TPOT_ms"])
        assert summary["reference_coverage_posthoc_only"] == dict(above_reference=above_count,
            above_reference_all_MISS=True, qualified_count=eligible, qualified_above_reference=covered, uncovered_above_reference=uncovered)
        assert above_count == (68 if arm == 2 else 34) and covered == 0 and uncovered == above_count
        assert p99 > protocol["P99_reference_ms"][i]
        target_tpot = protocol["mean_TPOT_reference_ms_per_Mock_unit"][i]
        assert mean <= target_tpot
        results.append(dict(arm=arm, full_denominator=n, eligible=eligible, above_reference=above_count,
            covered=covered, uncovered=uncovered, native_P99_ms=p99, registered_oracle0_P99_ms=p99,
            reference_P99_ms=protocol["P99_reference_ms"][i], P99_reference_met=False,
            mean_TPOT_ms=mean, mean_TPOT_budget_ms=target_tpot, mean_TPOT_headroom_ms=target_tpot-mean,
            baseline_mean_TPOT_reference_met=True, reroute_TPOT_safety="UNKNOWN",
            native_TTFT_vs_client_firstbody_row_values_separately_checked=n))
    assert hashlib.sha256(locked_path.read_bytes()).hexdigest() == LOCKED_SHA
    path_for(Path(__file__))
    output = ROOT/"review/posthoc-independent-review.json"
    with output.open("x", encoding="utf-8") as stream:
        json.dump(dict(schema="independent_full4599_posthoc_metric_attachment_review_v1", passed=True,
            all_native_and_firstbody_and_TPOT_rows_independently_decoded=4599, mismatches=0,
            locked_decision_sha256=LOCKED_SHA, arms=results, input_bindings=bindings,
            new_requests=0, services=0, RPC=0,
            conclusion="Stop this single rule: zero eligible actions, zero reference coverage, empty-set oracle P99 unchanged. Baseline TPOT passes historical reference but does not certify any altered routing.",
            boundaries=["References are old B24 full, not contemporaneous controls.",
                        "Oracle0 retains all request denominators and only edits eligible rows, which are empty.",
                        "Firstbody T histories are not native TTFT or delivery TPOT predictors.",
                        "Trace-asof SelectedAt drives age, independent of current calendar date."]), stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    print(json.dumps(results))


if __name__ == "__main__":
    main()
