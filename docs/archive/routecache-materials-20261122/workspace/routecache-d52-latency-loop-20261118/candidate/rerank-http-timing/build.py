"""Freeze the independent, default-off rerank HTTP timing candidate."""

import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from patch_sources import PATCHES


HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "steady-pack/src"
CACHE = BASE / "internal/cache"
PARENT_DIR = HERE.parent / "planning-defer-rerank"
PARENT = PARENT_DIR / "local-verified"
PARENT_SHA = "935ebf449f831a7e0d9921ee57759703687031553bd634096e55f07b00c623a9"
OVERLAY_SHA = "2fdb7ddb2c70cf05bcb20b0d396e123a8933a951cc22bad200bf44856342b11b"
FLAG = "ROUTECACHE_RERANK_HTTP_TIMING"
TOOLCHAIN = "go1.27.4"
NEW_GO = ("semantic_rerank_http_timing.go", "semantic_rerank_http_timing_test.go")
TESTS = (
    "^Test(SemanticRerankHTTPTiming|RerankHTTPTiming|PlanningDeferPreservesFallbackBudgetAndNonPlanningSpeculation"
    "|SemanticObservationSpeculationOwnsOneSlotForSharedRequests|SemanticRerankFlightCallerCancellationIsIndependent"
    "|SemanticRPCCounters)"
)


def digest(path):
    with path.open("rb") as file:
        return file_digest(file, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--go", default="go")
    args = parser.parse_args()
    parent_overlay = PARENT / "overlay.json"
    if digest(parent_overlay) != OVERLAY_SHA or digest(PARENT / "gateway-planning-defer-rerank") != PARENT_SHA:
        raise ValueError("The sealed 935ebf44 binary or overlay changed")
    host_env = {**os.environ, "GOTOOLCHAIN": TOOLCHAIN, "GOPROXY": "off"}
    for key in ("GOOS", "GOARCH", "CGO_ENABLED"):
        host_env.pop(key, None)
    linux_env = {**host_env, "GOOS": "linux", "GOARCH": "amd64", "CGO_ENABLED": "0"}

    def build(overlay, target):
        subprocess.run([args.go, "build", "-mod=readonly", "-trimpath", "-overlay", str(overlay),
                        "-o", str(target), "./cmd/gateway"], cwd=BASE, env=linux_env, check=True)

    with TemporaryDirectory(prefix="routecache-rerank-parent-") as tmp:
        reproduced = Path(tmp) / "gateway"
        build(parent_overlay, reproduced)
        if digest(reproduced) != PARENT_SHA:
            raise ValueError("The unmodified overlay did not reproduce 935ebf44")

    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    overlay = json.loads(parent_overlay.read_bytes())
    replacements = overlay["Replace"]
    inputs, sources = {}, {}
    for name, patch in PATCHES.items():
        virtual = str(CACHE / name)
        source = Path(replacements.get(virtual, virtual))
        inputs[name] = digest(source)
        generated = out / name
        generated.write_text(patch(source.read_text(encoding="utf-8")), encoding="utf-8", newline="\n")
        replacements[virtual] = str(generated)
        sources[name] = digest(generated)
    for name in NEW_GO:
        source = HERE / name
        replacements[str(CACHE / name)] = str(source)
        sources[name] = digest(source)
    fallback = PARENT_DIR / "semantic_planning_defer_fallback_test.go"
    replacements[str(CACHE / fallback.name)] = str(fallback)
    inputs[fallback.name] = digest(fallback)
    overlay_path = out / "overlay.json"
    overlay_path.write_text(json.dumps(overlay, indent=2) + "\n", encoding="utf-8", newline="\n")

    tests = {}
    for mode in ("0", "1"):
        log_path = out / f"tests-{mode}.log"
        env = {**host_env, FLAG: mode, "ROUTECACHE_PLANNING_DEFER_RERANK": "1"}
        with log_path.open("wb") as log:
            subprocess.run([args.go, "test", "-mod=readonly", "-overlay", str(overlay_path), "-count=1",
                            "-v", "-run", TESTS, "./internal/cache"],
                           cwd=BASE, env=env, stdout=log, stderr=subprocess.STDOUT, check=True)
        tests[mode] = digest(log_path)
    binary = out / "gateway-rerank-http-timing"
    build(overlay_path, binary)
    receipt = dict(parent_sha256=PARENT_SHA, reproduced_parent_sha256=PARENT_SHA, parent_overlay_sha256=OVERLAY_SHA,
                   candidate_sha256=digest(binary), flag=FLAG, default="0", toolchain=TOOLCHAIN,
                   target="linux/amd64", cgo_enabled=False, overlay_sha256=digest(overlay_path),
                   base_source_sha256=inputs, source_sha256=sources, tests=tests)
    (out / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(receipt))


if __name__ == "__main__":
    main()
