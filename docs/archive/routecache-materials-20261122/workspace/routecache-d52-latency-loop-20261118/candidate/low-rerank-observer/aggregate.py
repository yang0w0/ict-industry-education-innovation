"""Read one completed G window in place and emit aggregate numbers only."""

import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import sys


PARENT = "1e19dc4af4e0388954774ac5315c7b7d2495b2608e02c77a2d75683dc07fe8c0"
MEASUREMENT = "b2161d2b7c437c69413eb4da6df449ba38d502662971b6c2859beedc1e5ecea8"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    checksum = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            checksum.update(block)
    return checksum.hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def number(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def distribution(values):
    observed = sorted(v for v in values if number(v))
    n = len(observed)

    def percentile(q):
        if not n:
            return None
        i = (n - 1) * q
        lo = int(i)
        return observed[lo] + (observed[min(lo + 1, n - 1)] - observed[lo]) * (i - lo)

    return {"observed": n, "missing": len(values) - n,
            "mean": sum(observed) / n if n else None, "p50": percentile(.5), "p99": percentile(.99)}


def counts(values, allowed):
    seen = Counter(value for value in values if value in allowed)
    return {**{value: seen[value] for value in allowed}, "unknown": len(values) - sum(seen.values())}


def flags(values):
    yes, no = sum(v is True for v in values), sum(v is False for v in values)
    return {"yes": yes, "no": no, "unknown": len(values) - yes - no}


def margin(rows, reason):
    selected = [obs.get("margin_conflict") for _, event, obs in rows if event.get(reason) == "low_margin"]
    observed = [item for item in selected if isinstance(item, dict)]
    paired = [item for item in observed if isinstance(item.get("pair"), dict)]
    support = Counter()
    complete = []
    side_fields = ("origin_proof", "same_context", "current_list_proof", "absolute_pass", "completed", "target_match", "answer_guard_pass")
    for item in paired:
        top, rival = item.get("top") or {}, item.get("competitor") or {}
        ranks = [side.get("list_support_rank") for side in (top, rival)]
        if all(type(rank) is int and rank >= 0 for rank in ranks) and sum(rank > 0 for rank in ranks) == item["pair"].get("list_supported_sides"):
            support[(ranks[0] > 0, ranks[1] > 0)] += 1
        if top.get("completed") is True and rival.get("completed") is True:
            complete.append(item["pair"])
    return {"requests": len(selected), "missing": len(selected) - len(observed),
            "observed_without_competitor": sum(item.get("competitor") is None for item in observed),
            "observed_competitor_without_pair": sum(item.get("competitor") is not None and not isinstance(item.get("pair"), dict) for item in observed),
            "paired": len(paired), "both_supported": support[True, True], "top_only": support[True, False],
            "competitor_only": support[False, True], "neither_supported": support[False, False],
            "pair_support_missing_or_inconsistent": len(paired) - sum(support.values()),
            "query_origin_proof": flags([item.get("query_origin_proof") for item in observed]),
            "ranked_count": distribution([item.get("ranked_count") for item in observed]),
            "top": {key: flags([(item.get("top") or {}).get(key) for item in observed]) for key in side_fields},
            "competitor": {key: flags([(item.get("competitor") or {}).get(key) for item in paired]) for key in side_fields},
            "both_completed": len(complete),
            "same_completed_text": flags([item.get("same_completed_text") for item in complete]),
            "same_completed_model": flags([item.get("same_completed_model") for item in complete])}


def cohort(rows):
    rerank = [obs.get("rerank") or {} for _, _, obs in rows]
    children = [obs.get("speculative_rerank") or {} for _, _, obs in rows]
    parent_spec = [i for i, item in enumerate(rerank) if item.get("mode") == "speculative"]
    received = [item for item in children if item.get("received") is True]
    workers = [item.get("worker") or {} for item in received]
    pools = [item.get("pool") or {} for item in received]
    return {
        "requests": len(rows), "successful": sum(row["ok"] for row, _, _ in rows),
        "failed": sum(not row["ok"] for row, _, _ in rows),
        "missing_gateway": sum(not event for _, event, _ in rows),
        "missing_semantic_observation": sum(not obs for _, _, obs in rows),
        "ttft_ms": distribution([row.get("ttft_ms") for row, _, _ in rows]),
        "parent_speculative": len(parent_spec),
        "parent_speculative_status": counts([rerank[i].get("status") for i in parent_spec], ("completed", "failed", "deadline", "canceled")),
        "parent_speculative_caller_ns": distribution([rerank[i].get("caller_ns") for i in parent_spec]),
        "parent_speculative_child_received": sum(children[i].get("received") is True for i in parent_spec),
        "parent_speculative_child_not_received": sum(children[i].get("received") is False for i in parent_spec),
        "parent_speculative_child_field_missing": sum(type(children[i].get("received")) is not bool for i in parent_spec),
        "child_received": len(received),
        "child_received_parent_not_speculative": sum(child.get("received") is True and rank.get("mode") != "speculative" for child, rank in zip(children, rerank)),
        "child_not_received": sum(item.get("received") is False for item in children),
        "worker_mode": counts([item.get("mode") for item in workers], ("new", "direct", "join", "memo")),
        "worker_status": counts([item.get("status") for item in workers], ("completed", "failed", "deadline", "canceled")),
        "worker_gate": counts([item.get("gate") for item in workers], ("acquired", "busy_unclassified", "not_required", "deadline", "canceled", "error", "pool_full", "priority_race", "priority_busy", "acquire_timeout")),
        "new_rpc": flags([item.get("new_rpc") for item in received]),
        "underlying_rpc_started": flags([item.get("rpc_started") for item in workers]),
        "underlying_rpc_done": flags([item.get("rpc_done") for item in workers]),
        "candidates": distribution([item.get("candidates") for item in received]),
        "worker_elapsed_ns": distribution([item.get("worker_elapsed_ns") for item in received]),
        "worker_ns": {key: distribution([item.get(key) for item in workers]) for key in ("gate_wait_ns", "shared_wait_ns", "work_ns", "http_head_ns", "http_header_ns", "http_body_ns")},
        "pool": {key: distribution([item.get(key) for item in pools]) for key in ("used", "limit", "continuations")},
        "pool_headroom": distribution([item["limit"] - item["used"] if number(item.get("limit")) and number(item.get("used")) else None for item in pools]),
        "low_margin": margin(rows, "semantic_reason"),
        "abandoned_low_margin": margin(rows, "request_execution_abandoned_lookup_reason"),
    }


def aggregate(folder, receipt, parent_binary, candidate_binary):
    manifest, analysis = (read(folder / name) for name in ("manifest.json", "analysis.json"))
    concurrency = manifest.get("concurrency")
    require(manifest.get("role") == analysis.get("role") == "G" and concurrency == analysis.get("concurrency") and concurrency in (32, 64), "Expected one C32 or C64 G window.")
    native = read(folder / "native-result.json")
    require(type(native.get("returncode")) is int and "error" in native and isinstance(native.get("cleanup_alive"), list), "Native window receipt is incomplete.")
    require(receipt.get("status") == "PASS_LOCAL" and receipt.get("measurement_parent_sha256") == MEASUREMENT and receipt.get("parent_sha256") == receipt.get("parent_rebuilt_sha256") == PARENT == digest(parent_binary), "Parent hash mismatch.")
    sha = digest(candidate_binary)
    require(receipt.get("binary_sha256") == receipt.get("binary_rebuilt_sha256") == manifest.get("gateway_sha256") == sha and sha not in (PARENT, MEASUREMENT), "Candidate or window hash mismatch.")

    with (folder / "requests-audited.jsonl").open(encoding="utf-8") as stream:
        clients = [json.loads(line) for line in stream if line.strip()]
    totals = analysis["counts"]
    require(clients and all(type(row.get("ok")) is bool for row in clients), "Missing audited client rows or success flags.")
    successful = sum(row["ok"] for row in clients)
    require((len(clients), successful, len(clients) - successful) == (totals.get("requests"), totals.get("successful"), totals.get("failed")), "Client counts disagree with window analysis.")
    client_keys, response_ids = set(), set()
    for row in clients:
        key = row.get("client_request_id") or row.get("session_num")
        require(key is not None and key not in client_keys, "Missing or duplicate audited client identity.")
        client_keys.add(key)
        rid = row.get("request_id")
        if rid:
            require(rid not in response_ids, "Duplicate audited gateway identity.")
            response_ids.add(rid)

    gateway, unreadable, unjoined = {}, 0, 0
    with (folder / "gateway.log").open(encoding="utf-8", errors="replace") as stream:
        for line in stream:
            if not line.strip():
                continue
            try:
                event = json.loads(line)
            except ValueError:
                unreadable += 1
                continue
            if not isinstance(event, dict) or event.get("msg") != "request":
                continue
            rid = event.get("request_id")
            if rid not in response_ids:
                unjoined += 1
                continue
            require(rid not in gateway, "Duplicate matching gateway request log.")
            gateway[rid] = event

    rows = []
    for row in clients:
        event = gateway.get(row.get("request_id"), {})
        rows.append((row, event, event.get("semantic_observation") or {}))
    valid = [row for row in rows if row[0]["ok"] and number(row[0].get("ttft_ms"))]
    slow = sorted(valid, key=lambda row: (-row[0]["ttft_ms"], row[0].get("start_ns") or 0))[:(len(valid) + 99) // 100]
    return {"concurrency": concurrency, "verified_hashes": 2, "window_gateway_hash_matches": 1,
            "native_returncode": native["returncode"], "native_reported_error": int(native["error"] is not None),
            "native_cleanup_alive": len(native["cleanup_alive"]),
            "gateway_joined": len(gateway), "gateway_unjoined_log_rows": unjoined,
            "gateway_unparsed_lines": unreadable, "client_missing_response_id": len(clients) - len(response_ids),
            "slow_1pct_eligible": len(valid), "successful_missing_ttft": successful - len(valid),
            "overall": cohort(rows), "slow_1pct": cohort(slow),
            "failed": cohort([row for row in rows if not row[0]["ok"]])}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("window", type=Path)
    parser.add_argument("margin_parent_binary", type=Path)
    parser.add_argument("candidate_binary", type=Path)
    parser.add_argument("--receipt", type=Path, default=Path(__file__).with_name("receipt.json"))
    args = parser.parse_args()
    try:
        result = aggregate(args.window, read(args.receipt), args.margin_parent_binary, args.candidate_binary)
    except json.JSONDecodeError:
        sys.exit("Invalid JSON input.")
    except OSError:
        sys.exit("Unable to read required window, receipt or binary input.")
    except ValueError as error:
        sys.exit(str(error))
    except (AttributeError, KeyError, TypeError):
        sys.exit("Unexpected window or receipt schema.")
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
