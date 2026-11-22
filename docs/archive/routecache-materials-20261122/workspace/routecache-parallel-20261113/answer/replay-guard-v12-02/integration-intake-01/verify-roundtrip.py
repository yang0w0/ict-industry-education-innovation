"""Offline filesystem controls; no compiler, network, service or active checkout."""
import argparse
import json
from pathlib import Path
import zipfile
import apply_intake as a

ROOT = Path(__file__).resolve().parent
p = argparse.ArgumentParser()
p.add_argument("--baseline-zip", type=Path, required=True)
p.add_argument("--manifest-sha256", required=True)
args = p.parse_args()
m = a.load_intake(args.manifest_sha256)
target = ROOT / "workspaces" / "roundtrip-01"
proof = {"kind": "OFFLINE_BYTE_PROOF_NOT_RUNTIME_CORRECTNESS", "manifest_sha256": args.manifest_sha256,
         "canonical_source_sha256": m["canonical_source_sha256"], "baseline_source_sha256": m["baseline_source_sha256"],
         "steps": [], "negative_controls": [], "go_calls": 0, "network_calls": 0}


def exact_zip(archive, expected):
    with zipfile.ZipFile(archive) as z:
        assert set(z.namelist()) == set(a.tree_map(target))
        assert all((target / n).read_bytes() == z.read(n) for n in z.namelist())
    return {"files": expected, "all_bytes_equal": True}


def refused(name, fn):
    before = a.tree_map(target)
    try:
        fn()
    except (a.Refused, FileExistsError) as error:
        assert a.tree_map(target) == before, "refusal modified target"
        proof["negative_controls"].append({"name": name, "rejected": True, "target_unchanged": True, "reason": str(error)})
    else:
        raise AssertionError("accepted invalid control: " + name)


proof["steps"].append(a.materialize(m, args.baseline_zip, target))
proof["baseline_materialized"] = exact_zip(args.baseline_zip, 888)
refused("rollback_requires_891", lambda: a.transform(m, target, "rollback"))
refused("wrong_manifest_sha", lambda: a.load_intake("0"*64))
refused("outside_private_workspace", lambda: a.transform(m, ROOT / "canonical", "apply"))
tracked = target / "README.md"
raw = tracked.read_bytes()
try:
    a.atomic_write(tracked, raw + b"\nDRIFT\n")
    refused("tracked_preimage_drift", lambda: a.transform(m, target, "apply"))
finally:
    a.atomic_write(tracked, raw)
extra = target / "unexpected-file.txt"
try:
    extra.write_bytes(b"unexpected")
    refused("unexpected_extra_file", lambda: a.transform(m, target, "apply"))
finally:
    extra.unlink()
try:
    tracked.unlink()
    refused("missing_tracked_file", lambda: a.transform(m, target, "apply"))
finally:
    a.atomic_write(tracked, raw)
payload = ROOT / "preimages" / "docs/interfaces/api.md"
original = payload.read_bytes()
try:
    payload.write_bytes(original + b"tamper")
    refused("tampered_preimage_payload", lambda: a.load_intake(args.manifest_sha256))
finally:
    payload.write_bytes(original)
proof["steps"].append(a.transform(m, target, "apply"))
proof["forward"] = exact_zip(ROOT / "canonical/source.zip", 891)
refused("apply_requires_888", lambda: a.transform(m, target, "apply"))
proof["steps"].append(a.transform(m, target, "rollback"))
proof["rollback"] = exact_zip(args.baseline_zip, 888)
a.load_intake(args.manifest_sha256)
proof["status"] = "PASS"
proof["limitation"] = "Rollback restores known888 replay bypass; byte restoration is not equal correctness. No live/default adoption."
out = ROOT / "qa"
out.mkdir(exist_ok=True)
(out / "ROUNDTRIP-RESULT.json").write_text(json.dumps(proof, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
print(json.dumps({"status": "PASS", "forward_files": 891, "rollback_files": 888,
                  "negative_controls": len(proof["negative_controls"]), "go_calls": 0}, ensure_ascii=False))
