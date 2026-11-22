"""Reconcile the intact host records from the original, lossy TS1 capture."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys


PROJECT = Path(__file__).resolve().parents[1]
ARCHIVE = PROJECT / "results/c64-reranker-four-ts1"
sys.path[:0] = [str(path) for path in (ARCHIVE, PROJECT / "candidate/reranker-cupti", PROJECT / "runner")]

import four_timestamp_report as ts


def replay():
    case = ARCHIVE / "latency-loop-ts1-capture"
    scope_bytes = (case / "scope.json").read_bytes()
    scope = json.loads(scope_bytes, object_pairs_hook=ts._unique_object)
    http = ts.summarize_http(case, scope["gateway_sha256"])
    starts, rows, _, log_hash = ts._timing_rows(case / "gateway.log")
    before, after, _ = ts._cut_window(case)
    if not ts.gateway_bound(scope, case, http, starts, before, after, log_hash):
        raise ValueError("The original HTTP attempt population is unbound")
    server, server_errors, server_hash, _ = ts.read_ledger(ARCHIVE / "ts1-server.jsonl", ts.SERVER_EVENTS, ts.CAP_SERVER)
    cuda, cuda_errors, cuda_hash, _ = ts.read_ledger(ARCHIVE / "ts1-cupti.jsonl", ts.CUPTI_EVENTS, ts.CAP_CUPTI)
    server_footer, cuda_footer = ts.one(server["end"]), ts.one(cuda["end"])
    if (server_errors or cuda_errors or not ts.owned(ts.one(server["start"]), scope, "scope")
            or not ts.owned(ts.one(cuda["start"]), scope, "run_token")
            or server_footer["pid"] != scope["server_pid"] or server_footer["scope"] != scope["run_token"]
            or server_footer["rejected_headers"] != 0 or server_footer["error"] or server_footer["truncated"]
            or cuda_footer["truncated"] or cuda_footer["clock_step"] or cuda_footer["ts1_invalid"] != 0
            or cuda_footer["ts1_batch_count"] != len(cuda["ts1_batch"])
            or cuda_footer["ts1_api_count"] != len(cuda["ts1_api"])):
        raise ValueError("The independent host event envelope is unproved")
    requests, tasks, batches, by_task, unpaired = ts.server_index(server, scope, server_errors)
    if server_errors or unpaired:
        raise ValueError("The retained server task and batch joins are ambiguous")
    wrappers = {row["batch_id"]: row for row in cuda["ts1_batch"]}
    missing = [row for batch, row in wrappers.items() if batch not in batches]
    if (len(wrappers) != len(cuda["ts1_batch"]) or not batches.keys() <= wrappers.keys()
            or len(missing) != server_footer["dropped"]
            or any(row["end_ns"] <= row["start_ns"] for row in missing)):
        raise ValueError("The lost server batches cannot be enumerated by the separate host wrappers")
    # The CUDA collector lost device records. Keep only its synchronous host callback ledger.
    cuda["kernel"] = []
    split, exclusions = ts.cuda_index(cuda, batches, scope)
    expected = http["expected_actual_attempts"]
    selected = [row for row in rows if row["lane"] in ts.LANES
                and before[1][row["lane"]] < row["ordinal"] <= after[1][row["lane"]]]
    if expected != len(selected) or len({ts.attempt_key(row) for row in selected}) != len(selected):
        raise ValueError("The HTTP attempt keys differ from the original cuts")
    samples = []
    for row in selected:
        joined = ts.reconcile_attempt(row, scope, requests, tasks, batches, by_task, split)
        sample = {key: joined[key] for key in ("lane", "ordinal", "http_elapsed_ns")}
        if "body_to_enqueue_ns" in joined:
            sample["body_to_enqueue_ns"] = joined["body_to_enqueue_ns"]
        if "batch_start_ns" in joined and not any(
                prior["start_ns"] < joined["batch_start_ns"] and joined["enqueue_ns"] <= prior["end_ns"]
                for prior in missing):
            sample["enqueue_to_first_batch_ns"] = joined["enqueue_to_first_batch_ns"]
        blockers = [task["blocking_batch"] for task in joined.get("tasks", [])
                    if "blocking_batch" in task and task["blocking_batch"]["batch_id"] in split]
        if blockers:
            blocker = max(blockers, key=lambda item: item["lower_bound_ns"])
            sample["blocker"] = blocker | {
                "tokens": batches[blocker["batch_id"]]["tokens"],
                "host_elapsed": split[blocker["batch_id"]],
            }
        samples.append(sample)
    supported = [row for row in samples if "blocker" in row]
    return {
        "schema": "routecache.reranker-ts1.host-subset.v1", "formal_acceptance": False,
        "source_sha256": {"server": server_hash, "cupti": cuda_hash, "scope": sha256(scope_bytes).hexdigest(),
                          "gateway_log": log_hash},
        "http": http["http_ms_observed"], "server_dropped_batches": len(missing),
        "cupti_dropped_records": cuda_footer["dropped"], "device_timeline_eligible": False,
        "stages_ms": {key: ts.describe([row[key] / 1e6 for row in samples if key in row], expected)
                      for key in ("body_to_enqueue_ns", "enqueue_to_first_batch_ns")},
        "cpu_batch_exclusions": exclusions, "requests_with_blocker_host_split": len(supported),
        "slowest_supported_blocker": max(supported, key=lambda item: item["http_elapsed_ns"], default=None),
        "requests": samples,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = json.dumps(replay(), indent=2, allow_nan=False) + "\n"
    if args.output is None:
        print(result, end="")
    else:
        with args.output.open("x", encoding="utf-8") as out:
            out.write(result)


if __name__ == "__main__":
    main()
