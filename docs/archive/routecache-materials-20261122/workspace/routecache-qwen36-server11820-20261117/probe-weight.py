import concurrent.futures
import json
import urllib.request

base = "https://hf-mirror.com/GotoAI-Inc/Qwen3.6-27B-W4A16/resolve/60e136a88dd52cb1a47958d91e5f4ae3624def24/"
names = ["model-00001-of-00015.safetensors?download=true", "config.json?download=true", "tokenizer.json?download=true"]
def probe(name):
    try:
        req = urllib.request.Request(base + name, headers={"Range": "bytes=0-1023"})
        with urllib.request.urlopen(req, timeout=25) as r:
            return {"file": name, "status": r.status, "content_range": r.headers.get("Content-Range"), "read_bytes": len(r.read(1024))}
    except Exception as e:
        return {"file": name, "error": str(e)}
with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
    for out in pool.map(probe, names):
        print(json.dumps(out), flush=True)
