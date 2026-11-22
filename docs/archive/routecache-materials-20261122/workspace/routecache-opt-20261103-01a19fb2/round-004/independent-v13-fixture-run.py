"""Bounded unit-fixture runner; no candidate services or measured workload."""
import json
import os
from pathlib import Path
import subprocess
import time
import psutil

out=Path(__file__).resolve().parent
base=out.parent
source=base.parent/"routecache-main-integration-20261102-5c07abf"
tmp=out/"review-gotmp-v13";tmp.mkdir(exist_ok=True)
env=dict(os.environ,CGO_ENABLED="0",GOMAXPROCS="4",GOTMPDIR=str(tmp))
cmd=[str(base.parent/"tools/go127/bin/go.exe"),"test","./tools/loadgen","-p","1","-timeout","45s","-run","^(TestAcceptanceShards300BoundActualHTTPIntervals|TestAcceptanceCapacityFixtureMissingWorkersCloses|TestHTTPIntervalReconstructionBoundaries)$","-count=1","-json"]
started=time.monotonic();cleaned=[]
with (out/"independent-v13-unit-fixtures.jsonl").open("xb") as log:
    p=subprocess.Popen(cmd,cwd=source,env=env,stdout=log,stderr=subprocess.STDOUT)
    try: code=p.wait(timeout=55)
    except subprocess.TimeoutExpired:
        children=psutil.Process(p.pid).children(recursive=True)
        for child in reversed(children):
            executable=Path(child.exe()).resolve()
            assert executable.is_relative_to(tmp.resolve()), str(executable)
            cleaned.append({"pid":child.pid,"exe":str(executable)})
            child.kill()
        p.kill();code=p.wait()
        code=code or 124
record={"command":cmd,"exit_code":code,"wall_seconds":time.monotonic()-started,"timeout_seconds":55,"go_test_timeout_seconds":45,"cleanup":cleaned}
(out/"independent-v13-unit-fixtures-run.json").write_text(json.dumps(record,indent=2)+"\n",encoding="utf-8")
print(json.dumps(record))
