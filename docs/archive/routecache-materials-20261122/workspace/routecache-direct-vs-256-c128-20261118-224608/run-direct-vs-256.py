
import copy
import json
import os
import shutil
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
artifact = Path(__file__).resolve().parent
root = artifact
reference = Path(sys.argv[1])
sys.path.insert(0,str(reference))
import run as driver

driver.R = root
driver.prepare()
m=driver.read(root/"manifest.json")
shutil.copyfile(artifact/"gateway.exe",root/"bin/gateway.exe")
assert driver.sha(root/"bin/gateway.exe")== "4d200bbbe79c39f47b103a1bcb22c36424758009f72b887409fe7a5217f1cc6d"
m["gateway_candidate"]="native-rerank-slots"
m["gateway_sha256"]=driver.sha(root/"bin/gateway.exe")
m["gateway_overlay_sha256"]=driver.sha(artifact/"overlay.json")
base_arm=next(a for a in m["arms"] if a["name"]=="G")
direct_arm=next(a for a in m["arms"] if a["name"]=="D")
base_runtime=driver.read(reference/"reranker-runtime.json")
config=driver.read(reference/"configs/G.json")
assert config["cache"]["l3"]["max_concurrent_queries"]==16
config["cache"]["l3"]["complete_lookup_max_workflows"]=256
config["metrics"]["latency_phases"]={"enabled":True,"capacity":512,"slow_fraction":0.1}
arms=[]
for name, concurrency, duration, count, slots, batch, mode in [
    ("direct-c128",128,60,16384,0,512,""),
    ("native256-c128-final",128,60,16384,256,512,"native")
]:
    run=copy.deepcopy(direct_arm if name=="direct-c128" else base_arm)
    run.update(name=name,title=name,phase="local-rerank-capacity",concurrency=concurrency,
               window_seconds=duration,limit=count,slots=slots,batch=batch,mode_switch=mode,
               diagnostic_phases=True, reference="direct-c128" if mode=="native" else None,
               no_speculative_rerank=mode=="native")
    arms.append(run)
    driver.save(f"configs/{name}.json",config)
    runtime=copy.deepcopy(base_runtime)
    runtime.update(parallel_slots=slots,total_context_tokens=256*slots)
    args=runtime["args"]
    args[args.index("-np")+1]=str(slots)
    args[args.index("-c")+1]=str(slots*256)
    args.extend(["-b",str(batch),"-ub",str(batch)])
    driver.save(f"runtimes/{name}.json",runtime)

text=(root/"effective-runner.py").read_text(encoding="utf-8")
for old,new in [
    ("runtime['parallel_slots'] in (4,8,16)", "runtime['parallel_slots'] in (16,256)"),
    ("                if self.arm.get('diagnostic_phases'):args.append('-stage-timing-header')\n", ""),
    ("'--request-count','131072','--benchmark-duration','60','--benchmark-grace-period','120',",
     "'--request-count',str(self.arm['limit']),"
     "*(['--benchmark-duration',str(self.arm['window_seconds']),'--benchmark-grace-period','120'] if self.arm['window_seconds'] else []),"),
    ("print(self.arm['name']+' AIPERF C'+str(self.arm['concurrency'])+' 60s START',flush=True)",
     "print(self.arm['name']+' AIPerf profile START',flush=True)"),
]:
    text=driver.replace_one(text,old,new)
(root/"effective-runner.py").write_text(text,encoding="utf-8")
inputs=root/"inputs.jsonl"
with Path(m["paths"]["inputs"]).open("rb") as f, inputs.open("xb") as out:
    for _ in range(16384):
        line=f.readline()
        assert line
        out.write(line)
m["paths"]["inputs"]=str(inputs)
m["fixture_sha256"]["inputs_prefix"]=driver.sha(inputs)
m["arms"]=arms
m["window_seconds"]=None
m["concurrency"]=None
m["runner_sha256"]=driver.sha(root/"effective-runner.py")
m["config_sha256"]={a["name"]:driver.sha(root/f'configs/{a["name"]}.json') for a in arms}
m["runtime_sha256"]={a["name"]:driver.sha(root/f'runtimes/{a["name"]}.json') for a in arms}
driver.save("manifest.json",m)
runner,paths=driver.initialize(m)
init=runner.Arm.__init__
def init_arm(self, arm):
    init(self,arm)
    self.env["ROUTECACHE_RERANK_AUTO_SLOTS"]=arm["mode_switch"]
    self.env["ROUTECACHE_RERANK_NO_SPECULATION"]="1" if arm["no_speculative_rerank"] else "0"
runner.Arm.__init__=init_arm
dependencies=runner.Arm.dependencies
def validate_native(self):
    dependencies(self)
    slots=runner.request(19482,"/slots")["body"]
    assert len(slots)==self.arm["slots"]
    assert len({s["id"] for s in slots})==len(slots)
    self.write("native-slot-count.json",dict(count=len(slots),embedding_gateway_limit=16))
runner.Arm.dependencies=validate_native

owner=dict(pid=os.getpid(),root=str(root),started_unix=time.time())
with driver.LEASE.open("x",encoding="utf-8") as lease:
    json.dump(owner,lease)
try:
    assert runner.free_ports()==runner.PORTS
    for arm in arms:
        if arm["semantic"]:
            shutil.copyfile(root/f'runtimes/{arm["name"]}.json',root/"reranker-runtime.json")
        if not runner.Arm(arm).execute():
            raise RuntimeError(f'{arm["name"]} infra failure, see receipt')
finally:
    if driver.LEASE.exists() and driver.read(driver.LEASE)==owner:
        driver.LEASE.unlink()
    driver.save("closed.json",dict(ports_free=runner.free_ports(),lease_released=not driver.LEASE.exists()))
summaries={}
for arm in arms:
    summary=driver.analyze(arm,paths,m)
    summaries[arm["name"]]=summary
    if arm["window_seconds"] is None:
        assert summary["requests"]==arm["limit"]
    else:
        assert summary["requests"] < arm["limit"]
        assert summary["timings"]["receive_span_seconds"] >= arm["window_seconds"]
driver.save("results.json",summaries)
