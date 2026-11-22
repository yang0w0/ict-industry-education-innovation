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

historical = root.parent / "routecache-rerank-slot64-20261119-140248"
previous_receipt = read(historical / "measurement.json")

with job_lock():
    guard()
    startup = snapshots(2048)
    save(root/"engines-before.json",startup)
    try:
        data = root/"data"
        data.mkdir()
        for filename in ("gateway.json","seeds.json","labels.jsonl","workload.jsonl"):
            shutil.copyfile(historical/"data"/filename,data/filename)
        frozen = asset_digests(data/"gateway.json")
        if frozen != previous_receipt["gateway_assets_sha256"]:
            raise RuntimeError("current benchmark assets differ from the earlier pair")
        engine_pin = config_hash(stable_config(startup))
        if engine_pin != previous_receipt["engine_config_sha256"]:
            raise RuntimeError("current engine config differs from the earlier pair")
        old_runner = (historical/"s64/run.py").read_text(encoding="utf-8")
        new_runner = (root/"run.py").read_text(encoding="utf-8")
        if old_runner.count("slots not in (16,64)")!=1 or old_runner.replace(
            "slots not in (16,64)","slots not in (16,32,64)"
        )!=new_runner:
            raise RuntimeError("runner differences beyond accepting 32 slots")
        if digest(root/"cuda_reranker.py") != digest(historical/"s64/cuda_reranker.py"):
            raise RuntimeError("CUDA reranker command helper changed")
        save(root/"measurement.json",{
            "credential_source":"Existing authenticated JupyterLab browser session on instance 394",
            "host_model":model, "gpu2_reranker":pin,
            "references":str(historical),
            "gateway_assets_sha256":frozen,
            "engine_config_sha256":engine_pin,
            "go_l3_max_concurrent_queries":previous_receipt["go_l3_max_concurrent_queries"],
            "qwen_max_num_batched_tokens":2048,
            "llama_fixed":previous_receipt["llama_fixed"],
            "runner_reference_sha256":digest(historical/"s64/run.py"),
            "runner_sha256":digest(root/"run.py"),
            "runner_delta":"allow 32 in the input guard",
            "concurrency":64,"seconds":60,"arm_order":[32],
            "embedding":"CPU; microbatch off",
        })
        guard()
        same_engine(startup,snapshots(2048))
        loc=stage(32)
        stamp("START 32 slots")
        with (loc/"run.log").open("w",encoding="utf-8") as log:
            status=subprocess.run([str(loc/".aiperf/bin/python"),"-B","run.py","G"],
                cwd=loc,stdout=log,stderr=subprocess.STDOUT,timeout=325,check=False)
        (loc/"exit-code").write_text(f"{status.returncode}\n",encoding="utf-8")
        if status.returncode != 0:
            raise RuntimeError(f"32-slot benchmark exited {status.returncode}")
        if asset_digests(data/"gateway.json") != frozen:
            raise RuntimeError("benchmark assets changed during the window")
        stamp("DONE 32 slots")
    finally:
        guard()
        after=snapshots(2048)
        same_engine(startup,after)
        save(root/"engines-after.json",after)
        stamp("All four Qwen health endpoints pass; experiment ports free.")
