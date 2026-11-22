import hashlib
import json
import os
import pathlib
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

root = pathlib.Path(__file__).resolve().parent
repo = pathlib.Path(sys.argv[1]).resolve(strict=True)
tools = root.parent / "tools" / "l3"
models = tools / "models"
exe = tools / "llamacpp-cuda" / "llama-server.exe"
processes = []

def launch(name, model, options):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    with (root / f"{name}.log").open("wb") as log:
        process = subprocess.Popen(
            [str(exe), "--host", "127.0.0.1", "--port", str(port),
             "-m", str(models / model), "--alias", name, "--no-webui", "-ngl", "99",
             "-c", "2048", "-np", "2", "-b", "512", "-ub", "512", *options],
            stdout=log, stderr=subprocess.STDOUT, cwd=exe.parent,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    processes.append(process)
    return f"http://127.0.0.1:{port}", process

def wait_ready(url, process):
    for _ in range(240):
        if process.poll() is not None:
            raise RuntimeError(f"llama-server exited ({process.returncode})")
        try:
            with urllib.request.urlopen(url + "/health", timeout=1) as response:
                if response.status == 200:
                    return
        except (OSError, urllib.error.URLError):
            pass
        time.sleep(0.25)
    raise TimeoutError("llama-server health check")

try:
    embedding, emb_process = launch("bge-small-zh-v1.5", "bge-small-zh-v1.5-f16.gguf", ["--embedding", "--pooling", "cls"])
    reranker, rr_process = launch("bge-reranker-base", "bge-reranker-base-q4_k_m.gguf", ["--reranking"])
    wait_ready(embedding, emb_process)
    wait_ready(reranker, rr_process)
    overlay = root / "overlay.json"
    overlay.write_text(json.dumps({"Replace": {str(repo / "internal/cache/rerank_local_replay_test.go"): str(root / "go-replay.go")}}))
    env = dict(os.environ,
               RC_REPLAY_GATEWAY=str(root/"gateway.yaml"),
               MAAS_GATEWAY_API_KEY="local-rerank-audit-only",
               ROUTECACHE_L3_KNOWLEDGE_REVISION="rerank-shadow-audit",
               ROUTECACHE_L3_EMBEDDING_ENDPOINT=embedding+"/v1/embeddings",
               ROUTECACHE_L3_EMBEDDING_MODEL="bge-small-zh-v1.5",
               ROUTECACHE_L3_RERANKER_ENDPOINT=reranker+"/rerank",
               ROUTECACHE_L3_RERANKER_MODEL="bge-reranker-base",
               ROUTECACHE_L3_QDRANT_ADDRESS="http://127.0.0.1:6333",
               ROUTECACHE_L3_QDRANT_COLLECTION="rerank_shadow_audit",
               RC_REPLAY_EMBED=embedding+"/v1/embeddings", RC_REPLAY_RERANK=reranker+"/rerank")
    datasets = [pathlib.Path(path) for path in sys.argv[2:]] or [repo / "data/semantic-cache/echo32-acceptance.jsonl"]
    def sha256(path):
        with path.open("rb") as stream:
            return hashlib.file_digest(stream, "sha256").hexdigest()
    run_identity = {
        "config_sha256": sha256(root / "gateway.yaml"),
        "repo_head": subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip(),
        "models_sha256": {name: sha256(models / name) for name in (
            "bge-small-zh-v1.5-f16.gguf", "bge-reranker-base-q4_k_m.gguf")},
    }
    for dataset in datasets:
        stem = dataset.stem
        env.update(RC_REPLAY_DATA=str(dataset), RC_REPLAY_OUT=str(root/f"{stem}.replay.jsonl"))
        (root / f"{stem}.identity.json").write_text(
            json.dumps(dict(run_identity, dataset_sha256=sha256(dataset)), indent=2), encoding="utf-8")
        subprocess.run(["go", "test", "-overlay", str(overlay), "./internal/cache",
                        "-run", "^TestOfflineRerank", "-count=1", "-v", "-timeout=180s"],
                       cwd=repo, env=env, check=True)
finally:
    for process in processes:
        if process.poll() is None:
            process.terminate()
    for process in processes:
        try:
            process.wait(timeout=6)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
