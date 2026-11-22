"""Freeze the default-off no-speculation candidate from the sealed HTTP timing gateway."""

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
PARENT = HERE.parent / "rerank-http-timing/local-verified"
PARENT_SHA = "56cb0e819d2dafc1834caa7f9442694544d6c25636871f0d728689d488b9aba6"
OVERLAY_SHA = "88f4990c17d19517f4dc569f85c7ce1c0b56a872eee3d782e81be32c52891417"
FLAG = "ROUTECACHE_RERANK_NO_SPECULATION"
TEST_FILE = "semantic_rerank_no_speculation_test.go"
CACHE_TESTS = (
    "RerankNoSpeculation|VerifiedPlanningLookup|RerankHTTPTimingTerminalPaths|"
    "SemanticRerankFlightCallerCancellationIsIndependent"
)
API_TESTS = (
    "SourceCorroborationGateway|AnswerClosureLegitimateSSE|AnswerClosureCancellation|"
    "SemanticCompleteLookupClientCancellationDoesNotStartOrigin|CompleteReplayStoredHitTerminalSSEHasOneDelimitedDone"
)


def digest(path):
    with path.open("rb") as file:
        return file_digest(file, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--go", default="go")
    args = parser.parse_args()
    base_overlay = PARENT / "overlay.json"
    if digest(base_overlay) != OVERLAY_SHA or digest(PARENT / "gateway-rerank-http-timing") != PARENT_SHA:
        raise ValueError("Sealed 56cb0e81 binary or overlay changed")

    host = {**os.environ, "GOTOOLCHAIN": "go1.27.4", "GOPROXY": "off"}
    for key in ("GOOS", "GOARCH", "CGO_ENABLED"):
        host.pop(key, None)
    linux = {**host, "GOOS": "linux", "GOARCH": "amd64", "CGO_ENABLED": "0"}

    def build(overlay, target):
        subprocess.run([args.go, "build", "-mod=readonly", "-trimpath", "-overlay", str(overlay),
                        "-o", str(target), "./cmd/gateway"], cwd=BASE, env=linux, check=True)

    with TemporaryDirectory(prefix="routecache-no-speculation-parent-") as tmp:
        target = Path(tmp) / "gateway"
        build(base_overlay, target)
        if digest(target) != PARENT_SHA:
            raise ValueError("Unmodified overlay did not reproduce the sealed 56cb0e81 gateway")

    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    overlay = json.loads(base_overlay.read_bytes())
    replacements = overlay["Replace"]
    source_hashes, parent_sources = {}, {}
    for name, patch in PATCHES.items():
        key = str(CACHE / name)
        source = Path(replacements[key])
        parent_sources[name] = digest(source)
        generated = out / name
        generated.write_text(patch(source.read_text(encoding="utf-8")), encoding="utf-8", newline="\n")
        replacements[key] = str(generated)
        source_hashes[name] = digest(generated)
    replacements[str(CACHE / TEST_FILE)] = str(HERE / TEST_FILE)
    source_hashes[TEST_FILE] = digest(HERE / TEST_FILE)
    overlay_path = out / "overlay.json"
    overlay_path.write_text(json.dumps(overlay, indent=2) + "\n", encoding="utf-8", newline="\n")

    tests = {}
    for mode in ("0", "1"):
        env = {**host, FLAG: mode, "ROUTECACHE_PLANNING_DEFER_RERANK": "1", "ROUTECACHE_RERANK_HTTP_TIMING": "1"}
        cache_tests = CACHE_TESTS + ("|PlanningDeferPreservesFallbackBudgetAndNonPlanningSpeculation" if mode == "0" else "")
        log_path = out / f"tests-{mode}.log"
        with log_path.open("wb") as log:
            for package, names in (("cache", cache_tests), ("api", API_TESTS)):
                subprocess.run([args.go, "test", "-mod=readonly", "-overlay", str(overlay_path), "-count=1",
                                "-v", "-run", f"^Test({names})", f"./internal/{package}"],
                               cwd=BASE, env=env, stdout=log, stderr=subprocess.STDOUT, check=True)
        tests[mode] = digest(log_path)
    binary = out / "gateway-rerank-no-speculation"
    build(overlay_path, binary)
    receipt = dict(parent_sha256=PARENT_SHA, reproduced_parent_sha256=PARENT_SHA, parent_overlay_sha256=OVERLAY_SHA,
                   candidate_sha256=digest(binary), flag=FLAG, default="0", toolchain=host["GOTOOLCHAIN"],
                   target="linux/amd64", cgo_enabled=False, overlay_sha256=digest(overlay_path),
                   parent_source_sha256=parent_sources, source_sha256=source_hashes, tests=tests)
    (out / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(receipt))


if __name__ == "__main__":
    main()
