"""Repeat the singleton A/B with the same Qdrant keep-alive policy in both arms."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

from build_qdrant_diagnostic import replace_one
from build_qdrant_transport import CACHE, GO_BIN
from build_steady_guard import BASE
import mock_joint_ab
from replay import sha256


HERE = Path(__file__).resolve().parent
PROBE = HERE / "qdrant-transport-probe"
SINGLETON = HERE / "source-singleton-rerank"
SWITCH = {"ROUTECACHE_AUDIT_QDRANT_QUERY_REUSE": "true"}


def verified(directory):
    receipt = json.loads((directory / "receipt.json").read_bytes())
    if any(sha256(directory / name) != digest for name, digest in receipt["outputs"].items()):
        raise ValueError(f"Build artifacts changed in {directory}")


def build(output):
    for directory in (PROBE, SINGLETON):
        verified(directory)
    output.mkdir()
    original = HERE / "source-profile-wait8" / "semantic_profile_wait.go"
    probe = PROBE / "semantic.go"
    shortcut = SINGLETON / "semantic.go"
    def store_block(source):
        start = source.index("type qdrantSemanticStore struct {")
        end = source.index("func (s *qdrantSemanticStore) Search(", start)
        return source[start:end]

    source = shortcut.read_text("utf-8")
    reference_store = store_block(original.read_text("utf-8"))
    if store_block(source) != reference_store:
        raise ValueError("The singleton change also modified the Qdrant transport")
    patched = output / "semantic.go"
    patched.write_text(replace_one(source, reference_store, store_block(probe.read_text("utf-8"))), encoding="utf-8")
    replacements = json.loads((PROBE / "overlay.json").read_bytes())["Replace"]
    replacements[str(CACHE / "semantic.go")] = str(patched)
    test = HERE / "semantic_singleton_rerank_test.go"
    replacements[str(CACHE / test.name)] = str(test)
    overlay = output / "overlay.json"
    overlay.write_text(json.dumps({"Replace": replacements}), encoding="utf-8")
    scratch = output / "go-tmp"
    scratch.mkdir()
    env = os.environ | SWITCH | dict(GOTOOLCHAIN="go1.27.4", GOOS="windows", GOARCH="amd64", CGO_ENABLED="0",
                                      GOCACHE=str(PROBE / "go-tmp" / "cache"), GOTMPDIR=str(scratch), TMP=str(scratch), TEMP=str(scratch))
    log = output / "go-test.txt"
    flags = ["-mod=readonly", "-overlay", overlay]
    with log.open("xb") as stream:
        subprocess.run([GO_BIN / "go.exe", "test", *flags, "-count=3", "-v", "-run",
                        "^Test(AuditSingleShortlist|AuditQdrantQueryTransport|AuditSourceConfirmation|PlanningPoint)",
                        "./internal/cache"], cwd=BASE, env=env, stdout=stream, stderr=subprocess.STDOUT, check=True)
    candidate = output / "gateway-singleton-reuse.exe"
    subprocess.run([GO_BIN / "go.exe", "build", *flags, "-trimpath", "-o", candidate, "./cmd/gateway"],
                   cwd=BASE, env=env, check=True)
    roots = (original, probe, shortcut, test, PROBE / "overlay.json", SINGLETON / "receipt.json", Path(__file__))
    evidence = {"pins": {str(path): sha256(path) for path in roots},
                "outputs": {path.name: sha256(path) for path in (patched, overlay, candidate, log)}}
    (output / "receipt.json").write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return candidate


def run(reference, candidate, output):
    original_load, original_argv = mock_joint_ab.load, sys.argv

    def load(name, path):
        module = original_load(name, path)
        if path == mock_joint_ab.HARNESS / "run.py":
            original_launch = module.fixture.launch

            def launch(argv, cwd, log, env):
                if argv[0] == module.fixture.GATEWAY:
                    env = env | SWITCH
                return original_launch(argv, cwd, log, env)

            module.fixture.launch = launch
        return module

    try:
        mock_joint_ab.load = load
        sys.argv = [original_argv[0], "--source-wait-ab", str(reference), str(candidate), "--out", str(output)]
        mock_joint_ab.main()
    finally:
        mock_joint_ab.load, sys.argv = original_load, original_argv
    held = {"common_env": SWITCH, "driver_sha256": sha256(Path(__file__)),
            "plan_sha256": sha256(output / "plan.json")}
    (output / "held-config.json").write_text(json.dumps(held, indent=2) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    output = args.out.resolve()
    candidate = build(output.with_name(output.name + "-build"))
    run(PROBE / "gateway-transport-probe.exe", candidate, output)


if __name__ == "__main__":
    main()
