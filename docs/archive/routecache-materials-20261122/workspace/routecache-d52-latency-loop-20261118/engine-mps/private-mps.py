"""Job-scoped D52 MPS lifecycle and evidence. Call under the existing performance lock."""
import contextlib
import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
import time

import psutil

SEALED = {"manage_d52": "eaa1d37f05e356599fdde9de54a1ff320c4900c5e5549e6315897cb64b73132d",
          "mps_control": "84694a52e6707ec84670abb9dfbd352c8e0219b33dfcbcbf14abed7f99dee6e4"}
CARD = {"vllm-19011": 0, "vllm-19012": 0, "vllm-19013": 1, "vllm-19014": 1,
        "embedding": 0, "reranker": 1}
UUID = re.compile(r"GPU-[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}")


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def sealed(name):
    path = Path(__file__).with_name("_sealed_" + name + ".py")
    require(hashlib.sha256(path.read_bytes()).hexdigest() == SEALED[name], "Sealed dependency changed")
    spec = importlib.util.spec_from_file_location("_rc_" + name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def runtime_for_job(runtime, job_root, uuids, mode):
    require(mode in ("control", "mps"), "Unknown engine mode")
    root = Path(job_root)
    require(root.is_absolute() and root == root.resolve(), "Job root must be canonical")
    require(len(set(uuids)) == len(uuids) == 2 and all(UUID.fullmatch(u) for u in uuids), "Invalid physical UUIDs")
    require(list(uuids) == runtime["gpu_uuids"] and not runtime.get("mps", {}).get("enabled"), "Base runtime differs")
    require(not any(k.startswith("CUDA_MPS_") for k in os.environ), "Inherited CUDA MPS options")
    cfg = copy.deepcopy(runtime)
    services = cfg["services"]
    require(len(services) == 7 and {s["name"] for s in services} == {*CARD, "qdrant"}, "Unexpected support services")
    mps = {"enabled": True, "pipe": str(root/"mps"/"pipe"), "logs": str(root/"mps"/"logs")}
    for s in services:
        name, env, args = s["name"], s["env"], s["args"]
        require(not any(k.startswith("CUDA_MPS_") for k in env), "Base service has MPS overrides")
        if name not in CARD:
            continue
        idx = CARD[name]
        require(env.get("CUDA_VISIBLE_DEVICES") in (str(idx), uuids[idx]), "Unexpected base physical placement")
        if name.startswith("vllm-"):
            require(name == "vllm-" + str(s["port"]), "Model service/port mismatch")
            for key, val in (("--max-num-seqs", "32"), ("--max-model-len", "32768"), ("--max-num-batched-tokens", "8192")):
                require(args.count(key) == 1 and args[args.index(key)+1] == val, "Native model settings differ")
        if mode == "mps":
            # vLLM 0.23 parses its visible device as an integer. The private
            # controller exposes these two UUIDs in physical ordinal order.
            visible = str(idx) if name.startswith("vllm-") else uuids[idx]
            env.update(CUDA_VISIBLE_DEVICES=visible, CUDA_MPS_PIPE_DIRECTORY=mps["pipe"],
                       CUDA_MPS_LOG_DIRECTORY=mps["logs"])
    if mode == "mps":
        cfg["mps"] = mps
    return cfg


def parse_ps(table, uuids):
    lines = [s.split() for s in table.splitlines() if s.strip()]
    require(lines and lines[0][:6] == ["PID", "ID", "SERVER", "DEVICE", "NAMESPACE", "COMMAND"],
            "Unrecognized MPS ps header")
    found = {}
    for row in lines[1:]:
        require(len(row)>=6 and all(row[i].isdigit() for i in (0, 1, 2, 4)), "Malformed MPS ps record")
        client, server, namespace = (int(row[n]) for n in (0, 2, 4))
        matches = [u for u in uuids if u.lower().startswith(row[3].lower())]
        require(row[3].lower().startswith("gpu-") and len(matches)==1, "Ambiguous or unknown MPS device")
        key = (server, client)
        require(key not in found or found[key]==(matches[0],namespace), "Client spans different devices/namespaces")
        found[key] = (matches[0], namespace)
    return found


def namespace(pid):
    return (Path("/proc") / str(pid) / "ns/pid").stat().st_ino


def smi_aliases(pid):
    # NVML may return the outer PID in a container. Use the process's recorded hierarchy.
    fields = (Path("/proc")/str(pid)/"status").read_text().splitlines()
    chain = [int(v) for row in fields if row.startswith("NSpid:") for v in row.split()[1:]]
    return {pid, *chain}


def verify_compute_rows(raw, servers, bindings, uuids, aliases=smi_aliases):
    require(raw["exit"] == 0, "GPU compute inventory unavailable")
    owners = {pid: aliases(pid) for pid in {*servers, *(pid for _,pid in bindings)}}
    seen = set()
    for line in raw["rows"]:
        fields = [f.strip() for f in line.split(",")]
        require(len(fields)>=2 and fields[1].isdigit() and fields[0] in uuids, "Invalid GPU compute row")
        card, reported = fields[0], int(fields[1])
        pids = [p for p,ids in owners.items() if reported in ids]
        require(len(pids)==1, "Foreign or ambiguous GPU compute PID")
        pid = pids[0]
        require(pid in servers or any(c==pid and b[0]==card for (_,c),b in bindings.items()),
                "Direct compute PID attached to unexpected GPU")
        seen.add(card)
    require(seen == set(uuids), "Compute inventory does not confirm both GPUs")


class JobMPS:
    def __init__(self, root, runtime, base):
        self.root = Path(root)
        self.cfg = runtime
        self.base = base
        self.marker = self.root/"mps-owner.json"
        if runtime.get("mps", {}).get("enabled"):
            require(runtime["mps"] == {"enabled":True, "pipe":str(self.root/"mps"/"pipe"),
                                       "logs":str(self.root/"mps"/"logs")}, "MPS paths escape this job")

    def write_record(self, path, value):
        with tempfile.NamedTemporaryFile(mode="w", dir=self.root, delete=False) as stream:
            tmp = Path(stream.name)
            json.dump(value, stream)
            stream.flush()
            os.fsync(stream.fileno())
        try:
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)

    def client_records(self):
        path = self.root/"mps-client-owners.json"
        return json.loads(path.read_bytes()) if path.exists() else {}

    def controller(self):
        proc = self.base.controller(self.cfg)
        if proc is None:
            return None
        require(self.marker.is_file() and not self.marker.is_symlink(), "Missing private controller receipt")
        owner = json.loads(self.marker.read_bytes())
        require(owner["pipe"]==self.cfg["mps"]["pipe"] and owner["gpu_uuids"]==self.cfg["gpu_uuids"],
                "Controller receipt belongs to another job")
        require(proc.create_time() >= owner["started"] - 2 and namespace(proc.pid)==namespace(os.getpid()) and
                proc.environ().get("CUDA_VISIBLE_DEVICES")==",".join(self.cfg["gpu_uuids"]),
                "Controller lifetime or namespace mismatch")
        identity = [proc.pid,proc.create_time()]
        require(owner["controller"] in (None,identity), "Controller identity changed")
        if owner["controller"] is None:
            owner["controller"] = identity
            self.write_record(self.marker, owner)
        return proc

    def start(self, cfg):
        if not cfg.get("mps", {}).get("enabled"):
            return
        require(self.root.is_dir() and not self.root.is_symlink() and self.root.stat().st_uid == os.geteuid(),
                "Unexpected private job owner")
        require(stat.S_IMODE(self.root.stat().st_mode)&0o022 == 0, "Job root is writable by other users")
        require(not self.marker.exists() and not self.marker.is_symlink(), "This private MPS job has already started")
        (self.root/"mps").mkdir(mode=0o700, exist_ok=False)
        for path in (cfg["mps"]["pipe"], cfg["mps"]["logs"]):
            Path(path).mkdir(mode=0o700, exist_ok=False)
        self.write_record(self.marker, {"pipe":cfg["mps"]["pipe"], "gpu_uuids":cfg["gpu_uuids"], "started":time.time(),
                          "controller":None})
        try:
            self.base.start(cfg)
        finally:
            self.controller()

    def inspect(self, rows, full):
        ctrl = self.controller()
        require(ctrl is not None, "Private controller is absent")
        cfg = self.cfg
        servers = self.base.pids(self.base.control(cfg, "get_server_list"))
        for pid in servers:
            proc = psutil.Process(pid)
            require(Path(proc.cmdline()[0]).name == "nvidia-cuda-mps-server" and
                    proc.environ().get("CUDA_MPS_PIPE_DIRECTORY")==cfg["mps"]["pipe"] and
                    namespace(pid)==namespace(ctrl.pid), "Unexpected private MPS server")
        active = set(self.base.clients(cfg))
        bindings = parse_ps(self.base.control(cfg, "ps"), cfg["gpu_uuids"]) if active else {}
        require(set(bindings)==active and all(s in servers for s,_ in bindings), "MPS client views disagree")
        trees = {r["name"]: self.base.owned_pids([r]) for r in rows if r["name"] in CARD}
        services = {name: [] for name in CARD}
        previous = self.client_records()
        recorded = {}
        for (server,pid),(gpu,ns) in sorted(bindings.items()):
            names = [name for name,tree in trees.items() if pid in tree]
            proc = psutil.Process(pid)
            key = str(pid)
            old = previous.get(key,{})
            fingerprint = {"pid":pid,"birth":proc.create_time(),"server":server,"gpu":gpu,
                           "server_birth":psutil.Process(server).create_time(),"controller":[ctrl.pid,ctrl.create_time()]}
            matches_record = all(old.get(k)==v for k,v in fingerprint.items())
            if not full and not names and matches_record and old.get("service") in CARD:
                names = [old["service"]]
            require(len(names)==1 and ns==namespace(pid)==namespace(ctrl.pid), "Foreign MPS client")
            name = names[0]
            env = proc.environ()
            source = "client"
            if not env and name.startswith("vllm-"):
                if pid in trees.get(name, set()):
                    row = next(r for r in rows if r["name"] == name)
                    parent = psutil.Process(row["pid"])
                    require(parent.create_time() == row["created"], "Model service PID changed")
                    env = parent.environ()
                    source = "service_parent"
                elif not full and matches_record and old.get("environment_source") == "service_parent":
                    # The same private controller still lists the previously verified
                    # orphan by physical GPU, server/client PID and both birth times.
                    env = {"CUDA_MPS_PIPE_DIRECTORY": cfg["mps"]["pipe"]}
                    source = "service_parent"
            require(env.get("CUDA_MPS_PIPE_DIRECTORY")==cfg["mps"]["pipe"], "Client outside private pipe")
            if full:
                visible = next(s["env"]["CUDA_VISIBLE_DEVICES"] for s in cfg["services"] if s["name"]==name)
                require(gpu == cfg["gpu_uuids"][CARD[name]] and env.get("CUDA_VISIBLE_DEVICES")==visible,
                        "MPS client placed on wrong physical GPU")
            services[name].append({"pid":pid,"birth":proc.create_time(),"server":server,"gpu":gpu,"environment_source":source})
            recorded[key] = dict(fingerprint,service=name,environment_source=source,terminated=matches_record and old.get("terminated",False))
        if full:
            require(all(services.values()), "A GPU service is not an active MPS client")
            require(self.base.control(cfg,"get_default_active_thread_percentage")=="100" and
                    all(self.base.control(cfg,f"get_active_thread_percentage {p}")=="100" for p in servers),
                    "MPS active thread percentage changed")
        if any(previous.get(k) != v for k,v in recorded.items()):
            self.write_record(self.root/"mps-client-owners.json", dict(previous, **recorded))
        return services, servers, bindings

    def verify(self, cfg, rows):
        services, servers, _ = self.inspect(rows, full=True)
        return {"controller":[self.controller().pid,self.controller().create_time()],
                "servers":sorted((pid,psutil.Process(pid).create_time()) for pid in servers),
                "services":services,"active_thread_percentage":100}

    def terminate_owned(self, cfg, rows):
        if not cfg.get("mps", {}).get("enabled") or not self.controller():
            return
        services, _, initial = self.inspect(rows, full=False)
        births = {i["pid"]: i["birth"] for clients in services.values() for i in clients}
        for server,pid in sorted(initial):
            _, _, current = self.inspect(rows, full=False)
            require(set(current)<=set(initial), "Clients changed during teardown")
            if (server,pid) in current:
                require(psutil.Process(pid).create_time()==births[pid], "Reused MPS client PID")
                remembered = self.client_records()
                if not remembered[str(pid)]["terminated"]:
                    require(self.base.control(cfg,f"terminate_client {server} {pid}")=="0", "Client termination failed")
                    remembered[str(pid)]["terminated"] = True
                    self.write_record(self.root/"mps-client-owners.json", remembered)

    def stop(self, cfg):
        if not cfg.get("mps", {}).get("enabled") or not self.controller():
            return
        _, _, remaining = self.inspect([], full=False)
        remembered = self.client_records()
        require(all(remembered[str(pid)]["terminated"] for _,pid in remaining), "Active MPS clients lack termination receipts")
        for row in remembered.values():
            if not row["terminated"]:
                continue
            try:
                proc = psutil.Process(row["pid"])
                if proc.create_time()!=row["birth"] or proc.status()==psutil.STATUS_ZOMBIE:
                    continue
                require(proc.environ().get("CUDA_MPS_PIPE_DIRECTORY")==cfg["mps"]["pipe"], "Orphan client pipe changed")
                proc.terminate()
                try:
                    proc.wait(5)
                except psutil.TimeoutExpired:
                    proc.kill()
                    proc.wait(5)
            except psutil.NoSuchProcess:
                pass
        require(not self.base.clients(cfg), "Clients still active before controller shutdown")
        self.base.stop(cfg)
        require(self.controller() is None, "Private controller remains")

    def engine_receipt(self, campaign, rows, gpu_clients):
        engines = campaign.engines()
        require(len(engines)==4 and {e["port"] for e in engines}=={19011,19012,19013,19014}, "Missing inference port")
        for engine in engines:
            name = "vllm-"+str(engine["port"])
            service, = [s for s in self.cfg["services"] if s["name"]==name]
            row, = [r for r in rows if r["name"]==name]
            require(engine["pid"] in self.base.owned_pids([row]) and
                    engine["create_time"]==psutil.Process(engine["pid"]).create_time() and
                    engine["args"]==service["args"] and engine["gpu"]==service["env"]["CUDA_VISIBLE_DEVICES"],
                    "Inference launcher identity/configuration mismatch")
        services,servers,bindings = self.inspect(rows,full=True)
        verify_compute_rows(gpu_clients,servers,bindings,self.cfg["gpu_uuids"])
        return {"engines":engines,"controller":[self.controller().pid,self.controller().create_time()],
                "servers":sorted([pid,psutil.Process(pid).create_time()] for pid in servers),"services":services}


@contextlib.contextmanager
def lifecycle(runtime, job_root):
    """Yield the sealed manager and guard for start, pre/post pair checks, and cleanup."""
    manager = sealed("manage_d52")
    manager.R = Path(job_root)
    controller_module = sealed("mps_control")
    adapter = JobMPS(job_root, runtime, controller_module)
    control_command = controller_module.control

    def observed_control(cfg, command):
        reply = control_command(cfg, command)
        if command == "get_default_active_thread_percentage" or command.startswith("get_active_thread_percentage "):
            adapter.write_record(adapter.root / "mps-percentage-reply.json",
                                 {"command": command, "reply": reply[:192]})
            if re.fullmatch(r"100(?:\.0+)?%?", reply.strip()):
                return "100"
        return reply

    controller_module.control = observed_control
    prior = sys.modules.get("mps_control")
    sys.modules["mps_control"] = adapter
    try:
        yield manager, adapter
    finally:
        if prior is None:
            sys.modules.pop("mps_control",None)
        else:
            sys.modules["mps_control"] = prior


def compare_pairs(control, treatment, control_plan, treatment_plan, control_cfg, treatment_cfg, root):
    """Comparison of completed D/G pairs; failed performance gates remain visible."""
    expected = runtime_for_job(control_cfg, root, control_cfg["gpu_uuids"], "mps")
    require(expected == treatment_cfg, "Additional service or hardware variable")
    return compare_measurements(control, treatment, control_plan, treatment_plan)


def compare_measurements(control, treatment, control_plan, treatment_plan):
    for key in ("input_sha256","input_hashes","gateway_sha256","protocol_id","seed_protocol","levels","repeats","seconds","overlay"):
        require(key in control_plan and control_plan[key]==treatment_plan[key], "Different campaign field: "+key)
    for key in ("concurrency","repeat","protocol_id"):
        require(key in control and control[key]==treatment[key], "Pair identity differs: "+key)
    require(control["protocol_id"]==control_plan["protocol_id"] and control["concurrency"] in control_plan["levels"],
            "Results do not belong to registered protocol/rung")
    columns = ("ttft_p99_ms","origin_tpot_mean_ms","origin_tpot_p99_ms","rps")
    summary = {}
    for mode, pair in (("control",control),("mps",treatment)):
        require(all(pair["checks"][k] for k in ("same_engine_processes","complete_records","valid_measurements",
                                                "full_concurrency","zero_transport_failures","seed_and_reuse_quality","all_reuse_measured")),
                "Invalid D/G pair in "+mode)
        direct,gateway = pair["D"],pair["G"]
        require(all(direct[k]>0 and gateway[k]>0 for k in columns),"Nonpositive raw metric")
        calculated = {"ttft_p99_40pct":gateway["ttft_p99_ms"]<=.60*direct["ttft_p99_ms"],
                      "origin_tpot_mean_30pct":gateway["origin_tpot_mean_ms"]<=.70*direct["origin_tpot_mean_ms"],
                      "origin_tpot_p99_not_worse":gateway["origin_tpot_p99_ms"]<=direct["origin_tpot_p99_ms"],
                      "rps_not_worse":gateway["rps"]>=direct["rps"]}
        require(all(pair["checks"].get(k)==value for k,value in calculated.items()),"Performance/matrix gate mismatch")
        summary[mode] = {"D":{k:pair["D"][k] for k in columns},"G":{k:pair["G"][k] for k in columns},
                         "checks":pair["checks"],"target_met":all(pair["checks"].values()),
                         "ttft_p99_gain":1-pair["G"]["ttft_p99_ms"]/pair["D"]["ttft_p99_ms"],
                         "origin_tpot_mean_gain":1-pair["G"]["origin_tpot_mean_ms"]/pair["D"]["origin_tpot_mean_ms"]}
    return summary
