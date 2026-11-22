"""Run the current Go request path against the installed local reranker."""

import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
from urllib.request import urlopen

OUT = Path(__file__).resolve().parent
REPO = Path(sys.argv[1]).resolve(strict=True)
OLD = OUT.parent / "routecache-rerank-input-20261119"
APP = OUT.parent / "tools/l3/llamacpp-cuda/llama-server.exe"
MODEL = OUT.parent / "tools/l3/models/bge-reranker-base-q4_k_m.gguf"

def lines(path):
    with path.open(encoding="utf-8") as f:
        for line in f:
            yield json.loads(line)

def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

messages = {item["id"]: item["messages"][-1]["content"] for item in lines(OLD / "d52-warmed.jsonl")}
fixtures = [{"Query": messages[r["id"]], "Documents": [messages[d["id"]] for d in r["rerank_docs"]]}
            for r in lines(OLD / "d52-warmed.replay.jsonl") if r["eligible"] and r["candidate_count"] == 5][:32]
inputs = OUT / "wire-inputs.json"
inputs.write_text(json.dumps(fixtures, ensure_ascii=False), encoding="utf-8")
with socket.socket() as probe:
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
base = f"http://127.0.0.1:{port}"
overlay = OUT / "wire-overlay.json"
overlay.write_text(json.dumps({"Replace": {
    str(REPO / "internal/cache/rerank_local_wire_test.go"): str(OUT / "wire-parity.go")
}}), encoding="utf-8")
with (OUT / "wire-llama.log").open("wb") as log:
    proc = subprocess.Popen([
        str(APP), "--host", "127.0.0.1", "--port", str(port),
        "-m", str(MODEL), "--alias", "bge-reranker-base", "--no-webui",
        "--reranking", "-ngl", "99", "-c", "512", "-np", "1", "-b", "512", "-ub", "512",
    ], stdout=log, stderr=subprocess.STDOUT, cwd=APP.parent, creationflags=subprocess.CREATE_NO_WINDOW)
try:
    deadline = time.monotonic()+30
    while True:
        if proc.poll() is not None or time.monotonic() > deadline:
            raise RuntimeError("local reranker did not start")
        try:
            with urlopen(base+"/health", timeout=1) as health:
                if health.status == 200:
                    break
        except OSError:
            time.sleep(.2)
    result = OUT / "wire-parity.json"
    subprocess.run(["go","test","-overlay",str(overlay),"./internal/cache",
                    "-run","^TestLocalRerankDocumentFieldParity$","-count=1","-v"],
                   cwd=REPO, env=os.environ | {"RC_WIRE_FIXTURES": str(inputs),
                       "RC_WIRE_ENDPOINT": base+"/rerank", "RC_WIRE_MEASURE": str(result)}, check=True)
    stats = json.loads(result.read_bytes())
    stats.update(model_sha256=sha(MODEL), inputs_sha256=sha(inputs), llama_binary_sha256=sha(APP))
    result.write_text(json.dumps(stats, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(stats), flush=True)
finally:
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
