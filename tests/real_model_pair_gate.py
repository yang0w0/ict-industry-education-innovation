#!/usr/bin/env python3
"""Check the 30/20 numerical gate for one sealed real-model D/G pair."""
from __future__ import annotations

import argparse
import hashlib
import json
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

PLAN_SCHEMA = "routecache.real-model-dg-plan.v1"
PAIR_SCHEMA = "routecache.real-model-dg-pair.v1"
PROTOCOL = "real-model-dg-30-20-v1"
METRICS = {
    "ttft_p99": {"population": "shared_first_pass", "method": "nearest_rank", "max_gateway_ratio": "0.70"},
    "origin_mean_tpot": {"population": "shared_origins_with_native_usage", "method": "mean", "max_gateway_ratio": "0.80"},
}
INPUT_HASHES = ("workload_sha256", "labels_sha256")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha256_string(value):
    return isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


def pinned_bytes(path, expected):
    require(path.is_absolute() and sha256_string(expected), "absolute path and lowercase SHA-256 required")
    data = path.read_bytes()
    require(hashlib.sha256(data).hexdigest() == expected, f"{path.name}: SHA-256 mismatch")
    return data


def parse_json(raw, *, parse_float=Decimal):
    def unique_object(items):
        obj = dict(items)
        require(len(obj) == len(items), "duplicate JSON member")
        return obj

    value = json.loads(raw, parse_float=parse_float, object_pairs_hook=unique_object)
    require(isinstance(value, dict), "expected a JSON object")
    return value


def milliseconds(value):
    if value is None:
        return None
    finite = type(value) is int or isinstance(value, Decimal) and value.is_finite()
    require(finite and value >= 0, "invalid timing value")
    return Fraction(value)


def read_arm(directory, receipt, plan_sha256, plan, arm):
    require(isinstance(receipt, dict) and receipt.get("arm") == arm, "arm identity mismatch")
    require(receipt.get("plan_sha256") == plan_sha256 and all(receipt.get(k) == plan[k] for k in INPUT_HASHES),
            f"{arm}: frozen workload, labels or plan mismatch")
    require(receipt.get("raw_audit_passed") is True and sha256_string(receipt.get("source_archive_sha256")),
            f"{arm}: verified raw archive receipt required")
    location = receipt.get("requests")
    require(isinstance(location, str) and not Path(location).is_absolute(), f"{arm}: relative ledger path required")
    path = (directory / location).resolve()
    require(path.is_relative_to(directory), f"{arm}: ledger outside evidence directory")
    rows = []
    sessions = set()
    for line in pinned_bytes(path, receipt.get("requests_sha256")).splitlines():
        row = parse_json(line)
        session = row.get("session_id")
        sequence = row.get("sequence")
        require(isinstance(session, str) and session and session not in sessions
                and type(sequence) is int and sequence >= 0
                and row.get("cohort") in ("NEW", "REPEAT") and sha256_string(row.get("payload_sha256")),
                f"{arm}: missing or duplicate first-pass identity")
        require(all(type(row.get(key)) is bool for key in ("success", "origin", "exact_integer"))
                and (arm != "D" or row["origin"]), f"{arm}: invalid route or quality status")
        tokens = row.get("output_tokens")
        require(tokens is None or type(tokens) is int and tokens >= 0, f"{arm}: invalid native token count")
        row["ttft_ms"] = milliseconds(row.get("ttft_ms"))
        row["tpot_ms"] = milliseconds(row.get("tpot_ms"))
        require(not row["success"] or row["ttft_ms"] is not None, f"{arm}: successful row lacks TTFT")
        require(not row["origin"] or row["tpot_ms"] is None or tokens is not None and tokens > 1,
                f"{arm}: origin TPOT lacks eligible native output count")
        sessions.add(session)
        rows.append(row)
    rows.sort(key=lambda row: row["sequence"])
    require(rows and all(i == row["sequence"] for i, row in enumerate(rows)), f"{arm}: incomplete first-pass sequence")
    return rows


def population_counts(rows):
    return {
        "requests": len(rows),
        "failed": sum(not row["success"] for row in rows),
        "wrong": sum(row["success"] and not row["exact_integer"] for row in rows),
        "new_reuse": sum(row["cohort"] == "NEW" and not row["origin"] for row in rows),
    }


def nearest_rank_p99(values):
    ordered = sorted(values)
    return ordered[(99 * len(ordered) + 99) // 100 - 1]


def comparison(direct, gateway, max_ratio):
    return {
        "D": float(direct),
        "G": float(gateway),
        "max_gateway_ratio": max_ratio,
        "ratio_pass": direct > 0 and gateway <= direct * Fraction(max_ratio),
    }


def evaluate(plan_path, plan_sha256, pair_path, pair_sha256):
    plan = parse_json(pinned_bytes(plan_path, plan_sha256))
    require(plan.get("schema") == PLAN_SCHEMA and plan.get("protocol") == PROTOCOL and plan.get("metrics") == METRICS
            and all(sha256_string(plan.get(k)) for k in INPUT_HASHES), "invalid frozen 30/20 plan")
    evidence = parse_json(pinned_bytes(pair_path, pair_sha256))
    arms = evidence.get("arms")
    require(evidence.get("schema") == PAIR_SCHEMA and isinstance(arms, dict) and set(arms) == {"D", "G"},
            "expected sealed D/G evidence receipts")
    d, g = (read_arm(pair_path.resolve().parent, arms[arm], plan_sha256, plan, arm) for arm in ("D", "G"))
    shared = list(zip(d, g))
    identity = ("session_id", "sequence", "cohort", "payload_sha256")
    require(all(all(left[k] == right[k] for k in identity) for left, right in shared), "common input identity mismatch")
    successful = [(left, right) for left, right in shared if left["success"] and right["success"]]
    origins = [(left, right) for left, right in successful if left["origin"] and right["origin"]]
    measured = [(left, right) for left, right in origins if left["tpot_ms"] is not None and right["tpot_ms"] is not None]
    counts = {"D": population_counts(d), "G": population_counts(g)}
    quality_pass = all(not any(c[key] for key in ("failed", "wrong", "new_reuse")) for c in counts.values())
    ttft = None
    tpot = None
    if successful:
        d_p99 = nearest_rank_p99(left["ttft_ms"] for left, _ in successful)
        g_p99 = nearest_rank_p99(right["ttft_ms"] for _, right in successful)
        ttft = comparison(d_p99, g_p99, METRICS["ttft_p99"]["max_gateway_ratio"])
    if measured:
        d_mean = sum(left["tpot_ms"] for left, _ in measured) / len(measured)
        g_mean = sum(right["tpot_ms"] for _, right in measured) / len(measured)
        tpot = comparison(d_mean, g_mean, METRICS["origin_mean_tpot"]["max_gateway_ratio"])
    return {
        "protocol": PROTOCOL,
        "plan_sha256": plan_sha256,
        "pair_sha256": pair_sha256,
        "source_archives": {arm: receipt["source_archive_sha256"] for arm, receipt in arms.items()},
        "scope": "single_pair_numeric_validation",
        "formal_acceptance": False,
        "counts": counts,
        "shared_first_pass": len(shared),
        "shared_successful_ttft": len(successful),
        "shared_origins": len(origins),
        "shared_origins_with_native_tpot": len(measured),
        "matched_origin_output_token_differences": sum(left["output_tokens"] != right["output_tokens"] for left, right in measured),
        "quality_pass": quality_pass,
        "ttft_p99_ms": ttft,
        "origin_mean_tpot_ms_per_token": tpot,
        "numerical_gate_pass": bool(quality_pass and ttft and ttft["ratio_pass"] and tpot and tpot["ratio_pass"]),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--plan-sha256", required=True)
    parser.add_argument("--pair", type=Path, required=True)
    parser.add_argument("--pair-sha256", required=True)
    args = parser.parse_args()
    try:
        result = evaluate(args.plan, args.plan_sha256, args.pair, args.pair_sha256)
        print(json.dumps(result, allow_nan=False, indent=2))
    except (OSError, ValueError, OverflowError) as exc:
        parser.exit(2, f"{exc}\n")
    return 0 if result["numerical_gate_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
