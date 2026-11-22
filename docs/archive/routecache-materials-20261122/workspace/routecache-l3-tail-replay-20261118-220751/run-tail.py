
import json
import os
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
root = Path(__file__).resolve().parent
original = Path(sys.argv[1])
sys.path.insert(0,str(original))
import run as driver

driver.R = root
driver.prepare()
manifest = driver.read(root / "manifest.json")
original_manifest = driver.read(original / "manifest.json")
assert manifest["gateway_sha256"] == original_manifest["gateway_sha256"]
assert manifest["mock_sha256"] == original_manifest["mock_sha256"]
assert manifest["fixture_sha256"] == original_manifest["fixture_sha256"]
config_file = root / "configs/G.json"
config = driver.read(config_file)
assert config == driver.read(original / "configs/G.json")
config["metrics"]["latency_phases"] = {"enabled":True,"capacity":512,"slow_fraction":1.0}
driver.save("configs/G.json",config)

arm = next(a for a in manifest["arms"] if a["name"] == "G")
arm["diagnostic_phases"] = True
arm["phase"] = "opening-replay"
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
    "print(self.arm['name']+' AIPerf C64 128-request diagnostic START',flush=True)")
runner_path.write_text(text,encoding="utf-8")
manifest.update(arms=[arm],window_seconds=None,configured_requests=128,
                parent_run=str(original),config_sha256={"G":driver.sha(config_file)},
                runner_sha256=driver.sha(runner_path))
driver.save("manifest.json",manifest)
runner, paths = driver.initialize(manifest)

owner = {"pid":os.getpid(),"root":str(root),"started_unix":time.time()}
with driver.LEASE.open("x",encoding="utf-8") as f:
    json.dump(owner,f)
try:
    assert runner.free_ports() == runner.PORTS
    instance = runner.Arm(arm)
    if not instance.execute():
        raise RuntimeError("opening diagnostic did not complete; see receipt")
finally:
    if driver.LEASE.exists() and driver.read(driver.LEASE) == owner:
        driver.LEASE.unlink()
    driver.save("closed.json",dict(ports_free=runner.free_ports(),
                                  lease_released=not driver.LEASE.exists()))
driver.analyze(arm,paths,manifest)
