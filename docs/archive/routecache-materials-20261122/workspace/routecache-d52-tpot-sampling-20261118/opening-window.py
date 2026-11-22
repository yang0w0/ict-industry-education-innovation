"""Run the original D52 gateway workload once. Use a private cache namespace and diagnostic port."""
import ast
import copy
import fcntl
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import time
import urllib.request

import psutil
import yaml
from state import BENCH, DEPLOY, LOCK, MANAGER, hashfile, load, snapshot

HERE = Path(__file__).resolve().parent
REF = BENCH/"C64-r1-enforce-G"
RUN = HERE/("window-" + sys.argv[1])
PORT = 28093
sys.path.insert(0, str(BENCH))
import campaign
from seed_quality import require_seed_quality


def save(name, data):
    path = RUN/name
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2))
    temp.replace(path)


def status(stage, **info):
    save("status.json", dict(stage=stage, unix=time.time(), **info))


def engine_identities():
    runtime = load(MANAGER/"runtime-before-mps.json")
    old = {int(e["port"]): e for e in load(REF/"manifest.json")["engine_identities"]}
    active = load(HERE/"runtime.json")
    owned = {r["name"]: r for r in load(HERE/"processes.json")}
    assert len(owned) == 7 and not active.get("mps", {}).get("enabled")
    state = snapshot()
    assert state["performance_lock_busy"] and load(HERE/"supervisor.json")["stage"] == "READY"
    assert state["gpu_clients"]["exit"] == 0
    present = {}
    for line in state["gpu_clients"]["rows"]:
        gpu, pid, _, _ = [s.strip() for s in line.split(",", 3)]
        present[int(pid)] = gpu
    all_owned = set()
    checked = []
    for service in active["services"]:
        n = service["name"]
        r = owned[n]
        p = psutil.Process(r["pid"])
        assert r["created"] == p.create_time() and p.status() != "zombie"
        ids = {p.pid, *(q.pid for q in p.children(recursive=True))}
        all_owned.update(ids)
        if not n.startswith("vllm-"):
            continue
        port = service["port"]
        actual = p.cmdline()
        original = next(s for s in runtime["services"] if s["name"] == n)
        assert original == service and actual == original["args"] == old[port]["args"]
        env = p.environ()
        assert env.get("CUDA_VISIBLE_DEVICES") == old[port]["gpu"] == service["env"]["CUDA_VISIBLE_DEVICES"]
        assert not any(k.startswith("CUDA_MPS_") for k in env)
        uuid = active["gpu_uuids"][int(old[port]["gpu"])]
        gpu_pids = {pid: present[pid] for pid in ids & present.keys()}
        assert gpu_pids and set(gpu_pids.values()) == {uuid}
        models = json.loads(campaign.request(f"http://127.0.0.1:{port}/v1/models")[1])
        assert models["data"][0]["max_model_len"] == 32768 and models["data"][0]["id"] == campaign.ALIAS
        model = next(Path(arg) for arg in actual if arg.startswith("/") and (Path(arg)/"config.json").is_file())
        checked.append(dict(port=port, pid=p.pid, birth=p.create_time(), uuid=uuid, ordinal=old[port]["gpu"],
                            gpu_pids=sorted(gpu_pids), slots=32, batch=8192, context=32768, served_model=models["data"][0]["id"],
                            args_match_prior_enforce=True, args_sha256=hashlib.sha256(json.dumps(actual).encode()).hexdigest(),
                            launcher_sha256=hashfile(Path(actual[1])), model_config_sha256=hashfile(model/"config.json"),
                            model_index_sha256=hashfile(model/"model.safetensors.index.json")))
    assert len(checked) == 4 and present.keys() <= all_owned
    assert not any("mps" in p["name"].lower() for p in state["recognized_tasks"])
    return sorted(checked,key=lambda e:e["port"])


def benchmark_env():
    # Load the verified original runner's constant environment values directly
    # into this process. Never copy them into commands, logs, or exported data.
    tree = ast.parse((BENCH/"run_joint4030.py").read_text())
    call, = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
             and n.func.attr == "update" and any(k.arg == "RC_BENCH_KEY" for k in n.keywords)]
    os.environ.update({k.arg: ast.literal_eval(k.value) for k in call.keywords})


def save_seed_gates():
    private = RUN/"cache-seeds.json"
    if not private.is_file():
        return
    gates = []
    for index, row in enumerate(load(private), 1):
        try:
            require_seed_quality([row])
            passed = True
        except ValueError:
            passed = False
        gates.append(dict(n=index, http_status=row["status"], done=row["done"], oracle_ok=row["oracle_ok"],
                          finish_stop=row["finish_reasons"] == ["stop"], gate_passed=passed))
    save("seed-gates.json", gates)


def main():
    os.umask(0o077)
    assert re.fullmatch(r"[a-z0-9_]{1,18}",sys.argv[1])
    RUN.mkdir(mode=0o700, exist_ok=False)
    status("PREFLIGHT")
    assert socket.gethostname() == "autodl-container-16vw4zvw9r-dd5196c5"
    assert os.path.samefile(sys.executable, load(REF/"native/command.json")["argv"][0])
    assert importlib.metadata.version("aiperf") == "0.13.0"
    benchmark_env()
    ref = load(REF/"manifest.json")
    assert ref["role"] == "G" and ref["concurrency"] == 64 and ref["issue_seconds"] == 60
    assert hashfile(BENCH/"inputs/main.jsonl") == ref["input_sha256"] == "991f2c4dc5905900577ef7e7e4ef491a3923e4f8c97f16b6b711650a464229f9"
    assert hashfile(BENCH/"gateway-candidate") == ref["gateway_sha256"] == "274e4b99dfb47ff3d78732a7be25b6e637f88de063e86f2d7a74cea0253b4d8e"
    assert hashfile(DEPLOY/"gateway-latest") == "a501fe9bf99a95c53e302113ef33cb638b722c328994bf988c048e278a3f1f83"
    binary = HERE/"gateway-opening-linux"
    assert hashfile(binary) == load(HERE/"observer-build.json")["binary_sha256"]
    engines = engine_identities()
    ready = load(HERE/"support-ready.json")
    assert len(ready["health"]) == 7 and all(ready["health"].values())
    assert not any(c.laddr.port in (PORT,18080) and c.status == "LISTEN" for c in psutil.net_connections("inet"))
    old = yaml.safe_load((REF/"gateway.yaml").read_text())
    cfg = copy.deepcopy(old)
    assert cfg["routing"]["strategy"] == "first_token" and cfg["routing"]["first_token_joint"] == {"mode":"enforce"}
    assert cfg["routing"]["admission"]["enabled"] and cfg["routing"]["admission"]["fallback"] == "off"
    assert cfg["server"]["listen"] == "127.0.0.1:28093"
    groups = {}
    for ep in cfg["models"][0]["endpoints"]:
        port = int(ep["url"].rsplit(":",1)[1])
        groups[ep["id"]] = next(e["uuid"] for e in engines if e["port"] == port)
        assert cfg["routing"]["admission"]["overrides"][ep["id"]]["max_inflight_requests"] == 32
    assert len(groups) == 4 and len(set(groups.values())) == 2
    namespace = "d52_tpot_20261118_" + sys.argv[1]
    cfg["models"][0]["cache_revision"] = namespace
    cfg["cache"]["l3"]["knowledge_revision"] = namespace
    cfg["cache"]["l3"]["vector_store"]["collection"] = namespace
    config_path = RUN/"private-gateway.yaml"
    config_path.write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False))
    assert all(v.startswith("${") for v in cfg.get("auth",{}).get("api_keys",[]))
    with urllib.request.urlopen("http://127.0.0.1:6333/collections",timeout=5) as r:
        assert namespace not in [v["name"] for v in json.load(r)["result"]["collections"]]
    campaign.request("http://127.0.0.1:6333/collections/"+namespace,
                     {"vectors":{"size":512,"distance":"Cosine"},"optimizers_config":{"default_segment_number":1}}, "PUT")
    env = dict(os.environ, RC_OPENING_GPU_MAP=json.dumps(groups), RC_OPENING_ARM=str(RUN/"arm"),
               RC_D52_TPOT_TRACE=str(RUN/"natural-tpot.json"))
    with (RUN/"config-check.log").open("wb") as log:
        subprocess.run([str(binary),"-config",str(config_path),"-check-config"],env=env,stdout=log,stderr=log,check=True)
    campaign.drained()
    campaign.reset_prefix()
    with (RUN/"gateway.log").open("wb") as log:
        gateway = subprocess.Popen([str(binary),"-config",str(config_path)], env=env, cwd=RUN,
                                   stdout=log, stderr=log, stdin=subprocess.DEVNULL, start_new_session=True)
    phase = {"gateway_start_ns": time.time_ns()}
    try:
        for _ in range(150):
            assert gateway.poll() is None
            try:
                campaign.request(f"http://127.0.0.1:{PORT}/healthz",timeout=1)
                break
            except OSError:
                time.sleep(.2)
        else:
            raise RuntimeError("diagnostic health timeout")
        save("ready.json",dict(engines=engines,groups=groups,old_config_sha256=hashfile(REF/"gateway.yaml"),
            diagnostic_config_sha256=hashfile(config_path),binary_sha256=hashfile(binary),
            old_enforce_binary_sha256=ref["gateway_sha256"],production_binary_sha256=hashfile(DEPLOY/"gateway-latest"),
            baseline_config_sha256=hashfile(DEPLOY/"config/gateway-l3.yaml"),input_sha256=ref["input_sha256"],
            seed_sha256=hashfile(BENCH/"inputs/seed.jsonl"),original_native=ref["native"],aiperf="0.13.0",
            slots=32,batch=8192,production_port=18080,diagnostic_port=PORT,original_mode="enforce",actual_shared_map=False,
            mps=False,live_engine_model="Qwen3.6-27B-INT4",engine_identities_compared=True))
        status("PRIMING")
        phase["seed_enter_ns"] = time.time_ns()
        seeds = campaign.prime(RUN)
        phase["seed_return_ns"] = time.time_ns()
        require_seed_quality(seeds)
        assert len(seeds) == 64
        save("seed-proof.json",dict(total=len(seeds),transport_done=sum(r["done"] and r["status"]==200 for r in seeds),
             oracle_ok=sum(r["oracle_ok"] for r in seeds),stop=sum(r["finish_reasons"]==["stop"] for r in seeds),
             strict_output_contract_passed=True))
        campaign.drained()
        campaign.reset_prefix()
        (RUN/"arm").touch()
        for _ in range(60):
            if (RUN/"arm.ready").exists(): break
            time.sleep(.05)
        else: raise RuntimeError("observer not armed")
        ncfg = {"model":campaign.ALIAS,"tokenizer":"builtin","topology":{"G":{"urls":[f"http://127.0.0.1:{PORT}"],
                "key_env":"RC_BENCH_KEY"}},"native":ref["native"]}
        command=campaign.native.command(ncfg,"G",BENCH/"inputs/main.jsonl",RUN/"native",64,60,20000)
        previous=load(REF/"native/command.json")["argv"]
        assert command[:-1] == previous[:-1] and command[-2] == "--artifact-dir"
        status("MEASURING")
        phase["native_enter_ns"] = time.time_ns()
        outcome=campaign.native.run(ncfg,"G",BENCH/"inputs/main.jsonl",RUN/"native",64,60,20000)
        phase["native_return_ns"] = time.time_ns()
        save("native-outcome.json",outcome)
        assert outcome["returncode"] == 0 and not outcome["error"] and not outcome["cleanup_alive"]
        campaign.drained()
        assert engines == engine_identities()
        phase["drained_ns"] = time.time_ns()
        status("DRAINED",native_arguments_match_except_artifact_dir=True)
    finally:
        if gateway.poll() is None:
            gateway.terminate()
            try: gateway.wait(timeout=30)
            except subprocess.TimeoutExpired: gateway.kill();gateway.wait(timeout=10)
        phase["gateway_exit_ns"] = time.time_ns()
        phase["gateway_exit_code"] = gateway.returncode
        save("phase-times.json", phase)
        save_seed_gates()


if __name__ == "__main__":
    with (HERE/"window.lock").open("a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX|fcntl.LOCK_NB)
        try:
            main()
        except Exception as exc:
            if RUN.is_dir():
                import traceback
                frame=traceback.extract_tb(exc.__traceback__)[-1]
                status("FAILED",error_type=type(exc).__name__,source=Path(frame.filename).name,line=frame.lineno)
            raise
