"""Read-only capacity evidence checks. Stdlib only; never invokes Go/services.

Usage: python -B recompute_capacity.py --self-test
       python -B recompute_capacity.py --input access.jsonl --output result.json
A valid join is evidence eligibility, NOT a physical queue/capacity estimate.
"""
import argparse
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path

U64 = (1 << 64) - 1


def integer(value, name, upper=U64):
    if type(value) is not int or not 0 <= value <= upper:
        raise ValueError("invalid_" + name)
    return value


def check(choice, attempt):
    """No use of final backend, GT, HIT/MISS, completion or future samples."""
    try:
        obs = choice["observation"]
        sample = obs["sample"]
        identity = obs["identity"]
        for name in ("epoch", "model", "backend_id", "backend_model"):
            if not isinstance(identity.get(name), str) or not identity[name]:
                raise ValueError("missing_identity")
        if integer(identity["generation"], "generation") == 0:
            raise ValueError("missing_generation")
        if any(v != identity for v in (sample["identity"], attempt["identity"])):
            raise ValueError("generation_mismatch")
        if attempt["selected"] != choice["selected"]:
            raise ValueError("choice_join_mismatch")
        for record in (choice, sample, attempt):
            if record.get("valid") is not True:
                return {"valid": False, "unknown": record.get("unknown") or "invalid_record"}
        if integer(choice["choice_do_count"], "choice_do_count") != 1 or integer(attempt["choice_do_ordinal"], "choice_do_ordinal") != 1:
            raise ValueError("multiple_do_same_choice")
        if integer(attempt["attempt_in_request"], "attempt_in_request") != 1:
            raise ValueError("retry_attempt")
        if integer(sample["scrape_sequence"], "scrape_sequence") == 0:
            raise ValueError("missing_sequence")
        if sample.get("queue_valid") is not True or sample.get("running_valid") is not True:
            raise ValueError("missing_capacity_metric")
        queue = integer(sample["queue"], "queue", (1 << 63) - 1)
        running = integer(sample["running"], "running", (1 << 63) - 1)
        points = [sample["start"], sample["receive"], sample["publish"], obs["captured"], choice["selected"], attempt["actual_do"]]
        for point in points:
            if point.get("valid") is not True:
                return {"valid": False, "unknown": point.get("unknown") or "invalid_point"}
            for field in ("elapsed_ns", "admitted", "do_started"):
                integer(point[field], field, (1 << 63) - 1 if field == "elapsed_ns" else U64)
        for a, b in zip(points, points[1:]):
            if a["elapsed_ns"] > b["elapsed_ns"]:
                raise ValueError("future_or_reversed_interval")
            if a["admitted"] > b["admitted"] or a["do_started"] > b["do_started"]:
                raise ValueError("counter_regression")
        if choice["selected"]["admitted"] <= obs["captured"]["admitted"]:
            raise ValueError("missing_selected_admission")
        if attempt["actual_do"]["do_started"] <= choice["selected"]["do_started"]:
            raise ValueError("missing_actual_do_increment")
        return {"valid": True, "backend_id": identity["backend_id"], "epoch": identity["epoch"],
                "generation": identity["generation"], "scrape_sequence": sample["scrape_sequence"],
                "queue_at_scrape": queue, "running_at_scrape": running,
                "admitted_since_publish": choice["selected"]["admitted"] - sample["publish"]["admitted"],
                "do_started_since_publish": attempt["actual_do"]["do_started"] - sample["publish"]["do_started"],
                "sample_age_from_receive_ns": choice["selected"]["elapsed_ns"] - sample["receive"]["elapsed_ns"],
                "physical_queue_estimate": "UNKNOWN"}
    except (KeyError, TypeError, ValueError) as exc:
        return {"valid": False, "unknown": str(exc) if isinstance(exc, ValueError) else "missing_or_malformed"}


def records(row):
    observation = row.get("gateway_observation")
    if not isinstance(observation, dict):
        return [{"valid": False, "unknown": "missing_gateway_observation"}]
    if observation.get("capacity_unknown"):
        return [{"valid": False, "unknown": observation["capacity_unknown"]}]
    choices = observation.get("capacity_choices") or []
    attempts = observation.get("attempts") or []
    results = []
    for choice in choices:
        matches = [a["capacity"] for a in attempts if a.get("capacity") and a["capacity"].get("identity") == choice.get("observation", {}).get("identity") and a["capacity"].get("selected") == choice.get("selected")]
        if len(matches) == 1:
            results.append(check(choice, matches[0]))
        else:
            results.append({"valid": False, "unknown": "no_do" if not matches else "multiple_do_same_choice"})
    for attempt in attempts:
        cap = attempt.get("capacity")
        if not cap:
            results.append({"valid": False, "unknown": "missing_attempt_capacity"})
        elif not any(cap.get("identity") == c.get("observation", {}).get("identity") and cap.get("selected") == c.get("selected") for c in choices):
            results.append({"valid": False, "unknown": cap.get("unknown") or "missing_choice"})
    return results or [{"valid": False, "unknown": "no_capacity_choice_or_do"}]


def fixture():
    identity = dict(epoch="offline-fixture", model="model", backend_id="node", backend_model="backend", revision="r", generation=1)
    def point(t, admitted=0, do=0):
        return dict(unix_ns=1000+t, elapsed_ns=t, admitted=admitted, do_started=do, valid=True)
    sample = dict(identity=identity.copy(), scrape_sequence=1, start=point(10), receive=point(20), publish=point(30), running=0, running_valid=True, queue=0, queue_valid=True, valid=True)
    choice = dict(observation=dict(identity=identity.copy(), captured=point(40), sample=sample), selected=point(50, 1), choice_do_count=1, valid=True)
    attempt = dict(identity=identity.copy(), selected=point(50, 1), actual_do=point(60, 1, 1), choice_do_ordinal=1, attempt_in_request=1, valid=True)
    return choice, attempt


def self_test():
    base_c, base_a = fixture()
    assert check(base_c, base_a)["valid"]
    cases = []
    def control(name, mutate, reason):
        c, a = deepcopy(base_c), deepcopy(base_a)
        mutate(c, a)
        result = check(c, a)
        assert result == {"valid": False, "unknown": reason}, (name, result)
        cases.append(name)
    control("future_publish", lambda c, a: c["observation"]["sample"]["publish"].update(elapsed_ns=55), "future_or_reversed_interval")
    control("wrong_generation", lambda c, a: a["identity"].update(generation=2), "generation_mismatch")
    control("counter_regression", lambda c, a: a["actual_do"].update(admitted=0), "counter_regression")
    control("invalid_zero_queue", lambda c, a: c["observation"]["sample"].update(queue_valid=False), "missing_capacity_metric")
    control("no_receive", lambda c, a: c["observation"]["sample"].pop("receive"), "missing_or_malformed")
    control("overflow", lambda c, a: a["actual_do"].update(admitted=U64+1), "invalid_admitted")
    control("float_units", lambda c, a: a["actual_do"].update(elapsed_ns=60.0), "invalid_elapsed_ns")
    control("retry", lambda c, a: a.update(attempt_in_request=2), "retry_attempt")
    control("duplicate_choice_do", lambda c, a: a.update(choice_do_ordinal=2), "multiple_do_same_choice")
    control("retired_generation", lambda c, a: a.update(valid=False, unknown="retired_generation"), "retired_generation")
    control("missing_admission_increment", lambda c, a: c["observation"]["captured"].update(admitted=1), "missing_selected_admission")
    control("missing_do_increment", lambda c, a: a["actual_do"].update(do_started=0), "missing_actual_do_increment")
    row = {"gateway_observation": {"capacity_choices": [base_c], "attempts": [{"capacity": base_a}]}}
    assert records(row)[0]["valid"]
    row["gateway_observation"]["attempts"].append({"capacity": base_a})
    assert records(row) == [{"valid": False, "unknown": "multiple_do_same_choice"}]
    row["gateway_observation"]["attempts"] = []
    assert records(row) == [{"valid": False, "unknown": "no_do"}]
    row["gateway_observation"]["capacity_unknown"] = "attempt_record_overflow"
    assert records(row) == [{"valid": False, "unknown": "attempt_record_overflow"}]
    cases += ["ambiguous_join", "no_do", "bounded_record_overflow"]
    return {"kind": "synthetic_python_negative_controls", "positive": 1, "negative": len(cases), "cases": cases, "go": "NOT_RUN", "native": "NOT_RUN"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--input", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.self_test:
        result = self_test()
    else:
        if args.input is None or args.output is None:
            parser.error("--input and --output are required")
        counts = Counter()
        rows = eligible = 0
        for line in args.input.read_text(encoding="utf-8-sig").splitlines():
            if not line.strip(): continue
            rows += 1
            try: joined = records(json.loads(line))
            except (ValueError, TypeError, AttributeError, KeyError): joined = [{"valid": False, "unknown": "malformed_row"}]
            for record in joined:
                if record["valid"]: eligible += 1
                else: counts[record["unknown"]] += 1
        result = {"input_rows": rows, "eligible_joins": eligible, "unknown": dict(counts), "physical_queue_estimate": "UNKNOWN", "performance_benefit": "NOT_MEASURED"}
    if args.output:
        args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=True))


if __name__ == "__main__":
    main()
