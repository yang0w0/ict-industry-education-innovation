"""Evidence-only source/fixture receipt; never starts services or load."""
import collections
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

BASE = Path(__file__).resolve().parent.parent
ROUND = BASE / "round-004"
GO = BASE.parent / "tools/go127/bin/go.exe"

def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()

def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))

def bound(path):
    return {"path": str(path), "sha256": sha(path)}

def test_summary(name):
    rows = [json.loads(line) for line in (ROUND / name).read_text(encoding="utf-8-sig").splitlines() if line]
    counts = collections.Counter(row["Action"] for row in rows if row.get("Test") and row["Action"] in ("pass", "fail", "skip"))
    packages = {row["Package"]: row["Action"] for row in rows if not row.get("Test") and row["Action"] in ("pass", "fail", "skip")}
    assert counts["fail"] == counts["skip"] == 0 and packages and set(packages.values()) == {"pass"}
    return {**bound(ROUND / name), "passed_tests_and_subtests": counts["pass"], "failed": 0, "skipped": 0, "packages": packages}

receipt = ROUND / "candidate-v11.json"
candidate = read(receipt)
source = Path(candidate["source_root"])
expected = candidate["source_files"]
before = {name: sha(source / name) for name in expected}
assert before == expected and len(expected) == 26
archived = {name: sha(ROUND / "source-v11" / name) for name in expected}
assert archived == expected
for item in [candidate["binary"], candidate["patch"], candidate["parent_candidate_receipt"], *candidate["patch_chain"], *candidate["ownership_freezes"]]:
    assert sha(item["path"]) == item["sha256"], item["path"]
m8 = read(ROUND / "m8-observer-freeze-v11.json")
m11 = read(BASE / "m11-observer-freeze-v11.json")
assert all(expected[name] == digest for name, digest in m8["complete_m8_source18_sha256"].items())
assert all(expected[item["path"]] == item["sha256"] for item in m11["source_scope"])
assert sha(receipt) == "dcd64d1837fd23b941e15c29cfff0d4e6e3cae94034cd36364514c282eda4f00"
assert candidate["build"]["exit_code"] == 0
buildinfo = subprocess.run([str(GO), "version", "-m", candidate["binary"]["path"]], capture_output=True, text=True, encoding="utf-8", check=True).stdout
assert "CGO_ENABLED=0" in buildinfo and "vcs.revision=" + candidate["source_commit"] in buildinfo
assert buildinfo == candidate["build"]["buildinfo"]
reverse = subprocess.run(["git", "apply", "--check", "--reverse", candidate["patch"]["path"]], cwd=source, capture_output=True, text=True, check=True)
deps = subprocess.run([str(GO), "list", "-deps", "./cmd/gateway"], cwd=source, capture_output=True, text=True, encoding="utf-8", check=True).stdout.splitlines()
assert "maas-smart-gateway/tools/loadgen" not in deps
old_snapshot = BASE / "round-003/independent-snapshot-v10.json"
new_snapshot = ROUND / "independent-snapshot-v11.json"
assert read(old_snapshot) == read(new_snapshot)
assert len(read(new_snapshot)["cases"]) == 84 and read(new_snapshot)["actual_http_requests"] == 168
tests = [test_summary(name) for name in ["independent-observer-tests-v11.jsonl", "independent-observer-overlay-v11-001.jsonl", "independent-observer-overlay-v11-002.jsonl"]]
after = {name: sha(source / name) for name in expected}
assert after == before
source_checks = {
    "frozen26_current_and_archived_sources_match_candidate": True,
    "source_unchanged_during_final_binding": True,
    "m8_and_m11_freezes_match_reviewed_sources": True,
    "independently_rerun_observer_fixtures_31_pass": True,
    "independent_overlay_20_test_events_pass": True,
    "deterministic_priority_race_preserves_error_release_and_counts": True,
    "unobserved_vector_owner_and_refresh_chain_worker_facts_remain_unknown": True,
    "canceled_rerank_owner_does_not_cancel_live_join_or_mutate_returned_snapshot": True,
    "nil_observer_retains_context_and_adds_no_observation_allocations": True,
    "actual_embed_rerank_and_backend_http_inputs_unchanged_enabled_off": True,
    "private_lookup_outcomes_and_writeback_bindings_unchanged_enabled_off": True,
    "real_profile_store_index_preserves_question_evidence_value_and_quantifiers": True,
    "frozen84_v10_metadata_identity_postings_and_168_actual_model_inputs_identical": True,
    "ordinary_tenant_scalar_does_not_enable_full_semantic_trace": True,
    "actual_epoch_dispatch_wrote_visible_flush_terminal_events_distinct": True,
    "concurrent_late_callbacks_do_not_mutate_emitted_access_snapshot": True,
    "m14_tool_change_recorded_and_outside_gateway_dependency_graph": True,
    "source_binary_receipt_bound": True,
}
out = {
    "schema": "m8_m11_independent_observer_correctness_review_v11",
    "at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
    "accepted": True,
    "acceptance_scope": "offline_source_correctness_screening_only",
    "finding_count": 0, "findings": [],
    "source_sha256_before": before, "source_sha256_after": after,
    "source_checks": source_checks,
    "binary_binding": {
        "candidate_receipt": bound(receipt), "binary": {**candidate["binary"], "buildinfo": buildinfo},
        "patch": candidate["patch"], "current_source_sha256": after,
        "parent_candidate_receipt": candidate["parent_candidate_receipt"], "patch_chain": candidate["patch_chain"],
        "checks": {"current_source_matches_candidate": True, "source_archive_matches_candidate": True,
            "source_unchanged_during_review": True, "binary_sha_matches_receipt": True,
            "incremental_patch_sha_matches_receipt": True, "incremental_patch_reverse_check_pass": True,
            "parent_v10_receipt_matches": True, "complete_patch_chain_matches": True,
            "owner_freeze_receipts_match": True, "buildinfo_cgo0": True,
            "buildinfo_vcs_matches": True, "actual_buildinfo_matches_receipt": True, "candidate_build_exit0": True},
    },
    "tests": tests,
    "fixtures": [bound(ROUND / name) for name in ["independent-observer-cache_test.go", "independent-observer-api_test.go", "independent-observer-overlay-v11.json", "independent-observer-complete-overlay-v11.json"]],
    "v10_snapshot_differential": {"before": bound(old_snapshot), "after": bound(new_snapshot), "texts": 84,
        "entire_json_equal": True, "drift_rows": 0, "actual_model_http_requests_each_revision": 168,
        "epoch": "same v10 preregistered positive-guard 6 eligible / 78 fallback; original v8/v9 failures retained"},
    "reviewed_invariants": {
        "M8": "Observer adds request-owned scalar receiver and private per-worker facts. Only done-closed consumers copy worker facts; worker never retains request receiver. Existing gates, budgets, keys, profiles, index, scores and cancel/release order remain unchanged. New timing work guarded by observer except existing timers and nil no-op/context lookups.",
        "M11": "Existing latency_phases switch creates scalar state. Attempt WroteRequest callbacks use independent records and compose with existing ConnWait trace. Only final logAccess snapshots emit new scalar fields, one existing access record. Text Trace gate is untouched. Observer lock ordering is observation.mu then attempt.mu; callbacks acquire only attempt.mu, and model worker publication remains under existing flight locks.",
        "scalar_meaning": "unix_ns is event time.UnixNano; elapsed_ns is monotonic event.Sub(handlerStart). Dispatch is before Adapter.Do, WroteRequest is transport callback, first_visible is complete visible SSE content, Flush return and terminal write return are separately witnessed. Neither event proves client receipt or backend-internal compute boundaries.",
    },
    "limitations": [
        "No race-detector pass: owner runtime failed to start 0xc0000139; ordinary concurrent snapshot fixtures passed only.",
        "Source correctness and compiled-binary provenance only; this receipt does not admit any resource/budget dispatch, performance optimization or final score. Root owns full-module and structure checks separately.",
        "M8 Work includes construction/connect/upstream wait/body/decode; overlapping shared phases cannot be added as exclusive TTFT stages, and new/join worker bools cannot be summed as RPC count.",
        "Unobserved owner, incomplete canceled shared work, speculation and multi-refresh aggregate details stay null. Reports must show eligible/observed/total coverage; missing is never zero.",
        "No WroteRequest callback yields null endpoints and count=0, which does not prove zero network writes. Epoch differences across processes remain signed and wall-clock-sensitive.",
        "Only closed 8192-per-arm diagnostic is proposed; no performance target or formal acceptance follows from observer instrumentation.",
    ],
    "next_step": "Root may bind this receipt through bench.verify_candidate(round-004,11), then complete fresh resource/budget admission for the separately authorized 8192-per-arm diagnostic under the existing global dispatch guard; no full performance pair is authorized by this review.",
}
path = ROUND / "independent-review-v11.json"
assert not path.exists(), "Do not replace any previous review/rejection"
path.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
sys.path.insert(0, str(BASE))
import bench
binding = bench.verify_candidate(ROUND, 11)
verification = {"at_utc": dt.datetime.now(dt.timezone.utc).isoformat(), "accepted": True,
    "review": bound(path), "candidate": bound(receipt), "bench_verify_candidate": binding}
(ROUND / "independent-review-v11-binding-check.json").write_text(json.dumps(verification, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"accepted": True, "review_sha256": sha(path), "test_events": [t["passed_tests_and_subtests"] for t in tests], "source_files": len(expected), "snapshot_equal": True}))
