"""Hold the existing writeback defer bound during the isolated refresh experiment."""

import json
import os
from pathlib import Path
import subprocess

from build_qdrant_diagnostic import replace_one
from build_qdrant_transport import CACHE, GO_BIN
from build_steady_guard import BASE
from replay import sha256


HERE = Path(__file__).resolve().parent


def main():
    reference = HERE / "point-gate-probe"
    receipt = json.loads((reference / "receipt.json").read_bytes())
    if any(sha256(reference / name) != digest for name, digest in receipt["outputs"].items()):
        raise ValueError("Point probe changed")
    prior = reference / "overlay.json"
    replacements = json.loads(prior.read_bytes())["Replace"]
    target = CACHE / "semantic_profile_priority.go"
    source = Path(replacements.get(str(target), target))
    code = replace_one(source.read_text("utf-8"),
                       "\tif s.opts.Stage1.stage1Enabled() && s.opts.Stage1.IndexRefresh > maxDefer {\n\t\tmaxDefer = s.opts.Stage1.IndexRefresh\n\t}",
                       "\tif s.opts.Stage1.stage1Enabled() {\n\t\tmaxDefer = max(maxDefer, min(s.opts.Stage1.IndexRefresh, 3*time.Second))\n\t}")
    out = HERE / "point-refresh-control"
    out.mkdir()
    edited = out / source.name
    edited.write_text(code, encoding="utf-8")
    replacements[str(target)] = str(edited)
    overlay = out / "overlay.json"
    overlay.write_text(json.dumps({"Replace": replacements}), encoding="utf-8")
    scratch = out / "go-tmp"
    scratch.mkdir()
    env = os.environ | dict(GOTOOLCHAIN="go1.27.4", GOOS="windows", GOARCH="amd64", CGO_ENABLED="0",
                            GOCACHE=str(HERE / "qdrant-transport-probe/go-tmp/cache"),
                            GOTMPDIR=str(scratch), TMP=str(scratch), TEMP=str(scratch))
    flags = ["-mod=readonly", "-overlay", overlay]
    log = out / "go-test.txt"
    with log.open("xb") as stream:
        subprocess.run([GO_BIN / "go.exe", "test", *flags, "-run", "^Test(AuditPlanningGate|PlanningPoint|AuditSingleShortlist)",
                        "-count=3", "-v", "./internal/cache"], cwd=BASE, env=env, stdout=stream, stderr=subprocess.STDOUT, check=True)
    exe = out / "gateway-point-refresh.exe"
    subprocess.run([GO_BIN / "go.exe", "build", *flags, "-trimpath", "-o", exe, "./cmd/gateway"], cwd=BASE, env=env, check=True)
    evidence = {"scope": "Mock-only 3s profile writeback defer bound on both refresh settings",
                "pins": {str(path): sha256(path) for path in (Path(__file__), prior, source, reference / "receipt.json")},
                "outputs": {path.name: sha256(path) for path in (edited, overlay, log, exe)}}
    (out / "receipt.json").write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(out / "receipt.json")


if __name__ == "__main__":
    main()
