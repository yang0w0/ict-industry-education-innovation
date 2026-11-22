"""Build the independent candidate and compare disabled real Pick/Reserve traces."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile
import yaml

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "src"
SRC = HERE / "src"
ROOT = HERE.parents[2]
GO = ROOT / "tools/go127/bin/go.exe"
ENV = dict(os.environ, GOTOOLCHAIN="go1.27.4", GOWORK="off", GOPROXY="off", GOFLAGS="")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(args, cwd, env=ENV):
    p=subprocess.run([str(GO),*args],cwd=cwd,env=env,capture_output=True)
    if p.returncode:
        raise RuntimeError(p.stderr.decode(errors="replace")+p.stdout.decode(errors="replace"))
    return p.stdout


def main():
    physical=json.loads((ROOT/"routecache-d52-tpot-sampling-20261118/services-ready.json").read_bytes())
    groups=physical["groups"]
    assert len(groups)==4 and sorted(list(groups.values()).count(g) for g in set(groups.values()))==[2,2]
    cfg={"routing":{"first_token_joint":{"steady_gpu_groups":groups}}}
    (HERE/"steady-config-overlay.json").write_text(json.dumps(cfg,indent=2)+"\n",encoding="utf8")
    changes={}
    for p in sorted(SRC.rglob("*.go")):
        name=p.relative_to(SRC).as_posix()
        if not (BASE/name).exists() or sha(p)!=sha(BASE/name):changes[name]=sha(p)
    assert set(changes)=={"internal/config/config.go","internal/config/first_token_joint.go","internal/routing/scheduler.go",
                         "internal/routing/first_token_steady_gpu.go","internal/routing/first_token_steady_gpu_test.go"}
    original=json.loads((HERE.parent/"candidate-receipt.json").read_bytes())
    assert sha(HERE.parent/"gateway-cold-gpu")==original["binary_sha256"]
    for name,digest in original["changed_sources"].items():assert sha(BASE/name)==digest
    with tempfile.TemporaryDirectory(dir=HERE) as temp:
        temp=Path(temp)
        outputs=[]
        for label,tree in (("frozen-cold",BASE),("steady-disabled",SRC)):
            overlay=temp/(label+".json")
            replace={str(tree/"internal/routing/steady_control_fixture_test.go"):str(HERE/"control_fixture.go.txt")}
            overlay.write_text(json.dumps({"Replace":replace}),encoding="utf8")
            out=temp/(label+".jsonl")
            run(["test","-overlay",str(overlay),"-run","^TestSteadyControlEquivalence$","-count=1","./internal/routing"],tree,
                dict(ENV,STEADY_CONTROL_OUT=str(out)))
            outputs.append(out.read_bytes())
        assert outputs[0]==outputs[1], "Disabled route, native eligibility, or reservation outcomes differ"
        trace=[json.loads(line) for line in outputs[0].splitlines()]
        assert len(trace)==1440
        config=yaml.safe_load((ROOT/"routecache-joint4030-offline-20261118/validation-enforce.yaml").read_bytes())
        config["routing"]["first_token_joint"]={"mode":"enforce","steady_gpu_groups":groups}
        validation=temp/"config.yml"
        validation.write_text(yaml.safe_dump(config,allow_unicode=True),encoding="utf8")
        run(["run","./cmd/gateway","-config",str(validation),"-check-config"],SRC)
        config["routing"]["first_token_joint"]["steady_gpu_groups"]["unknown-endpoint"]="GPU-unknown"
        validation.write_text(yaml.safe_dump(config,allow_unicode=True),encoding="utf8")
        invalid=subprocess.run([str(GO),"run","./cmd/gateway","-config",str(validation),"-check-config"],
            cwd=SRC,env=ENV,capture_output=True)
        assert invalid.returncode and b"unknown instance" in invalid.stderr+invalid.stdout
    tests=run(["test","-v","-run","^Test(SteadyGPU|ColdGPU|FirstTokenJoint|SharedGPU)","-count=1","./internal/routing"],SRC)
    (HERE/"tests.log").write_bytes(tests)
    binary=HERE/"gateway-steady-gpu"
    run(["build","-trimpath","-o",str(binary),"./cmd/gateway"],SRC,
        dict(ENV,GOOS="linux",GOARCH="amd64",CGO_ENABLED="0"))
    assert binary.read_bytes()[:4]==b"\x7fELF"
    bundle=HERE/"source-delta.tar.gz"
    with tarfile.open(bundle,"w:gz") as tar:
        for name in changes:tar.add(SRC/name,arcname=name)
    receipt={"base_cold_binary_sha256":original["binary_sha256"],"base_cold_source_delta_sha256":original["delta_sha256"],
        "candidate_binary_sha256":sha(binary),"source_delta_sha256":sha(bundle),"overlay_sha256":sha(HERE/"steady-config-overlay.json"),
        "source_changes":changes,"toolchain":"go1.27.4 linux/amd64 CGO_ENABLED=0 -trimpath",
        "topology_receipt_sha256":sha(ROOT/"routecache-d52-tpot-sampling-20261118/services-ready.json"),
        "mode":"routing.first_token_joint.steady_gpu_groups; optional, enforce only, empty or omitted restores prior selection",
        "off_equivalence":{"actual_picks":len(trace),"admitted":sum("selected" in t for t in trace),"capacity_outcomes":sum(t.get("result")=="capacity" for t in trace),
            "prior_cold_option":"tested disabled and enabled","retry_exclusions_and_reservations":True,"raw_trace_sha256":hashlib.sha256(outputs[0]).hexdigest()},
        "passed_test_and_subtest_lines":sum(line.startswith(b"--- PASS:") or line.startswith(b"    --- PASS:") for line in tests.splitlines()),
        "test_log_sha256":sha(HERE/"tests.log"),"config_entrypoint":{"valid_map":"pass","unknown_endpoint":"rejected"},
        "real_model_tested":False}
    (HERE/"candidate-receipt.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf8")
    print(json.dumps(receipt))

if __name__=="__main__":
    main()
