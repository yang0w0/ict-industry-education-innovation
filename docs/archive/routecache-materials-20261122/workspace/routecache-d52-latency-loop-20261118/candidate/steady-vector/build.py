"""Apply the proved immediate-refresh change to the measured steady-routing candidate."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
STEADY = HERE.parent / "steady-pack"
VECTOR = HERE.parent / "vector-immediate"
SRC = STEADY / "src"
GO = HERE.parents[2] / "tools/go127/bin/go.exe"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    steady = json.loads((STEADY / "candidate-receipt.json").read_bytes())
    vector = json.loads((VECTOR / "receipt.json").read_bytes())
    assert sha(STEADY / "gateway-steady-gpu") == steady["candidate_binary_sha256"]
    assert sha(STEADY / "steady-config-overlay.json") == steady["overlay_sha256"]
    replacements = {}
    for name, expected in vector["frozen_source_files"].items():
        src = SRC / "internal/cache" / name
        assert sha(src) == expected and sha(VECTOR / name) == vector["overlay_source_files"][name]
        replacements[str(src)] = str(VECTOR / name)
    test_receipt = json.loads((VECTOR / "race-final-verified.json").read_bytes())
    for name, expected in test_receipt["source"].items():
        assert sha(VECTOR / name) == expected
        if name.endswith("_test.go"):
            replacements[str(SRC / "internal/cache" / name)] = str(VECTOR / name)
    env = dict(os.environ, GOTOOLCHAIN="go1.27.4", GOWORK="off", GOPROXY="off", GOFLAGS="")
    target_env = dict(env, GOOS="linux", GOARCH="amd64", GOAMD64="v1", CGO_ENABLED="0")
    with tempfile.TemporaryDirectory(dir=HERE) as tmp:
        base = Path(tmp) / "steady-baseline"
        overlay = Path(tmp) / "overlay.json"
        overlay.write_text(json.dumps({"Replace":replacements}), encoding="utf-8")
        subprocess.run([GO,"build","-trimpath","-o",base,"./cmd/gateway"], cwd=SRC, env=target_env, check=True)
        assert sha(base) == steady["candidate_binary_sha256"]
        subprocess.run([GO,"test","-mod=readonly","-overlay",overlay,"-run",
                        "^Test(VectorImmediate|SteadyGPU|ColdGPU)", "-count=1","./internal/cache","./internal/routing"],
                       cwd=SRC, env=dict(env,VECTOR_IMMEDIATE_ARM="proposed"), check=True)
        binary = HERE / "gateway-steady-vector"
        output = Path(tmp) / binary.name
        subprocess.run([GO,"build","-trimpath","-overlay",overlay,"-o",output,"./cmd/gateway"],
                       cwd=SRC, env=target_env, check=True)
        assert output.read_bytes()[:4] == b"\x7fELF"
        output.replace(binary)
    result = {"base_binary_sha256":steady["candidate_binary_sha256"], "candidate_binary_sha256":sha(binary),
              "unchanged_routing_overlay_sha256":steady["overlay_sha256"],
              "changed_production_files":vector["overlay_source_files"], "source_candidate_receipt":sha(VECTOR/"receipt.json"),
              "selection":"Same steady route and engine. Only the proved single-candidate vector refresh changes."}
    (HERE / "receipt.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
    print(result["candidate_binary_sha256"])


if __name__ == "__main__":
    main()
