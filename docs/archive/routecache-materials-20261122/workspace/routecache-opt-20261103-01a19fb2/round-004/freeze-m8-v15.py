import datetime
import difflib
import hashlib
import json
from pathlib import Path
import shutil
import sys

evidence = Path(__file__).resolve().parent
parent_path = evidence / "candidate-v14.json"
parent = json.loads(parent_path.read_text(encoding="utf-8"))
source = Path(parent["source_root"])
owned = json.loads((evidence / "m8-observer-freeze-v14.json").read_text(encoding="utf-8"))["complete_m8_source21_sha256"]
allowed = {"internal/cache/semantic_observation.go", "internal/cache/semantic_observation_test.go"}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path, obj):
    with path.open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(obj, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


if sys.argv[1] == "before":
    hashes = {name: digest(source / name) for name in parent["source_files"]}
    assert hashes == parent["source_files"], "source differs from sealed v14"
    assert len(hashes) == 30 and len(owned) == 21
    assert all(hashes[name] == sha for name, sha in owned.items())
    snapshot = evidence / "m8-occupancy-parent-v14"
    snapshot.mkdir(exist_ok=False)
    for name in owned:
        target = snapshot / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / name, target)
    preserved_names = [
        "candidate-v14.json", "build-receipt-v14.json", "gateway-cgo0-v14.exe",
        "candidate-v14.diff", "m8-observer-freeze-v14.json", "m8-occupancy-v14.diff",
        "m8-source-review-v14.json", "independent-v14-first-call-negative-002.jsonl",
    ]
    write_json(evidence / "m8-v15-before.json", {
        "parent_candidate": "round-004/candidate-v14.json",
        "parent_candidate_sha256": digest(parent_path),
        "source30_sha256": hashes,
        "baseline_m8_snapshot": "round-004/m8-occupancy-parent-v14",
        "preserved_v14_artifacts_sha256": {name: digest(evidence / name) for name in preserved_names},
        "allowed_changes": sorted(allowed),
        "scope": "Only atomic-min first sampled acquire timestamp publication plus deterministic regression tests; existing earliest/last contract unchanged.",
        "validation": "targeted observation tests only; root owns new binary/seal and full integration regression; no load",
    })
    print("v14 baseline verified: source30/M8 source21, exact-byte snapshot saved")
elif sys.argv[1] == "freeze":
    before = json.loads((evidence / "m8-v15-before.json").read_text(encoding="utf-8"))
    hashes = {name: digest(source / name) for name in before["source30_sha256"]}
    changed = {name for name in hashes if hashes[name] != before["source30_sha256"][name]}
    assert changed == allowed, changed
    for name, sha in before["preserved_v14_artifacts_sha256"].items():
        assert digest(evidence / name) == sha, name
    snapshot = evidence / "m8-occupancy-source-v15"
    snapshot.mkdir(exist_ok=False)
    for name in owned:
        target = snapshot / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / name, target)
    delta = ""
    for name in sorted(changed):
        old = (evidence / "m8-occupancy-parent-v14" / name).read_text(encoding="utf-8").splitlines(keepends=True)
        new = (source / name).read_text(encoding="utf-8").splitlines(keepends=True)
        delta += "".join(difflib.unified_diff(old, new, fromfile="a/" + name, tofile="b/" + name))
    patch_path = evidence / "m8-occupancy-v15.diff"
    with patch_path.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(delta)
    tests = {}
    for name in ("occupancy-v15-narrow-001.jsonl", "occupancy-v15-clock-repeat-002.jsonl"):
        rows = [json.loads(line) for line in (evidence / name).read_text(encoding="utf-8-sig").splitlines() if line.strip()]
        package = [row for row in rows if row.get("Action") in ("pass", "fail") and "Test" not in row]
        assert package and all(row["Action"] == "pass" for row in package), name
        assert not any(row.get("Action") == "fail" for row in rows), name
        tests[name] = {
            "sha256": digest(evidence / name),
            "passed_cases_subtests": sum(row.get("Action") == "pass" and "Test" in row for row in rows),
            "failed_cases_subtests": sum(row.get("Action") == "fail" and "Test" in row for row in rows),
            "package_result": package[-1]["Action"],
            "package_seconds": package[-1].get("Elapsed"),
            "measurements": [row["Output"].strip() for row in rows if "Output" in row and ("allocations/run=" in row["Output"] or "sampled=" in row["Output"])],
        }
    receipt = {
        "schema": "m8-occupancy-observer-freeze-v15",
        "at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "parent_candidate": "round-004/candidate-v14.json",
        "parent_candidate_sha256": before["parent_candidate_sha256"],
        "status": "source frozen for root candidate15 fresh build and independent review; no binary/load by M8",
        "complete_m8_source21_sha256": {name: hashes[name] for name in owned},
        "expected_root_union_source_count": 30,
        "changed_files": {name: {"before_sha256": before["source30_sha256"][name], "after_sha256": hashes[name]} for name in sorted(changed)},
        "unchanged_parent14_source_count": 28,
        "baseline_snapshot": "round-004/m8-occupancy-parent-v14",
        "baseline_receipt": "round-004/m8-v15-before.json",
        "candidate_snapshot": "round-004/m8-occupancy-source-v15",
        "parent14_delta_patch": {"path": "round-004/m8-occupancy-v15.diff", "sha256": digest(patch_path)},
        "preserved_v14_artifacts_sha256": before["preserved_v14_artifacts_sha256"],
        "fix": "firstCall atomic minimum of positive acquire sampling stamps; lastCall atomic maximum unchanged. Publication may finish out of sampling order. No clock/call placement/strategy/schema change.",
        "tests": tests,
        "reused_v14_evidence": {"scope": "28 of 30 source files exact-byte unchanged; size/JSON/worker/lifecycle and model inputs outside timestamp publisher unchanged by source", "receipt": "round-004/m8-observer-freeze-v14.json", "sha256": before["preserved_v14_artifacts_sha256"]["m8-observer-freeze-v14.json"]},
        "contract_sha256": hashes["docs/interfaces/cache.md"],
        "api_contract_sha256": hashes["docs/interfaces/api.md"],
        "unmeasured": ["race detector (CGO0)", "native performance", "v15 full integration regression and actual HTTP parity (root/reviewer pending)"],
        "build_load": "none; root owns fresh candidate15 binary/seal and integration regression",
    }
    receipt_path = evidence / "m8-observer-freeze-v15.json"
    write_json(receipt_path, receipt)
    print(json.dumps({"receipt_sha256": digest(receipt_path), "patch_sha256": digest(patch_path), "changed_files": receipt["changed_files"], "tests": tests}, ensure_ascii=False, indent=2))
else:
    raise SystemExit("expected before or freeze")
