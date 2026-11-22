"""Package this audit directory only; no source/evidence mutation or test execution."""

import ast
import difflib
import hashlib
import json
import re
from pathlib import Path


HERE = Path(__file__).resolve().parent
PAYLOAD = (
    "READINESS-GATES.json", "BENCHMARK-PROTOCOL.json", "COUNTEREXAMPLES.json",
    "audit_evidence.py", "test_audit_evidence.py", "verify_delivery.py",
    "evidence-audit.json", "C-PROPOSAL-REVIEW.json", "A-STATIC-REVIEW.json",
    "A-DELIVERY-INTEGRITY.json", "B-STATIC-REVIEW-rev1.json", "B-DELIVERY-INTEGRITY-rev1.json",
    "contract-proposal.json", "INPUTS.json", "STATUS.json", "delivery.md",
    "prepare_delivery.py", "offline-checks.json",
)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    # The assigned output directory was empty at initial inspection; all payloads
    # are additions. Metadata and its patch hash intentionally do not self-hash.
    entries, pieces, python_count, json_count = [], [], 0, 0
    for name in PAYLOAD:
        path = HERE / name
        data = path.read_bytes()
        content = data.decode("utf-8")
        if path.suffix == ".py":
            ast.parse(content, filename=name)
            python_count += 1
        elif path.suffix == ".json":
            json.loads(content)
            json_count += 1
        if not content.endswith("\n"):
            raise ValueError("Missing final newline: " + name)
        entries.append({"path": name, "action": "added", "before_sha256": None, "after_sha256": sha(data), "after_bytes": len(data)})
        pieces.append("diff --git a/" + name + " b/" + name + "\nnew file mode 100644\n")
        pieces.extend(difflib.unified_diff([], content.splitlines(keepends=True), fromfile="/dev/null", tofile="b/" + name))
    patch = "".join(pieces).encode("utf-8")
    rebuilt = {}
    for block in re.split(r"(?m)^diff --git ", patch.decode("utf-8"))[1:]:
        name = block.split("+++ b/", 1)[1].splitlines()[0]
        rebuilt[name] = "".join(line[1:] for line in block.splitlines(keepends=True)
                                if line.startswith("+") and not line.startswith("+++"))
    if set(rebuilt) != set(PAYLOAD) or any(rebuilt[name].encode("utf-8") != (HERE / name).read_bytes() for name in PAYLOAD):
        raise ValueError("New-file patch failed in-memory content reconstruction")
    (HERE / "delivery.patch").write_bytes(patch)
    manifest = {"schema": "private-audit-delivery/v1", "member": "D-audit", "status": "OFFLINE_ONLY",
                "source_root": ".", "patch_root": "members/D-audit", "files": entries,
                "patch": "delivery.patch", "patch_sha256": sha(patch),
                "metadata_excluded_from_payload_hashes": ["CHANGES.json", "delivery.patch"],
                "validation": {"Python_AST_files": python_count, "JSON_files": json_count, "patch": "NEW_FILE_UNIFIED_DIFF_CONTENT_VERIFIED_IN_MEMORY_NOT_APPLIED", "Go_native_HTTP_load": "NOT_RUN"}}
    (HERE / "CHANGES.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": "AUDIT_DELIVERY_PACKAGED", "files": len(entries), "Python_AST": python_count, "JSON": json_count, "patch_sha256": sha(patch)}))


if __name__ == "__main__":
    main()
