
import copy
import json
import os
import shutil
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
candidate = Path(__file__).resolve().parent
reverse_order = "--reverse" in sys.argv[2:]
root = candidate / ("replay-reversed" if reverse_order else "replay")
reference = Path(sys.argv[1])
sys.path.insert(0, str(reference))
import run as driver

driver.R = root
driver.prepare()
manifest = driver.read(root / "manifest.json")
previous_gateway = manifest["gateway_sha256"]
assert previous_gateway == driver.read(reference / "manifest.json")["gateway_sha256"]

arm = next(a for a in manifest["arms"] if a["name"] == "G")
config = driver.read(root / "configs/G.json")
config["metrics"]["latency_phases"] = {"enabled":True,"capacity":512,"slow_fraction":1.0}
shutil.copyfile(candidate/"gateway.exe",root/"bin/gateway.exe")
arms = []
for name in (("auto","fixed") if reverse_order else ("fixed","auto")):
    current = copy.deepcopy(arm)
    current.update(name=name, title=f"C64 {name} reranking admission",
                   gateway_binary=str(root/"bin/gateway.exe"), diagnostic_phases=True,
                   phase="rerank-slot-opening-replay", reference="fixed" if name=="auto" else None)
    arms.append(current)
    driver.save(f"configs/{name}.json",config)

runner_path = root / "effective-runner.py"
text = runner_path.read_text(encoding="utf-8")
text = driver.replace_one(text,
    "'--request-count','131072','--benchmark-duration','60','--benchmark-grace-period','120',",
    "'--request-count','128',")
text = driver.replace_one(text,
    "                if self.arm.get('diagnostic_phases'):args.append('-stage-timing-header')\n",
    "")
text = driver.replace_one(text,
    "print(self.arm['name']+' AIPERF C'+str(self.arm['concurrency'])+' 60s START',flush=True)",
    "print(self.arm['name']+' AIPerf C64 128-request replay START',flush=True)")
runner_path.write_text(text,encoding="utf-8")

inputs = root/"inputs.jsonl"
with Path(manifest["paths"]["inputs"]).open("rb") as source, inputs.open("xb") as target:
    for _ in range(256):
        line = source.readline()
        assert line
        target.write(line)
manifest["paths"]["inputs"] = str(inputs)
manifest["fixture_sha256"]["inputs_prefix"] = driver.sha(inputs)
manifest.update(arms=arms,window_seconds=None,configured_requests=128,
                gateway_candidate="auto-rerank-slots",previous_gateway_sha256=previous_gateway,
                gateway_sha256=driver.sha(root/"bin/gateway.exe"),
                gateway_overlay_sha256=driver.sha(candidate/"overlay.json"),
                config_sha256={a["name"]:driver.sha(root/f'configs/{a["name"]}.json') for a in arms},
                runner_sha256=driver.sha(runner_path))
driver.save("manifest.json",manifest)
runner, paths = driver.initialize(manifest)

init = runner.Arm.__init__
def init_arm(self, arm_info):
    init(self, arm_info)
    self.env["ROUTECACHE_RERANK_AUTO_SLOTS"] = "1" if arm_info["name"]=="auto" else "0"
runner.Arm.__init__ = init_arm
dependencies = runner.Arm.dependencies
def checked_dependencies(self):
    dependencies(self)
    slots = runner.request(19482,"/slots")["body"]
    ids = [slot["id"] for slot in slots]
    assert ids and len(ids)==len(set(ids)), "Native reranker slot inventory invalid"
    self.write("native-rerank-slots.json",dict(count=len(ids),ids=ids))
runner.Arm.dependencies = checked_dependencies

owner = {"pid":os.getpid(),"root":str(root),"started_unix":time.time()}
with driver.LEASE.open("x",encoding="utf-8") as lease:
    json.dump(owner,lease)
try:
    assert runner.free_ports() == runner.PORTS
    for current in arms:
        instance = runner.Arm(current)
        if not instance.execute():
            raise RuntimeError(f"{current['name']} replay failed; see receipt")
finally:
    if driver.LEASE.exists() and driver.read(driver.LEASE)==owner:
        driver.LEASE.unlink()
    driver.save("closed.json",dict(ports_free=runner.free_ports(),
                                  lease_released=not driver.LEASE.exists()))

summaries={}
for current in arms:
    summary = driver.analyze(current,paths,manifest)
    assert summary["requests"]==128 and summary["status"]=="PASS", summary["audit"]
    summaries[current["name"]]=summary
driver.save("results.json",summaries)
