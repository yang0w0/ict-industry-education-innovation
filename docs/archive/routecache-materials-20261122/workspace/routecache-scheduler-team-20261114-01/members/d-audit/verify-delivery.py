"""Verify only a controller-designated delivery manifest; never scan a source tree."""

import argparse
import hashlib
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def within(root, relative):
    result = (root / relative).resolve()
    if not result.is_relative_to(root) or result == root:
        raise ValueError("Delivery path escapes its declared root")
    return result


def verify(member, expected_patch):
    manifest = json.loads((member / "CHANGES.json").read_text(encoding="utf-8-sig"))
    source = within(member, manifest.get("source_root", "source"))
    preimage = within(member, manifest["preimage_root"]) if manifest.get("preimage_root") else None
    baseline = HERE.parent.parent / "baseline" / "source"
    rows, issues = [], []
    listed = [item["path"] for item in manifest["files"]]
    if len(listed) != len(set(listed)):
        issues.append("duplicate_manifest_path")
    for item in manifest["files"]:
        relative = item["path"]
        after = within(source, relative)
        before = within(preimage, relative) if preimage else None
        original = within(baseline, relative)
        after_ok = after.is_file() and digest(after) == item["after_sha256"]
        if item["before_sha256"] is None:
            baseline_ok = not original.exists()
            preimage_ok = not before.exists() if before else None
        else:
            baseline_ok = original.is_file() and item["before_sha256"] == digest(original)
            preimage_ok = before.is_file() and digest(before) == item["before_sha256"] if before else None
        before_ok = baseline_ok and preimage_ok is not False
        rows.append({"path": relative, "before_matches_baseline": baseline_ok, "before_matches_declared_preimage": preimage_ok, "after_matches_manifest": after_ok})
        if not after_ok or not before_ok:
            issues.append("hash_mismatch:" + relative)
    patch = within(member, manifest["patch"])
    actual_patch = digest(patch)
    if actual_patch != manifest["patch_sha256"] or actual_patch != expected_patch:
        issues.append("patch_hash_mismatch")
    patch_files = []
    for line in patch.read_text(encoding="utf-8").splitlines():
        if line.startswith("diff --git a/"):
            left, right = line[len("diff --git a/"):].split(" b/", 1)
            if left != right:
                issues.append("rename_not_declared")
            patch_files.append(right)
    if sorted(patch_files) != sorted(listed):
        issues.append("patch_manifest_paths_differ")
    return {"schema": "member-delivery-file-verification/v1", "status": "FILE_DELIVERY_CONSISTENT" if not issues else "FILE_DELIVERY_ISSUES", "member": member.name,
            "CHANGES_sha256": digest(member / "CHANGES.json"), "patch_sha256": actual_patch, "files": rows,
            "issues": issues, "limits": "Checks declared files, baseline and any declared preimage plus patch identity/path list only; no tree scan, patch execution, compilation or runtime qualification.", "Go": "NOT_RUN", "native": "NOT_RUN", "HTTP": "NOT_RUN"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--member-root", required=True, type=Path)
    parser.add_argument("--expected-patch-sha256", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if not args.member_root.is_absolute() or not args.output.resolve().is_relative_to(HERE):
        parser.error("Absolute member root and output within D-audit required")
    result = verify(args.member_root.resolve(), args.expected_patch_sha256)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": result["status"], "files": len(result["files"]), "issues": len(result["issues"])}))
    raise SystemExit(0 if not result["issues"] else 1)


if __name__ == "__main__":
    main()
