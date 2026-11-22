import concurrent.futures
import json
import os
import pathlib
import stat
import subprocess
import urllib.request

out = {"uid": os.geteuid(), "device_nodes": [], "gpu_paths": {}, "gpu_visibility": {k: os.environ.get(k) for k in ["NVIDIA_VISIBLE_DEVICES", "CUDA_VISIBLE_DEVICES"]}, "network": {}}
out["device_nodes"] = [{"path": str(p), "mode": oct(p.stat().st_mode)} for p in pathlib.Path("/dev").glob("nvidia*")]
for name in ["/usr/bin/nvidia-smi", "/bin/nvidia-smi", "/usr/local/nvidia/bin/nvidia-smi", "/proc/driver/nvidia/gpus"]:
    p = pathlib.Path(name)
    try:
        s = p.stat()
        out["gpu_paths"][name] = {"mode": oct(stat.S_IMODE(s.st_mode)), "uid": s.st_uid, "executable": os.access(p, os.X_OK)}
        if p.is_file() and os.access(p, os.X_OK):
            r = subprocess.run([str(p), "-L"], capture_output=True, text=True, timeout=10)
            out["gpu_paths"][name].update(exit=r.returncode, stdout=r.stdout, stderr=r.stderr)
    except OSError as e:
        out["gpu_paths"][name] = {"error": str(e)}

def probe(url):
    try:
        with urllib.request.urlopen(url, timeout=15) as response:
            return {"status": response.status, "head": response.read(80).decode(errors="replace")}
    except Exception as e:
        return {"error": str(e)}

urls = ["https://hf-mirror.com/GotoAI-Inc/Qwen3.6-27B-W4A16/resolve/60e136a88dd52cb1a47958d91e5f4ae3624def24/config.json", "https://huggingface.co/GotoAI-Inc/Qwen3.6-27B-W4A16/resolve/60e136a88dd52cb1a47958d91e5f4ae3624def24/config.json", "https://pypi.tuna.tsinghua.edu.cn/simple/vllm/", "https://pypi.org/simple/vllm/"]
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
    for url, result in zip(urls, pool.map(probe, urls)):
        out["network"][url] = result
print(json.dumps(out, ensure_ascii=False))
