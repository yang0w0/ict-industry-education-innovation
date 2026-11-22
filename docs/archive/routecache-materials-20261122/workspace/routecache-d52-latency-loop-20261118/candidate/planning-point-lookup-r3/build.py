"""Verify the sealed parent and build the private planning-point r3 candidate."""

import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "steady-pack/src"
CACHE = BASE / "internal/cache"
PARENT = HERE.parent / "rerank-no-speculation/local-verified"
R2 = HERE.parent / "planning-point-lookup-r2/local-verified"
FLAG = "ROUTECACHE_PLANNING_POINT_LOOKUP"
TOOLCHAIN = "go1.27.4"
BINARY = "gateway-planning-point-lookup-r3"
PARENT_SHA = "7ff7c98d323bb107b73dfb23948d47216349e97497fe37984723bc01b3e96048"
PARENT_OVERLAY_SHA = "f49788f3c134beb46303cb3ed28005962d0140b39de67fff3d996bb3bc237423"
R2_SHA = "4146c2365e33dbd7fcce4e4e7b53e571477f5a8e6cdce5e6db17ddc6b54c7b76"
R2_RECEIPT_SHA = "bb365826650f4d5c276007c45697736ad3c7ed25f6cebbced5665d64f130e3b6"
R2_OVERLAY_SHA = "d3ce1d2e9877dfccf15cb663bd95c5b2a42641cc3bf8546d35ad3272f342f69a"
STAGE1_SHA = "387207c1eb7deefefb61fd9c500167ed0d25422383b601a9b1625b5f0c6aba32"
TESTS = ("^Test(PlanningPoint|VerifiedPlanningLookup|PlanningDeferPreservesFallbackBudgetAndNonPlanningSpeculation|"
         "SourceCorroboration|SemanticObservationBoundedJSONAndMissing|Stage1FirstSlotCounts|"
         "Stage1RefreshPublishesCompleteSnapshotAtomically|Stage1LocalWriteDoesNotRefreshGlobalSnapshot|"
         "Stage1CompleteEmptySnapshotAndLocalWrites|Stage1TruncatedSnapshotAndEvictionEscalate)")


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def checked(path, expected):
    if digest(path) != expected:
        raise ValueError(f"Sealed source or artifact differs: {path}")
    return path


def verify_reference():
    checked(PARENT / "gateway-rerank-no-speculation", PARENT_SHA)
    parent = json.loads(checked(PARENT / "overlay.json", PARENT_OVERLAY_SHA).read_bytes())
    checked(R2 / "gateway-planning-point-lookup", R2_SHA)
    overlay = checked(R2 / "overlay.json", R2_OVERLAY_SHA)
    receipt = json.loads(checked(R2 / "receipt.json", R2_RECEIPT_SHA).read_bytes())
    if (receipt["parent_sha256"], receipt["candidate_sha256"], receipt["overlay_sha256"]) != (
            PARENT_SHA, R2_SHA, R2_OVERLAY_SHA):
        raise ValueError("The r2 receipt does not bind the frozen parent, candidate and overlay")
    r2 = json.loads(overlay.read_bytes())
    originals, replacements = parent["Replace"], r2["Replace"]
    changed = {key for key, value in replacements.items() if value != originals.get(key)}
    if originals.keys() - replacements.keys() or changed != {str(CACHE / name) for name in receipt["sources_sha256"]}:
        raise ValueError("The r2 overlay does not extend the frozen parent with the recorded files")
    for name, expected in receipt["sources_sha256"].items():
        checked(Path(replacements[str(CACHE / name)]), expected)
    checked(Path(replacements[str(CACHE / "semantic_stage1.go")]), STAGE1_SHA)
    return overlay, r2


def build_gateway(overlay, binary, host):
    subprocess.run(["go", "build", "-mod=readonly", "-trimpath", "-overlay", str(overlay), "-o", str(binary),
                    "./cmd/gateway"], cwd=BASE, check=True,
                   env={**host, "GOOS": "linux", "GOARCH": "amd64", "CGO_ENABLED": "0"})


def stage(out, manifest):
    from patch_r3 import patch_profile, patch_stage1

    replacements = manifest["Replace"]
    hashes = {}
    for name, patch in (("semantic.go", patch_profile), ("semantic_stage1.go", patch_stage1)):
        key = str(CACHE / name)
        source = Path(replacements[key]).read_text(encoding="utf-8")
        result = patch(source)
        if result == source:
            raise ValueError(f"Expected a change to {name}")
        target = out / name
        target.write_text(result, encoding="utf-8", newline="\n")
        replacements[key] = str(target)
        hashes[name] = digest(target)
    for name in ("semantic_planning_points.go", "semantic_planning_points_test.go"):
        target = out / name
        target.write_bytes((HERE / name).read_bytes())
        replacements[str(CACHE / name)] = str(target)
        hashes[name] = digest(target)
    overlay = out / "overlay.json"
    overlay.write_text(json.dumps(manifest, ensure_ascii=True, indent=2) + "\n", encoding="utf-8", newline="\n")
    return overlay, hashes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    out = parser.parse_args().out.resolve()
    if out.exists():
        raise FileExistsError(out)
    host = {**os.environ, "GOTOOLCHAIN": TOOLCHAIN, "GOPROXY": "off",
            "GONOPROXY": "none", "GOVCS": "*:off", "GOFLAGS": ""}
    for key in ("GOOS", "GOARCH", "CGO_ENABLED"):
        host.pop(key, None)
    reference, manifest = verify_reference()
    with TemporaryDirectory(prefix="planning-point-r3-reference-") as scratch:
        rebuilt = Path(scratch) / "gateway-r2"
        build_gateway(reference, rebuilt, host)
        checked(rebuilt, R2_SHA)

    out.mkdir(parents=True, exist_ok=False)
    overlay, source_hashes = stage(out, manifest)
    logs = {}
    for mode in ("0", "1"):
        name = f"test-{mode}.log"
        with (out / name).open("wb") as log:
            subprocess.run(["go", "test", "-mod=readonly", "-overlay", str(overlay), "-count=1", "-v", "-run", TESTS,
                            "./internal/cache"], cwd=BASE, check=True, stdout=log, stderr=subprocess.STDOUT,
                           env={**host, FLAG: mode, "ROUTECACHE_PLANNING_DEFER_RERANK": "1"})
        logs[name] = digest(out / name)
    binary = out / BINARY
    build_gateway(overlay, binary, host)
    receipt = dict(parent_sha256=PARENT_SHA, parent_overlay_sha256=PARENT_OVERLAY_SHA,
                   r2_sha256=R2_SHA, r2_receipt_sha256=R2_RECEIPT_SHA, r2_reproduced=True,
                   candidate_sha256=digest(binary), flag=FLAG, default="0", go_toolchain=TOOLCHAIN,
                   go_target="linux/amd64", sources_sha256=source_hashes, overlay_sha256=digest(overlay),
                   test_logs_sha256=logs)
    (out / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(receipt))


if __name__ == "__main__":
    main()
