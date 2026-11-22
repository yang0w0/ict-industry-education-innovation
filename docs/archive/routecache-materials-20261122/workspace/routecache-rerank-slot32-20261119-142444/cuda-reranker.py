"""llama.cpp CUDA reranker command and startup checks shared by the C64 runner and local smoke."""

import math
import os
import re
import subprocess
from pathlib import Path


def check_cuda(binary: Path, device: str) -> tuple[dict[str, str], str]:
    if not re.fullmatch(r"[0-9]+|GPU-[A-Fa-f0-9-]+", device):
        raise ValueError("select one GPU by physical index or GPU UUID")
    env = {key: value for key, value in os.environ.items() if not key.startswith("LLAMA_ARG_")}
    env.update(CUDA_VISIBLE_DEVICES=device, CUDA_DEVICE_ORDER="PCI_BUS_ID")
    result = subprocess.run(
        [str(binary), "--list-devices"], env=env, cwd=binary.parent, timeout=15,
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
    )
    cuda = re.search(r"^\s*CUDA0:\s*(.+)$", result.stdout + "\n" + result.stderr, re.MULTILINE)
    if result.returncode != 0 or cuda is None:
        raise RuntimeError("the selected llama-server cannot see the requested CUDA device")
    return env, cuda[1].split(" (", 1)[0].strip()


def reranker_command(binary: Path, model: Path, port: int, *, verbosity: int = 4, slots: int = 16) -> list[str]:
    return [
        str(binary), "-m", str(model), "--port", str(port), "--host", "127.0.0.1",
        "--no-webui", "--reranking", "--device", "CUDA0", "-ngl", "all", "--fit", "off", "-lv", str(verbosity),
        "-t", "16", "-tb", "16", "-c", str(256 * slots), "-np", str(slots),
    ]


def offload_proof(log: Path, port: int) -> dict:
    text = log.read_text("utf-8", errors="replace")
    layers = re.search(r"\boffloaded\s+(\d+)/(\d+) layers to GPU\b", text)
    model_buffer = re.search(r"\bCUDA0 model buffer size\s*=\s*([\d.]+) MiB", text)
    compute_buffer = re.search(r"\bCUDA0 compute buffer size\s*=\s*([\d.]+) MiB", text)
    if (not layers or int(layers[1]) == 0 or layers[1] != layers[2] or not model_buffer
            or not compute_buffer or float(model_buffer[1]) <= 0 or float(compute_buffer[1]) <= 0):
        raise RuntimeError("reranker did not log full GPU offload and nonzero CUDA model and compute buffers")
    if not re.search(rf"\blistening on http://127\.0\.0\.1:{port}\b", text):
        raise RuntimeError("the CUDA reranker did not bind the expected loopback port")
    return {
        "offloaded_layers": int(layers[1]),
        "layers": int(layers[2]),
        "cuda_model_mib": float(model_buffer[1]),
        "cuda_compute_mib": float(compute_buffer[1]),
    }


def validate_scores(response: dict | list, documents: int) -> dict[int, float]:
    rows = response.get("results") if isinstance(response, dict) else response
    if not isinstance(rows, list) or len(rows) != documents:
        raise RuntimeError("invalid reranker response length")
    scores = {}
    for row in rows:
        index = row.get("index")
        score = row.get("relevance_score", row.get("score"))
        if type(index) is not int or type(score) not in (int, float) or not math.isfinite(score):
            raise RuntimeError("invalid reranker candidate index or score")
        scores[index] = score
    if set(scores) != set(range(documents)):
        raise RuntimeError("missing or duplicate reranker candidate index")
    return scores


def cuda_process_memory(device: str, pid: int) -> int:
    apps = subprocess.check_output([
        "nvidia-smi", "-i", device, "--query-compute-apps=pid,used_gpu_memory",
        "--format=csv,noheader,nounits",
    ], text=True, timeout=10)
    for row in apps.splitlines():
        fields = [value.strip() for value in row.split(",")]
        if len(fields) == 2 and fields[0] == str(pid) and fields[1].isdecimal() and int(fields[1]) > 0:
            return int(fields[1])
    raise RuntimeError("the measured reranker process has no allocation on the selected GPU")
