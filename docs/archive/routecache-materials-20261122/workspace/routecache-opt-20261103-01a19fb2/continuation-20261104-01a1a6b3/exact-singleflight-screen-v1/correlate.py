"""Bounded B24 complete-key / existing Join / interval / Do correlation, no services."""
import collections
import csv
import gzip
import hashlib
import json
import pathlib

OUT = pathlib.Path(__file__).resolve().parent
ROOT = OUT.parent
BATCH = ROOT.parent / "t-01a1a6b3/b2/batches/c064-gateway"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    rebuild = json.loads((OUT / "key-rebuild/RESULT.json").read_text(encoding="utf-8"))
    for path, digest in rebuild["input_sha256"].items():
        assert sha(pathlib.Path(path)) == digest, path
    for name, digest in rebuild["outputs_sha256"].items():
        assert sha(OUT / "key-rebuild" / name) == digest, name
    for value in rebuild["owner_copies"].values():
        assert value["source_sha256"] == value["copy_sha256"] == value["sealed_commit_blob_sha256"]
    groups = [json.loads(line) for line in (ROOT / "b24-group-analysis/requests.jsonl").read_text(encoding="utf-8").splitlines()]
    business = {x["request_id"]: x for x in groups}
    keys = {x["request_id"]: x for x in map(json.loads, (OUT / "key-rebuild/keys.jsonl").read_text(encoding="utf-8").splitlines())}
    assert len(groups) == len(business) == len(keys) == 1990 and set(keys) == set(business)
    assert all(x["cacheable"] and x["original_body_equals_dataset"] for x in keys.values())
    access = {}
    with gzip.open(BATCH / "native/gateway.stdout.log.gz", "rt", encoding="utf-8") as source:
        for line_number, line in enumerate(source, 1):
            try:
                row = json.loads(line)
            except ValueError:
                continue
            rid = row.get("request_id")
            if row.get("msg") == "request" and rid in business:
                assert rid not in access
                access[rid] = (line_number, row)
    assert set(access) == set(business)
    output = []
    states = collections.Counter()
    full_key_groups = collections.defaultdict(list)
    for rid, item in business.items():
        line_number, row = access[rid]
        key = keys[rid]
        assert key["session_id"] == item["session_id"] and line_number == item["source_access_line"]
        assert row["semantic_overlap_do_calls"] == item["Do_calls"]
        assert row["cache_status"] == item["cache_status"] and row["cache_role"] == "leader"
        g = row["gateway_observation"]
        entered, ended = row["handler_enter_unix_ns"], g["handler_finalize"]["unix_ns"]
        assert 0 < entered <= g["response_terminal"]["unix_ns"] <= ended
        assert row["cache_delivery_mode"] == "complete_replay"
        attempts = g.get("attempts", [])
        assert len(attempts) == item["Do_calls"]
        do_started = attempts[0]["adapter_dispatch"]["unix_ns"] if attempts else None
        released = None
        if attempts:
            origin = do_started - attempts[0]["adapter_dispatch"]["elapsed_ns"]
            released = origin + row["semantic_overlap_work_released_elapsed_ns"]
            assert entered <= do_started <= released <= ended
        assert row.get("cache_join_enter_unix_ns") is None and row.get("cache_join_wake_unix_ns") is None
        result = dict(request_id=rid, session_id=item["session_id"], cohort=item["cohort"],
            reconstructed_full_key=key["full_key"], key_context_sha256=key["key_context_sha256"],
            policy_allowed=key["cacheable"], source_access_line=line_number,
            request_enter_unix_ns=entered, request_finalize_unix_ns=ended,
            adapter_Do_unix_ns=do_started, local_work_release_unix_ns=released,
            actual_cache_role=row["cache_role"], cache_status=row["cache_status"],
            cache_outcome=row["cache_outcome"], delivery_mode=row["cache_delivery_mode"],
            actual_Do_calls=item["Do_calls"], cache_join_enter_unix_ns=None, cache_join_wake_unix_ns=None,
            leader_wait_ns=None, leader_wait_reason="no safe equal-full-key peer",
            native_TTFT_ms=item["native_ttft_ms"],
            native_delivery_TPOT_ms_per_Mock_unit=item["native_delivery_tpot_ms_per_Mock_unit"])
        full_key_groups[key["full_key"]].append(result)
        states[(item["cohort"], row["cache_status"], row["cache_outcome"], row["cache_role"], item["Do_calls"])] += 1
        output.append(result)
    # Nonunique keys require flight-level investigation; request envelopes alone cannot prove Join overlap.
    assert len(full_key_groups) == 1990 and all(len(v) == 1 for v in full_key_groups.values())
    assert sum(x["actual_Do_calls"] for x in output) == 1530
    assert all(sha(pathlib.Path(p)) == h for p, h in rebuild["input_sha256"].items())
    with (OUT / "requests.csv").open("x", encoding="utf-8-sig", newline="") as target:
        writer = csv.DictWriter(target, fieldnames=list(output[0]))
        writer.writeheader()
        writer.writerows(output)
    result = {
        "schema": "B24_complete_key_existing_singleflight_bounded_screen_v1",
        "decision": "CLOSED_NO_SAFE_EQUAL_KEY_OVERLAP_NO_NEW_IMPLEMENTATION_OR_LOAD",
        "population": {"business_requests": 1990, "NEW": 995, "REPEAT": 995, "Do1": 1530, "Do0": 460},
        "complete_key_evidence": {"kind": "reconstructed owner full Key.String, not directly logged", "unique": 1990,
            "owner_calls": rebuild["owner_result"]["owner_calls"], "body_evidence": rebuild["body_evidence"],
            "contexts": rebuild["owner_result"]["contexts"], "all_body_equal_dataset": True,
            "scope": "Tenant, public model, model revision, all normalized messages/context, generation parameters and namespace extras remain in the original owner key. No REPEAT label, semantic similarity or prompt-only digest selects a peer."},
        "safety": {"owner_policy_allowed": 1990, "policy_bypass_only": 0,
            "active_version_and_bypass_evidence": rebuild["owner_result"]["active_version_gate"],
            "response_reuse_note": "No pair reaches a reuse decision. Existing cache policy, output reconstruction and storage gates remain; no new reuse allowance or semantic merge."},
        "classification": {"cacheable_requests_with_no_equal_full_key_peer": 1990, "policy_ineligible": 0,
            "same_full_key_requests_without_time_overlap": 0, "safe_equal_key_overlapping_requests": 0,
            "already_merged_requests": 0, "uncovered_duplicate_Do_requests": 0,
            "observed_semantic_STORED_HIT_Do0_separate_from_merge": 460},
        "Join_Do_states": [{"cohort": k[0], "cache_status": k[1], "cache_outcome": k[2], "cache_role": k[3], "Do_calls": k[4], "requests": v} for k, v in sorted(states.items())],
        "interval_evidence": {"request_envelopes_observed": 1990, "local_Do_intervals_observed": 1530,
            "same_gateway_clock": True, "request_envelope": "actual handler_enter to handler_finalize; outer envelope, not exact flight ownership",
            "Do_interval": "actual adapter_dispatch to reconstructed local work release; not remote physical lifetime",
            "exact_leader_Join_start_unknown": 1990, "waiter_Join_intervals_observed": 0,
            "same_full_key_pair_candidates": 0, "reason_timing_uncertainty_does_not_change_zero": "No two complete keys match even before time filtering. Unknown exact Join boundaries cannot create an equal-key peer."},
        "bounded_value": {"safe_mergeable_requests": 0, "theoretical_reducible_Do_calls": 0,
            "leader_wait_selected_requests": 0, "leader_wait_mean_ms": None, "leader_wait_P99_ms": None,
            "leader_wait_reason": "Empty eligible/follower population; mean/P99 are not applicable, never zero-filled.",
            "complete_replay_cost": "A genuine follower waits for leader completion before visible replay; full wait must enter its TTFT. All1990 complete_replay tags here have leader role, no MERGE_WAITER; the tag does not imply zero wait or faster NEW generation.",
            "actual_backend_net_benefit_measured": False, "actual_backend_net_benefit": None,
            "performance_claim": "None. Zero theoretical exact-key opportunity is not a new end-to-end score."},
        "next_action": "Close exact-key duplicate-origin branch. Existing SingleFlight is present; no equal-key peer is observed. No second merger, production fix, predictor tuning or native run. Phase-separated backend admission remains only that distinct direction's external dependency.",
        "preservation": {"new_load_seconds": 0, "charged_seconds": 41262, "protected_hold_seconds": 14640, "MC_touched": False, "frozen_Mock_changed": False, "production_changes": 0},
        "validation": {"owner_rebuild_test": "PASS", "request_Join_Do_correlation": "PASS", "input_hashes_unchanged": True,
            "key_receipt_sha256": sha(OUT / "key-rebuild/RESULT.json"), "keys_sha256": sha(OUT / "key-rebuild/keys.jsonl"),
            "requests_sha256": sha(OUT / "requests.csv"), "script_sha256": sha(pathlib.Path(__file__))}
    }
    with (OUT / "RESULT.json").open("x", encoding="utf-8") as target:
        target.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"status": result["decision"], "complete_keys_unique": 1990, "safe_overlap": 0, "reducible_Do": 0, "MERGE_WAITER": 0, "requests_correlated": len(output), "new_load_seconds": 0}))


if __name__ == "__main__":
    main()
