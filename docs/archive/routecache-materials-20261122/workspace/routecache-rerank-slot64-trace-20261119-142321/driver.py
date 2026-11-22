import hashlib
import json
from pathlib import Path
import shutil
import subprocess

from common import (
    asset_pins, digest, guard, job_lock, model, pin, read, root, save,
    snapshots, stable_config, stamp,
)

reference = root.parent / "routecache-token-budget-20261119-131927"
live_source = reference / "b2048"
reference_cuda = read(live_source / "G" / "reranker-cuda.json")
runtime_tools = root.parent / "routecache-int4-c64-gpu-rerank-20261119" / "tools"
runtime_assets = {
    "llama_cuda": Path((runtime_tools / "llama-cuda.path").read_text().strip()).resolve(),
    "reranker_model": live_source / "models" / "bge-reranker-base-q4_k_m.gguf",
    "llama_cpu": Path((live_source / "tools/llama.path").read_text().strip()).resolve(),
    "embedding_model": live_source / "models/bge-small-zh-v1.5-f16.gguf",
    "qdrant": Path((live_source / "tools/qdrant.path").read_text().strip()).resolve(),
}

def asset_digests(config_path):
    return {k: digest(v) for k,v in {
        "gateway": live_source / "gateway", "gateway_config": config_path,
        "workload": root / "data/workload.jsonl", "labels": root / "data/labels.jsonl",
        "seeds": root / "data/seeds.json",
        "embedding_batch_adapter": live_source / "embedding-batch-linux-amd64",
        **runtime_assets,
    }.items()}

def config_hash(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":")).encode()).hexdigest()

def stage(slots):
    loc = root / f"s{slots}"
    loc.mkdir()
    for filename in ("gateway","models","tools",".aiperf","hf-cache","embedding-batch-linux-amd64"):
        (loc / filename).symlink_to(live_source / filename)
    for filename in ("workload.jsonl","labels.jsonl","seeds.json","gateway.json"):
        (loc / filename).symlink_to(root/"data"/filename)
    for filename in ("run.py","cuda_reranker.py"):
        shutil.copyfile(root/filename,loc/filename)
    (loc/"slot-count").write_text(f"{slots}\n",encoding="utf-8")
    (loc/"batch-mode").write_text("off\n",encoding="utf-8")
    (loc/"concurrency").write_text("64\n",encoding="utf-8")
    (loc/"reranker-gpu.uuid").write_text(pin+"\n",encoding="utf-8")
    return loc

def same_engine(before, after):
    if stable_config(before) != stable_config(after):
        raise RuntimeError("Qwen launch or static runtime config drift")
    def identities(rows):
        return [(row["api_pid"],row["engine_pid"],row["kv_gpu_blocks"]) for row in rows]
    if identities(before) != identities(after):
        raise RuntimeError("Qwen replica process identity or KV capacity drift")

with job_lock():
    guard()
    peer = root.parent / "routecache-rerank-ub128-20261119"
    for required in ("comparison.json", "engines-after.json"):
        if not (peer / required).is_file():
            raise RuntimeError(f"waiting for ub128 completion receipt {required}")
    startup = snapshots(2048)
    peer_engines = read(peer / "engines-after.json")
    same_engine(startup, peer_engines)
    cuda_pids = {str(row[key]) for row in startup for key in ("api_pid", "engine_pid")}
    compute = subprocess.check_output(["nvidia-smi", "--query-compute-apps=gpu_uuid,pid",
        "--format=csv,noheader,nounits"], text=True)
    gpu2_owners = []
    for line in compute.splitlines():
        if not line.strip():
            continue
        uuid, pid = (item.strip() for item in line.split(",", 1))
        if uuid == pin:
            gpu2_owners.append(pid)
    if not gpu2_owners or not set(gpu2_owners) <= cuda_pids:
        raise RuntimeError(f"GPU2 is not released to the verified Qwen engine: {gpu2_owners}")
    save(root/"prelaunch-gate.json", {"peer_receipts": ["comparison.json", "engines-after.json"],
        "gpu2_owner_pids": gpu2_owners, "performance_lock_acquired": True, "ports_free": True,
        "qwen_budget": 2048, "qwen_replicas_idle": len(startup)})
    save(root/"engines-before.json",startup)
    try:
        data = root/"data"
        shutil.copytree(reference/"data",data)
        original = data/"gateway.json"
        frozen = asset_digests(original)
        for name,key in (("gateway","gateway"),("gateway_config","gateway.json"),
                         ("workload","workload.jsonl"),("seeds","seeds.json"),
                         ("embedding_batch_adapter","embedding-batch-linux-amd64")):
            if frozen[name] != asset_pins[key]:
                raise RuntimeError(f"unexpected reference input hash {name}")
        if (frozen["llama_cuda"],frozen["reranker_model"]) != (
            reference_cuda["binary_sha256"],reference_cuda["model_sha256"]
        ):
            raise RuntimeError("reranker CUDA binary/model drift")
        current = read(original)
        if current["cache"]["l3"]["max_concurrent_queries"] != 16:
            raise RuntimeError("unexpected L3 admission limit")
        shutil.copyfile(original,data/"gateway-original.json")
        current["metrics"].setdefault("latency_phases",{})["enabled"] = True
        save(original,current)
        fixed = asset_digests(original)
        expected = read(root/"expected-pins.json")
        if (fixed != expected["gateway_assets_sha256"] or
                config_hash(stable_config(startup)) != expected["engine_config_sha256"] or
                current["cache"]["l3"]["max_concurrent_queries"] != expected["go_l3_max_concurrent_queries"]):
            raise RuntimeError("configuration differs from historical 64-slot run")
        save(root/"measurement.json",{
            "credential_source":"Existing authenticated JupyterLab browser session on instance 394",
            "host_model":model, "gpu2_reranker":pin,
            "references":"routecache-token-budget-20261119-131927/b2048; routecache-rerank-timing-20261119",
            "baseline_strategy":"comparison against the historical uninstrumented 64-slot arm",
            "instrumentation":{"logger_verbosity":3,"cupti":"Activity API without replay","trace_sha256":digest(root/"trace.so")},
            "gateway_assets_sha256":fixed, "original_gateway_config_sha256":frozen["gateway_config"],
            "engine_config_sha256":config_hash(stable_config(startup)),
            "routechange":"None. Same RouteCache binary and unchanged routing/caches/Go concurrency settings. Latency phases and per-RPC timing enabled in both arms.",
            "concurrency":64,"seconds":60,"arm_order":[64],
            "llama_fixed":{"n_batch":512,"n_ubatch":512,"per_slot_context":256,"threads":16,"batch_threads":16},
            "embedding":"CPU; microbatch off","qwen_max_num_batched_tokens":2048,
            "go_l3_max_concurrent_queries":current["cache"]["l3"]["max_concurrent_queries"],
        })
        for slots in (64,):
            guard()
            before = snapshots(2048)
            same_engine(startup,before)
            if asset_digests(original) != fixed:
                raise RuntimeError("benchmark assets changed")
            loc = stage(slots)
            save(loc/"before-engines.json",before)
            stamp(f"START {slots} slots")
            with (loc/"run.log").open("w",encoding="utf-8") as log:
                status = subprocess.run([str(loc/".aiperf/bin/python"),"-B","run.py","G"],
                    cwd=loc,stdout=log,stderr=subprocess.STDOUT,timeout=325,check=False)
            (loc/"exit-code").write_text(f"{status.returncode}\n",encoding="utf-8")
            guard()
            after = snapshots(2048)
            same_engine(startup,after)
            save(loc/"after-engines.json",after)
            if status.returncode != 0:
                raise RuntimeError(f"{slots} slot measurement exit {status.returncode}")
            if asset_digests(original) != fixed:
                raise RuntimeError("benchmark assets changed")
            stamp(f"DONE {slots} slots")
    finally:
        guard()
        after = snapshots(2048)
        same_engine(startup,after)
        save(root/"engines-after.json",after)
        stamp("All four Qwen health endpoints pass; experiment ports free.")
