"""Export the safe b216 first-pass ledger and recompute its L3 timing."""

import argparse
from bisect import bisect_left
from collections import Counter, defaultdict
import gzip
import hashlib
import itertools
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory


SOURCE = (Path(__file__).resolve().parents[1] / "results"
          / "c64-pair600-b216-mtp3-20261118-a" / "G-requests.safe.jsonl.gz")
SOURCE_SHA256 = "67f2be41c2111b856c9a80ffa9d5de77548a222fbd3658c75568a7501f0c2961"
LABELS_SHA256 = "4f9c2b8dcdc0f024f56b688366060c3c1df573389bf6c73db872dba0ce362c16"
POLICY_SHA256 = "14cba39b172e1138ffe4f49d96a9afcc91fa55a2cf9709c3de376d43540c889e"
FIRST_PASS = 20_000
SEMANTIC_COUNT = 10_000
TARGET = 4_000
MISSING = (
    "ordered_hybrid_candidates_and_versions",
    "origin_streams_and_verified_source_answers",
    "qdrant_write_ack_and_stage1_publication_order",
    "source_pair_final_reads_and_isolation",
)


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def load(source):
    if sha(source) != SOURCE_SHA256:
        raise ValueError("b216 safe source digest differs")
    with gzip.open(source, "rt", encoding="utf-8") as stream:
        rows = [json.loads(line) for line in itertools.islice(stream, FIRST_PASS)]
    if ([row["issue_rank"] for row in rows] != list(range(1, FIRST_PASS + 1))
            or {row["session_number"] for row in rows} != set(range(FIRST_PASS))
            or len({row["request_hmac"] for row in rows}) != FIRST_PASS
            or {row["role"] for row in rows} != {"G"}
            or Counter(row["input_kind"] for row in rows) != {"new": 10_000, "semantic": SEMANTIC_COUNT}):
        raise ValueError("b216 first-pass coverage, ordering, or labels differ")
    return rows


def stats(values):
    values = sorted(values)

    def quantile(fraction):
        rank = fraction * (len(values) - 1)
        left, right = values[math.floor(rank)], values[math.ceil(rank)]
        return round(left + (rank % 1) * (right - left), 6)

    return {"count": len(values), "p50": quantile(0.5), "p99": quantile(0.99)}


def is_l3(row):
    return row["cache_status"] == "HIT" and row.get("cache_layer") == "L3"


def earlier_completed_origins(rows, labels_path):
    if sha(labels_path) != LABELS_SHA256:
        raise ValueError("b216 workload labels digest differs")
    with labels_path.open(encoding="utf-8") as stream:
        labels = [json.loads(line) for line in stream]
    if len(labels) != FIRST_PASS or any(label["index"] != index for index, label in enumerate(labels)):
        raise ValueError("b216 workload labels order differs")
    by_intent = defaultdict(list)
    for row in rows:
        label = labels[row["session_number"]]
        if row["input_kind"] != label["kind"]:
            raise ValueError("request kind differs from sealed input")
        quality = row["quality"]
        if (label["kind"] == "semantic" and row["group"] == "origin"
                and quality["ok"] and quality["oracle_ok"] and quality["done"] and not quality["truncated"]):
            by_intent[label["intent_id"]].append(row["wall_ns"]["audited_terminal"])
    for dates in by_intent.values():
        dates.sort()
    return {
        row["session_number"]: bisect_left(by_intent[labels[row["session_number"]]["intent_id"]],
                                           row["wall_ns"]["audited_issue"])
        for row in rows if row["input_kind"] == "semantic"
    }


def planning_eligibility(semantic, labels_path, main_path, binary):
    from planning_l3_replay import INPUT_SHA, bridge_checks, records

    if sha(main_path) != INPUT_SHA:
        raise ValueError("b216 workload digest differs")
    labels, payloads = list(records(labels_path)), list(records(main_path))
    with TemporaryDirectory(prefix="rc-planning-history-") as case:
        checked, _ = bridge_checks(binary, payloads, POLICY_SHA256, Path(case),
                                   {row["session_number"]: {} for row in semantic}, labels)
    if (checked.keys() != {row["session_number"] for row in semantic}
            or any(item["recognized"] and not item["oracle_match"] for item in checked.values())):
        raise ValueError("planning bridge coverage or oracle validation differs")
    return {index: item["recognized"] for index, item in checked.items()}


def evidence_row(row, earlier, eligible):
    gateway = row["gateway"]
    timings = row["stages_ms"]
    wall = row["wall_ns"]
    return {
        "index": row["session_number"],
        "issue_rank": row["issue_rank"],
        "request_hmac": row["request_hmac"],
        "original": {
            "cache_status": row["cache_status"],
            "cache_layer": row.get("cache_layer"),
            "semantic_reason": gateway.get("semantic_reason"),
            "ok": row["quality"]["ok"],
            "oracle_ok": row["quality"]["oracle_ok"],
            "truncated": row["quality"]["truncated"],
            "done": row["quality"]["done"],
            "l3_ms": timings["gateway_phase_cache_semantic_ms"],
            "ttft_ms": timings["client_audited_ttft_ms"],
            "client_issue_unix_ns": wall.get("audited_issue"),
            "client_terminal_unix_ns": wall.get("audited_terminal"),
            "rerank_status": gateway["dependencies"].get("rerank", {}).get("status"),
        },
        "classification": "unknown",
        "reason": "historical_timeline_unavailable",
        "earlier_oracle_correct_completed_origins_same_intent": earlier.get(row["session_number"]),
        "planning_query_recognized": eligible.get(row["session_number"]),
    }


def summarize(rows, semantic, earlier, eligible):
    hits = [row for row in semantic if is_l3(row)]
    misses = [row for row in semantic if not is_l3(row)]
    correct_hits = sum(row["quality"]["oracle_ok"] is True for row in hits)
    low_margin = [row for row in misses if row["gateway"].get("semantic_reason") == "low_margin"]

    def phase_l3(row):
        return row["stages_ms"]["gateway_phase_cache_semantic_ms"]

    def ttft(row):
        return row["stages_ms"]["client_audited_ttft_ms"]

    return {
        "schema": "b216-planning-l3-safe-history-v1",
        "input_sha256": SOURCE_SHA256,
        "observed_b216": {
            "first_pass": len(rows),
            "semantic": len(semantic),
            "correct_l3": correct_hits,
            "incorrect_l3": len(hits) - correct_hits,
            "new_reuse": sum(row["input_kind"] == "new" and row["cache_status"] in {"HIT", "MERGED"}
                             for row in rows),
            "l3_hit_ms": stats(phase_l3(row) for row in hits),
            "l3_miss_ms": stats(phase_l3(row) for row in misses),
            "first_pass_ttft_ms": stats(ttft(row) for row in rows),
            "first_pass_fixed_trajectory_ttft_minus_l3_ms": stats(
                max(0, ttft(row) - phase_l3(row)) for row in rows),
        },
        "historical_opportunity_pool": {
            "observed_low_margin": len(low_margin),
            "labels_sha256": LABELS_SHA256 if earlier else None,
            "observed_low_margin_two_earlier_oracle_correct_completed_origins": (
                sum(earlier[row["session_number"]] >= 2 for row in low_margin) if earlier else None),
            "earlier_cutoff": "audited terminal strictly before audited issue",
            "planning_query_recognized": sum(eligible.values()) if eligible else None,
            "observed_low_margin_parseable_two_earlier_correct_origins": (
                sum(eligible[row["session_number"]] and earlier[row["session_number"]] >= 2
                    for row in low_margin) if eligible else None),
            "reported_low_margin_parseable_two_earlier_correct_origins": 7_159,
            "reported_pool_source": "implementation handoff",
            "pool_row_membership_available": bool(eligible),
        },
        "candidate_proof": {
            "added": 0,
            "retained": 0,
            "degraded": 0,
            "unknown": len(semantic),
            "reasons": {"historical_timeline_unavailable": len(semantic)},
            "target_correct_l3": TARGET,
            "required_net_additional_vs_b216": TARGET - correct_hits,
        },
        "unavailable_in_safe_source": MISSING,
    }


def export(source, output, labels, main_path, bridge):
    rows = load(source)
    semantic = [row for row in rows if row["input_kind"] == "semantic"]
    earlier = earlier_completed_origins(rows, labels) if labels else {}
    eligible = planning_eligibility(semantic, labels, main_path, bridge) if bridge else {}
    result = summarize(rows, semantic, earlier, eligible)
    if bridge:
        result["planning_contract"] = {
            "policy_sha256": POLICY_SHA256,
            "workload_sha256": sha(main_path),
            "bridge_sha256": sha(bridge),
        }
    output.mkdir(parents=True, exist_ok=False)
    ledger = output / "requests.safe.jsonl.gz"
    with ledger.open("xb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as stream:
        for row in sorted(semantic, key=lambda row: row["session_number"]):
            item = json.dumps(evidence_row(row, earlier, eligible), separators=(",", ":"))
            stream.write(item.encode("utf-8") + b"\n")
    result["ledger_sha256"] = sha(ledger)
    (output / "summary.safe.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--labels", type=Path, help="Sealed main.labels.jsonl for prior-origin counts")
    parser.add_argument("--main", type=Path, help="Sealed main.jsonl for actual planningQuery checks")
    parser.add_argument("--planning-bridge", type=Path, help="Native bridge from planning_l3_replay.py build")
    parser.add_argument("--output-dir", required=True, type=Path)
    args = parser.parse_args()
    if (args.main or args.planning_bridge) and not (args.labels and args.main and args.planning_bridge):
        parser.error("--labels, --main and --planning-bridge are required together for planning checks")
    print(json.dumps(export(args.source, args.output_dir, args.labels, args.main, args.planning_bridge), indent=2))


if __name__ == "__main__":
    main()
