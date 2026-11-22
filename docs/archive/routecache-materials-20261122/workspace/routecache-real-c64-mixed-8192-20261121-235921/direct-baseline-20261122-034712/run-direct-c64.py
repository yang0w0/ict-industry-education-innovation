import argparse
import concurrent.futures
import json
import os
import re
import subprocess
import time
from pathlib import Path

from run_server_c64 import (
    AIPERF, BASE, INFER, MODEL, ROOT, Processes, allocate, correct_stream,
    file_hash, progress, read, ready, rows, run_arm, save,
)


def origin_env():
    site = INFER.parent.parent / "lib/python3.12/site-packages"
    libraries = {site / "torch/lib"}
    libraries.update(p.parent for p in (site / "nvidia").rglob("*.so*"))
    cuda_home = site / "nvidia/cu13"
    return {
        "VLLM_SERVER_DEV_MODE": "1",
        "VLLM_USE_FLASHINFER_SAMPLER": "0",
        "OMP_NUM_THREADS": "4",
        "MAX_JOBS": "4",
        "LD_LIBRARY_PATH": ":".join(map(str, sorted(libraries))),
        "CUDA_HOME": str(cuda_home),
        "CUDACXX": str(cuda_home / "bin/nvcc"),
        "PATH": os.pathsep.join((str(INFER.parent), str(cuda_home / "bin"), BASE["PATH"])),
    }


def origin_commands(reference, previous, ports, alias):
    commands = []
    for i, port in enumerate(ports):
        cmd = read(reference / "services" / f"origin-{i}-command.json")
        if cmd[:3] != [str(INFER), "serve", str(MODEL)]:
            raise ValueError(f"Unexpected vLLM executable or model for origin {i}")
        for flag, expected in (("--host", "127.0.0.1"), ("--port", str(previous["backend_ports"][i])),
                               ("--served-model-name", alias), ("--max-model-len", "8192")):
            if cmd[cmd.index(flag) + 1] != expected:
                raise ValueError(f"Invalid reference origin {i} {flag}")
        cmd[cmd.index("--port") + 1] = str(port)
        commands.append(cmd)
    return commands


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--reference", type=Path, required=True)
    reference = parser.parse_args().reference
    previous = read(reference / "deployment.json")
    previous_proof = read(reference / "preflight.json")
    plan = read(ROOT / "plan.json")
    for filename, digest in plan["sha256"].items():
        if file_hash(ROOT / filename) != digest or file_hash(reference / filename) != digest:
            raise ValueError(f"Workload digest mismatch: {filename}")
    if file_hash(MODEL / "config.json") != previous["model_config_sha256"]:
        raise ValueError("Model configuration differs from the reference gateway run")
    shards = {path.name: path.stat().st_size for path in MODEL.glob("*.safetensors")}
    if shards != previous["backend_weight_shards"]:
        raise ValueError("Model shard inventory differs from the reference gateway run")
    if not AIPERF.is_file():
        raise FileNotFoundError(AIPERF)
    gpu_info = subprocess.check_output(
        ["nvidia-smi", "--query-gpu=index,memory.total,memory.used", "--format=csv,noheader,nounits"], text=True
    )
    idle = [i for i, total, used in (map(int, line.split(",")) for line in gpu_info.splitlines())
            if total >= 30000 and used < 256]
    preferred = previous["backend_gpus"]
    if len(preferred) != 4 or len(idle) < 4:
        raise ValueError(f"Four matching idle GPUs needed, available={idle}")
    gpus = sorted(idle, key=lambda i: (i not in preferred, i))[:4]
    ports = allocate(4)
    alias = plan["model_alias"]
    commands = origin_commands(reference, previous, ports, alias)
    boot, direct = ROOT / "services", ROOT / "direct"
    boot.mkdir()
    direct.mkdir()
    identity = {k: previous[k] for k in ("context_limit", "tensor_parallel_size", "max_num_seqs",
                                         "max_num_batched_tokens", "gpu_memory_utilization", "model_config_sha256",
                                         "backend_weight_shards")}
    save(ROOT / "deployment.json", {
        **identity, "baseline": "four direct vLLM replicas, round robin",
        "benchmark_arms": ["direct"], "backend_ports": ports, "backend_gpus": gpus,
        "reference_backend_gpus": preferred, "reference_gateway_run": reference.name,
        "reference_gateway_sha256": previous["gateway_sha256"], "workload_sha256": plan["sha256"],
    })
    seeds = list(rows(ROOT / "warmup.jsonl"))
    book = {row["session_id"]: row["expected_answer"] for row in rows(ROOT / "labels.jsonl") if row["kind"] == "warmup"}
    env = origin_env()
    progress("services_starting", gpus=gpus, backend_ports=ports)
    with Processes() as owned:
        origins = []
        for i, (gpu, cmd) in enumerate(zip(gpus, commands, strict=True)):
            origins.append(owned.spawn(boot, f"origin-{i}", cmd, {**env, "CUDA_VISIBLE_DEVICES": str(gpu)}))
            time.sleep(1)
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            models = list(pool.map(lambda pair: json.loads(ready(pair[0], "v1/models", pair[1], 480)[1]),
                                   zip(ports, origins, strict=True)))
        for result in models:
            if not any(model["id"] == alias and model.get("max_model_len") == 8192 for model in result["data"]):
                raise ValueError("Direct vLLM context or model alias does not match")
        capacities = []
        for i in range(len(ports)):
            log = (boot / f"origin-{i}.log").read_text(encoding="utf-8", errors="replace")
            match = re.search(r"GPU KV cache size: ([0-9,]+) tokens", log)
            if match is None:
                raise ValueError(f"Origin {i} did not report GPU KV cache capacity")
            capacities.append(int(match[1].replace(",", "")))
        if capacities != previous_proof["kv_capacity_tokens_by_replica"]:
            raise ValueError(f"GPU KV cache capacity differs from reference: {capacities}")
        smoke = [correct_stream(port, seeds[0], book[seeds[0]["session_id"]]) for port in ports]
        save(ROOT / "preflight.json", {"models": models, "context_limit": 8192,
             "kv_capacity_tokens_by_replica": capacities, "backend_smoke": smoke})
        progress("preflight_passed", backend_replicas=4, context=8192, kv_capacity_tokens_by_replica=capacities)
        run_arm(owned, direct, "direct", plan, ports, ports, seeds, book)
    progress("benchmark_finished")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        progress("failed", error_type=type(exc).__name__, error=str(exc))
        raise
