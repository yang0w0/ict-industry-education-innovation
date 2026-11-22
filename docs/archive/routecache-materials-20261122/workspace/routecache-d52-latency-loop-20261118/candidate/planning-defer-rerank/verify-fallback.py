"""Run the supplemental fallback test against the sealed candidate overlay."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile

from build import BASE, FLAG, HERE, PARENT, PARENT_SHA, digest


CANDIDATE_SHA = "935ebf449f831a7e0d9921ee57759703687031553bd634096e55f07b00c623a9"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--go", default="go")
    args = parser.parse_args()
    output = HERE / "local-verified"
    receipt = json.loads((output / "receipt.json").read_bytes())
    overlay = json.loads((output / "overlay.json").read_bytes())
    replacement = Path(overlay["Replace"][str(BASE / "internal/cache/semantic.go")])
    if (receipt["parent_sha256"] != PARENT_SHA or digest(PARENT / "gateway-verified-planning") != PARENT_SHA or
            receipt["flag"] != FLAG or receipt["candidate_sha256"] != CANDIDATE_SHA or
            digest(output / "gateway-planning-defer-rerank") != CANDIDATE_SHA or
            replacement.resolve() != output / "semantic.go" or digest(replacement) != receipt["source_sha256"]):
        raise ValueError("Sealed planning-defer candidate differs")

    test = "semantic_planning_defer_fallback_test.go"
    overlay["Replace"][str(BASE / "internal/cache" / test)] = str(HERE / test)
    with tempfile.TemporaryDirectory(prefix="routecache-planning-defer-") as directory:
        path = Path(directory) / "overlay.json"
        path.write_text(json.dumps(overlay), encoding="utf-8")
        for mode in ("0", "1"):
            print(f"{FLAG}={mode}", flush=True)
            subprocess.run([args.go, "test", "-mod=readonly", "-overlay", str(path), "-count=1", "-v", "-run",
                            "^TestPlanningDeferPreservesFallbackBudgetAndNonPlanningSpeculation$", "./internal/cache"],
                           cwd=BASE, env={**os.environ, FLAG: mode}, check=True)


if __name__ == "__main__":
    main()
