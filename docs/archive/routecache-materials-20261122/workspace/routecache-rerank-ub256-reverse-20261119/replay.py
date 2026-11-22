"""Check two archived gateway windows and recompute the ub256/ub512 comparison."""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import statistics
import tarfile


def percentile(values, p):
    ordered = sorted(values)
    if not ordered:
        return None
    return ordered[math.ceil(len(ordered) * p / 100) - 1]


def validated_arm(summary, rows, attempts):
    sessions = {row["session_id"]: row for row in rows}
    if len(sessions) != len(rows) or len(rows) != summary["n"]:
        raise ValueError("duplicate session ID or inconsistent request count")
    statuses = Counter(event["status"] for event in attempts)
    ordinals = [event["ordinal"] for event in attempts]
    if statuses != summary["rpc_statuses"] or len(set(ordinals)) != len(ordinals):
        raise ValueError("RPC status counts or ordinals disagree with the receipt")
    elapsed = [event["elapsed_ns"] / 1e6 for event in attempts]
    complete = [event["elapsed_ns"] / 1e6 for event in attempts if event["status"] == "completed"]
    if len(complete) != summary["completed_http_ms"]["n"]:
        raise ValueError("completed RPC count disagrees with the receipt")
    for p in (95, 99):
        if percentile(complete, p) != summary["completed_http_ms"].get(f"p{p}"):
            raise ValueError("completed RPC quantile disagrees with the receipt")
    successful = sum(row["success"] for row in rows)
    correct = sum(row["success"] and row["exact_integer"] for row in rows)
    new_reuse = sum(row["cohort"] == "NEW" and row["cached"] for row in rows)
    if (len(rows) - successful, correct, new_reuse) != (
        summary["failures"], summary["correct"], summary["new_reuse"]
    ):
        raise ValueError("quality counts disagree with the receipt")
    return sessions, {
        "batch": summary["configuration"]["n_batch"],
        "ubatch": summary["configuration"]["n_ubatch"],
        "requests": len(rows),
        "successful": successful,
        "exact_correct": correct,
        "new_false_reuse": new_reuse,
        "l3_timeouts": summary["timeouts"],
        "throughput_with_drain_req_s": summary["rps"],
        "throughput_source": "AIPerf native request_throughput",
        "native_duration_s": summary.get("native_duration_s"),
        "rpc_attempts": len(attempts),
        "rpc_statuses": dict(statuses),
        "completed_rpc_p95_ms": percentile(complete, 95),
        "completed_rpc_p99_ms": percentile(complete, 99),
        "all_attempt_terminal_p99_ms": percentile(elapsed, 99),
    }


def paired_metrics(ub512, ub256):
    baseline, candidate = (arm[0] for arm in (ub512, ub256))
    shared = baseline.keys() & candidate.keys()
    if not shared or any(
        (baseline[key]["sequence"], baseline[key]["cohort"]) !=
        (candidate[key]["sequence"], candidate[key]["cohort"])
        for key in shared
    ):
        raise ValueError("common labels do not identify the same frozen inputs")
    successful = [(baseline[key], candidate[key]) for key in shared
                  if baseline[key]["success"] and candidate[key]["success"]]
    timed = [pair for pair in successful if all(row["ttft_ms"] is not None for row in pair)]
    l3 = [pair for pair in successful if all(row["semantic_timing"]["l3_ms"] is not None for row in pair)]
    origin = [pair for pair in successful
              if all(row["origin"] and row["tpot_ms"] is not None for row in pair)]
    if not (timed and l3 and origin):
        raise ValueError("missing common timing or common origin samples")
    return {
        "metric_order": ["ub512", "ub256"],
        "common_successful_inputs": len(successful),
        "common_ttft_inputs": len(timed),
        "common_l3_inputs": len(l3),
        "common_origin_inputs": len(origin),
        "ttft_p99_ms": [percentile((pair[i]["ttft_ms"] for pair in timed), 99) for i in (0, 1)],
        "l3_p99_ms": [percentile((pair[i]["semantic_timing"]["l3_ms"] for pair in l3), 99) for i in (0, 1)],
        "common_origin_tpot_mean_ms": [statistics.fmean(pair[i]["tpot_ms"] for pair in origin) for i in (0, 1)],
    }


def verify_proofs(ub512, ub256):
    def context(info, setting):
        kind = info["preflight_context"]
        expected = {"n_ctx": 4096, "n_ctx_seq": 256, "n_ctx_slot": 256, "n_slots": 16,
                    "n_batch": setting, "n_ubatch": setting}
        if kind != expected or any(info["running_context"].get(k) != expected[k]
                                   for k in ("n_slots", "n_ctx_slot", "n_ubatch")):
            raise ValueError(f"unexpected startup context at ub{setting}")
        argv = info["argv"].copy()
        model = argv.index("-m") + 1
        argv[model] = Path(argv[model]).name
        if argv[-2:] != ["-ub", str(setting)]:
            raise ValueError("missing expected explicit -ub argument")
        return argv[:-1]

    if (ub512["physical_device"] != ub256["physical_device"] or
        context(ub512, 512) != context(ub256, 256)):
        raise ValueError("only the ubatch argument should change")


def read_evidence(archive_path, setting):
    with archive_path.open("rb") as data:
        archive_sha = hashlib.file_digest(data, "sha256").hexdigest()
    with tarfile.open(archive_path, "r:gz") as archive:
        folder = f"ub{setting}/G/"
        summary = json.load(archive.extractfile(folder + "summary.json"))
        arm = validated_arm(
            summary,
            list(map(json.loads, archive.extractfile(folder + "requests-analysis.jsonl"))),
            list(map(json.loads, archive.extractfile(folder + "rpc-lookup.jsonl"))),
        )
        proof = json.load(archive.extractfile(folder + "reranker-slot-proof.json"))
        receipt = json.load(archive.extractfile(folder + "receipt.json"))
        campaign = json.load(archive.extractfile("comparison.json"))
        assets = {"source": campaign["assets"],
                  "cuda_binary_sha256": summary["cuda"]["binary_sha256"],
                  "reranker_model_sha256": summary["cuda"]["model_sha256"]}
        before = json.load(archive.extractfile("engines-before.json"))
        after = json.load(archive.extractfile("engines-after.json"))
    args = receipt["command"]
    if (args[args.index("--concurrency") + 1] != "64" or
        args[args.index("--benchmark-duration") + 1] != "60" or
        [args[i + 1] for i, arg in enumerate(args) if arg == "--url"] != ["http://127.0.0.1:19490"]):
        raise ValueError("expected a 60-second gateway-only C64 receipt")
    if before != after or len(before) != 4 or any(row["effective_budget"] != 2048 for row in before):
        raise ValueError("vLLM process or budget mismatch")
    return arm, proof, before, assets, archive_sha, campaign["order"]


def replay(ub512_path, ub256_path):
    a, pa, ea, xa, sa, oa = read_evidence(ub512_path, 512)
    b, pb, eb, xb, sb, ob = read_evidence(ub256_path, 256)
    same_archive = ub512_path.resolve() == ub256_path.resolve()
    if same_archive and (oa != [256, 512] or ob != [256, 512]):
        raise ValueError("expected a recorded ub256 followed by ub512 reverse pair")
    verify_proofs(pa, pb)
    if xa != xb or ea != eb:
        raise ValueError("frozen assets or running vLLM replicas differ between windows")
    paired = paired_metrics(a, b)
    ttft512, ttft256 = paired["ttft_p99_ms"]
    tpot512, tpot256 = paired["common_origin_tpot_mean_ms"]
    return {
        "scope": "reverse_pair" if same_archive else "historical_independent_windows",
        "same_assets_and_vllm_processes": True,
        "source_sha256": {"ub512": sa, "ub256": sb},
        "arms": {"ub512": a[1], "ub256": b[1]},
        "paired": paired,
        "ub256_change_vs_ub512_pct": {
            "ttft_p99": 100 * (ttft256 / ttft512 - 1),
            "common_origin_tpot_mean": 100 * (tpot256 / tpot512 - 1),
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ub512", required=True, type=Path)
    parser.add_argument("--ub256", required=True, type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    contents = json.dumps(replay(args.ub512, args.ub256), ensure_ascii=False, indent=2) + "\n"
    if args.output:
        with args.output.open("x", encoding="utf-8", newline="\n") as output:
            output.write(contents)
    print(contents, end="")
