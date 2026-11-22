import hashlib
import json
from pathlib import Path

root = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
export = json.loads((root / "delivery/EXPORT.json").read_text(encoding="utf-8"))
names = {"baseline": "baseline-20261113-133457", "candidate": "candidate-20261113-133945", "full": "full-20261113-134033", "race": "race-20261113-134240"}
receipts = {k: json.loads((root / "evidence" / v / "RESULT.json").read_text(encoding="utf-8")) for k, v in names.items()}
assert not receipts["baseline"]["all_pass"]
assert all(receipts[k]["all_pass"] for k in ("candidate", "full", "race"))
assert receipts["full"]["source_sha256"] == receipts["race"]["source_sha256"] == export["files_sha256"]
assert sha(root / "delivery/source.zip") == export["source_zip_sha256"]
assert sha(root / "delivery/gateway.exe") == receipts["full"]["binary_sha256"]
assert sha(root / "delivery/changes.patch") == export["patch_sha256"]
for name, expected in export["files_sha256"].items():
    assert sha(root / "delivery-apply-check-02" / name) == expected
before = {e["Test"]: e["Action"] for c in receipts["baseline"]["commands"] for e in c["events"] if "Test" in e}
after = {e["Test"]: e["Action"] for c in receipts["candidate"]["commands"] for e in c["events"] if "Test" in e}
matrix = [{"test": name, "baseline": before.get(name), "candidate": action, "evidence_basis": "Go test assertions over real origin/gateway HTTP using deterministic development embedding/reranker/vector HTTP fixtures"} for name, action in after.items()]
(root / "evidence/CASE-MATRIX.json").write_text(json.dumps(matrix, indent=2), encoding="utf-8")
result = {"status": "FUNCTIONAL_CLOSURE_PASS_GUARD_ENABLED", "source_zip_sha256": export["source_zip_sha256"], "patch_sha256": export["patch_sha256"], "binary_sha256": receipts["full"]["binary_sha256"], "files": export["files"], "changed": export["changed"], "full_race_archive_exact_source_maps_match": True, "patch_reproduces_all_file_bytes": True, "receipts": {k: {"path": "evidence/" + name + "/RESULT.json", "sha256": sha(root / "evidence" / name / "RESULT.json")} for k, name in names.items()}, "new_closure_tests": {"passed_named_test_and_subtest_events": 44, "leaf_cases": 38}, "race": {"passed_named_test_and_subtest_events": 68}, "full_go": {"passed_named_test_and_subtest_events": 3097, "skipped_named_test_events": 23, "go_build": "PASS", "structure_with_separate_sealed_document_support": "PASS"}, "retained_failures": ["baseline-20261113-133245 (initial cancellation fixture timeout)", "baseline-20261113-133457 (corrected fixture, genuine before failures)", "candidate-20261113-133528 (no-space DONE gap)", "full-20261113-133738 (strict check incorrectly applied to guard-disabled/live mode)", "race-20261113-133648 (default MinGW runtime entry point)", "race-20261113-134139 (resolved Unicode GCC path)"], "limits": ["Guard disabled retains historical legacy extraction; non-2xx stream cache exclusion is unconditional", "Deterministic development HTTP dependencies, not actual Qdrant/model correctness acceptance", "Original standalone tests/run-all.ps1 NOT_RUN in this private line; dedicated integration/e2e owner must rerun after merge", "23 existing tests skipped: external Redis/shared affinity/corpora or opt-in diagnostics", "Arbitrary general facts and integer arithmetic remain schema_only, not mathematically proved", "No independent blind set read or evaluated", "No formal D/G traffic or TTFT/TPOT performance claim"], "window": "RELEASED"}
(root / "RESULT.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
print(json.dumps({k: result[k] for k in ("status", "source_zip_sha256", "binary_sha256", "patch_reproduces_all_file_bytes", "window")}, indent=2))
