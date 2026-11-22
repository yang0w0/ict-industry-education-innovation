"""Build a frozen f312 variant that defers speculative rerank for planning queries."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess


HERE = Path(__file__).resolve().parent
PARENT = HERE.parent / "verified-planning-l3"
BASE = HERE.parent / "steady-pack" / "src"
PARENT_SHA = "f31291d9054d11616ed547fdb804385b4e19c13035299bfbce9edcbff559680d"
OVERLAY_SHA = "da62843d2ea65df1238bf796aae843df4978f3fcbd0343c3a64b7f5b6d755bf7"
SOURCE_SHA = "a239f2dcf46a3b805382d62eb9ae7a3d6e8be910b3145de8cab18b6edfe110c1"
FLAG = "ROUTECACHE_PLANNING_DEFER_RERANK"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def patch_lookup(source):
    changes = (
        ('\t"net/http"\n', '\t"net/http"\n\t"os"\n'),
        ("var semanticReasonNames =", f'var deferPlanningRerank = os.Getenv("{FLAG}") == "1"\n\nvar semanticReasonNames ='),
        ("\tallowSpeculation := s.sem == nil || cap(s.sem) > 1\n",
         "\tallowSpeculation := (s.sem == nil || cap(s.sem) > 1) && (!planningOK || !deferPlanningRerank)\n"),
    )
    for before, after in changes:
        if source.count(before) != 1:
            raise ValueError(f"Frozen lookup anchor differs: {before.strip()}")
        source = source.replace(before, after, 1)
    return source


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    gateway_sha = digest(PARENT / "gateway-verified-planning")
    parent_source = PARENT / ".build" / "semantic.go"
    parent_overlay = PARENT / ".build" / "candidate.json"
    if gateway_sha != PARENT_SHA or digest(parent_source) != SOURCE_SHA or digest(parent_overlay) != OVERLAY_SHA:
        raise ValueError("Frozen f312 build differs")

    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    source = out / "semantic.go"
    source.write_text(patch_lookup(parent_source.read_text("utf-8")), encoding="utf-8", newline="\n")
    manifest = json.loads(parent_overlay.read_text("utf-8"))
    manifest["Replace"][str(BASE / "internal/cache/semantic.go")] = str(source)
    overlay = out / "overlay.json"
    overlay.write_text(json.dumps(manifest, ensure_ascii=True, indent=2), encoding="utf-8")

    archive = HERE.parents[2] / "routecache-joint4030-local-20261118" / "inputs"
    for mode in ("0", "1"):
        env = dict(os.environ, ROUTECACHE_PLANNING_ARCHIVE=str(archive), **{FLAG: mode})
        with (out / f"tests-{mode}.log").open("wb") as log:
            subprocess.run(["go", "test", "-mod=readonly", "-overlay", str(overlay), "-count=1", "-v", "-run",
                            "^Test(VerifiedPlanning|SemanticSpeculationLookup|SemanticSpeculationOverlapsSearch)",
                            "./internal/cache"], cwd=BASE, env=env, stdout=log, stderr=subprocess.STDOUT, check=True)

    binary = out / "gateway-planning-defer-rerank"
    subprocess.run(["go", "build", "-mod=readonly", "-trimpath", "-overlay", str(overlay), "-o", str(binary),
                    "./cmd/gateway"], cwd=BASE, env=dict(os.environ, GOOS="linux", GOARCH="amd64", CGO_ENABLED="0"),
                   check=True)
    receipt = {"parent_sha256": gateway_sha, "candidate_sha256": digest(binary), "flag": FLAG, "default": "0",
               "source_sha256": digest(source), "tests": {mode: digest(out / f"tests-{mode}.log") for mode in ("0", "1")}}
    (out / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(receipt))


if __name__ == "__main__":
    main()
