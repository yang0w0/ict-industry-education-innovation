import concurrent.futures
import json
import urllib.request

MODELS = ["Lorbus/Qwen3.6-27B-int4-AutoRound", "coder3101/Qwen3.6-27B-int4-AutoRound", "GotoAI-Inc/Qwen3.6-27B-W4A16"]


def inspect(repo):
    def get(url):
        req = urllib.request.Request(url, headers={"User-Agent": "RouteCache-benchmark-preflight"})
        with urllib.request.urlopen(req, timeout=25) as r:
            return json.load(r)
    try:
        info = get("https://huggingface.co/api/models/" + repo + "?blobs=true")
        config = get("https://huggingface.co/" + repo + "/resolve/" + info["sha"] + "/config.json")
        files = [{"name": f["rfilename"], "size": f.get("size"), "lfs": f.get("lfs")} for f in info.get("siblings", []) if f["rfilename"].endswith(".safetensors")]
        return {"repo": repo, "sha": info["sha"], "weight_GiB": sum(f["size"] or 0 for f in files) / 2**30, "files": files, "model_type": config.get("model_type"), "architectures": config.get("architectures"), "quantization": config.get("quantization_config")}
    except Exception as e:
        return {"repo": repo, "error": str(e)}


with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
    results = list(pool.map(inspect, MODELS))
print(json.dumps(results, ensure_ascii=False))
