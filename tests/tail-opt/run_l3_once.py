#!/usr/bin/env python3
"""One closed-loop minute with L3 enforce, on the already frozen trace."""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

import reproduce

ROOT = reproduce.ROOT
TRACE_ROOT = ROOT.parent / "tail-opt-closed-60s"
OUT = ROOT.parent / "tail-opt-l3-once"
KEY = reproduce.KEY
NATIVE = ROOT.parent / "tools" / "l3"


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def http_json(url: str, payload: dict | None = None, method: str | None = None, timeout: float = 30) -> dict:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(url, data=data, method=method)
    if data is not None:
        request.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(request, timeout=timeout) as response:
        raw = response.read()
        return json.loads(raw.decode("utf-8")) if raw else {}


def main() -> None:
    measured = TRACE_ROOT / "measured.jsonl"
    warm = TRACE_ROOT / "warm.jsonl"
    if not measured.is_file() or not warm.is_file():
        raise SystemExit("frozen trace is missing; run reproduce.py first")
    qbin = NATIVE / "qdrant" / "qdrant.exe"
    cpu = NATIVE / "llamacpp" / "llama-server.exe"
    cuda = NATIVE / "llamacpp-cuda" / "llama-server.exe"
    embed_model = NATIVE / "models" / "bge-small-zh-v1.5-f16.gguf"
    rank_model = NATIVE / "models" / "bge-reranker-base-q4_k_m.gguf"
    for path in (qbin, cpu, embed_model, rank_model):
        if not path.is_file():
            raise SystemExit(f"missing L3 dependency: {path}")
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir()
    bindir = TRACE_ROOT / "bin"
    for name in ("gateway.exe", "mock.exe", "loadgen.exe"):
        if not (bindir / name).is_file():
            raise SystemExit(f"missing binary {bindir / name}")

    qport, grpc, eport, rport = free_port(), free_port(), free_port(), free_port()
    ports = [free_port() for _ in range(4)]
    gateway_port = free_port()
    listen = f"127.0.0.1:{gateway_port}"
    collection = "l3once" + hex(int(time.time()))[-8:]
    storage = OUT / "qdrant"
    qpath = OUT / "qdrant.yaml"
    qpath.write_text(f"""log_level: WARN
telemetry_disabled: true
service:
  host: 127.0.0.1
  http_port: {qport}
  grpc_port: {grpc}
  enable_cors: false
storage:
  storage_path: {json.dumps(str(storage / "data"))}
  snapshots_path: {json.dumps(str(storage / "snapshots"))}
  temp_path: {json.dumps(str(storage / "temp"))}
  wal:
    wal_capacity_mb: 1
    wal_segments_ahead: 0
  performance:
    max_search_threads: 8
    max_optimization_threads: 2
""", encoding="utf-8")
    owned: list[subprocess.Popen] = []

    def spawn(cmd: list[str], log_name: str, env: dict[str, str] | None = None) -> subprocess.Popen:
        handle = (OUT / log_name).open("w", encoding="utf-8")
        merged = os.environ.copy()
        merged.update(env or {})
        proc = subprocess.Popen(cmd, cwd=ROOT, env=merged, stdout=handle, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
        owned.append(proc)
        return proc

    try:
        qdrant = spawn([str(qbin), "--config-path", str(qpath)], "qdrant.log")
        reproduce.wait_http(f"http://127.0.0.1:{qport}/readyz", qdrant, 40)
        llama = cpu
        backend = "CPU"
        device = ["-ngl", "0"]
        if cuda.is_file():
            probe = subprocess.run([str(cuda), "--list-devices"], capture_output=True, text=True, timeout=20)
            if probe.returncode == 0 and "CUDA0:" in (probe.stdout + probe.stderr):
                llama, backend, device = cuda, "CUDA", ["-ngl", "99", "--device", "CUDA0"]
        (OUT / "model-backend.txt").write_text(backend, encoding="utf-8")
        for name, model, port, mode, context, parallel in (
            ("embedding", embed_model, eport, "--embedding", "2048", "8"),
            ("reranker", rank_model, rport, "--reranking", "1024", "4"),
        ):
            proc = spawn([str(llama), "-m", str(model), "--host", "127.0.0.1", "--port", str(port), mode,
                          "-c", str(context), "-np", parallel, "-t", "4", "--no-webui", *device], name + ".log")
            reproduce.wait_http(f"http://127.0.0.1:{port}/health", proc, 180)
        probe = http_json(f"http://127.0.0.1:{eport}/v1/embeddings", {"model": "BAAI/bge-small-zh-v1.5", "input": ["测试向量服务"]})
        if len(probe["data"][0]["embedding"]) != 512:
            raise SystemExit("embedding dimension is not 512")
        http_json(f"http://127.0.0.1:{rport}/rerank", {"model": "BAAI/bge-reranker-base", "query": "测试", "documents": ["测试文档"]})
        http_json(f"http://127.0.0.1:{qport}/collections/{collection}",
                  {"vectors": {"size": 512, "distance": "Cosine"}, "wal_config": {"wal_capacity_mb": 1}}, method="PUT")

        for index, port in enumerate(ports):
            cmd = [str(bindir / "mock.exe"), "-addr", f"127.0.0.1:{port}", "-node-id", f"node-{index + 1}",
                   "-model-name", "mock", "-base-latency-ms", str(438 if index % 2 == 0 else 876),
                   "-tpot-duration", "9500000ns", "-tokens-min", "512", "-tokens-max", "512",
                   "-max-inflight", "512", "-queue-threshold", "16", "-queue-slope-ms", "4",
                   "-max-queue-delay-ms", "400", "-tpot-batch-profile", "weak", "-prefix-cache-capacity", "0",
                   "-diagnostic-timings", "-stage-timing-header"]
            proc = spawn(cmd, f"mock-{index + 1}.log", {"GOMAXPROCS": "1"})
            reproduce.wait_http(f"http://127.0.0.1:{port}/health", proc, 20)

        config = OUT / "gateway.yaml"
        config.write_text(f"""server:
  listen: "{listen}"
auth:
  api_keys: ["{KEY}"]
upstream:
  max_conns_per_host: 512
  max_idle_conns_per_host: 512
metrics:
  enabled: true
routing:
  strategy: first_token
  max_concurrency_per_instance: 512
  ttft_normalize_ms: 3000
  tie_epsilon: 0.002
  queue:
    enabled: true
    short_capacity: 2048
    long_capacity: 2048
    max_wait_ms: 2000
    retry_interval_ms: 1
models:
  - name: mock
    backend_model: mock
    endpoints:
      - {{id: node-1, url: "http://127.0.0.1:{ports[0]}", weight: 1}}
      - {{id: node-2, url: "http://127.0.0.1:{ports[1]}", weight: 1}}
      - {{id: node-3, url: "http://127.0.0.1:{ports[2]}", weight: 1}}
      - {{id: node-4, url: "http://127.0.0.1:{ports[3]}", weight: 1}}
cache:
  enabled: true
  l1: {{max_entries: 10000, ttl_seconds: 600}}
  l2: {{driver: memory, ttl_seconds: 600}}
  l3:
    enabled: true
    mode: enforce
    knowledge_revision: local-dev-l3-v1
    context_window_tokens: 32768
    chunk_tokens: 2048
    chunk_overlap_tokens: 256
    dense_candidates: 20
    sparse_candidates: 20
    fused_candidates: 10
    rerank_candidates: 2
    query_budget_ms: 1000
    max_concurrent_queries: 2
    profile_queue_capacity: 1024
    max_entries: 10000
    ttl_seconds: 86400
    shadow_sample_ratio: 1
    score:
      question: 0.35
      evidence: 0.35
      session: 0.15
      slots: 0.15
      threshold: 0.55
      margin: 0.05
    embedding:
      endpoint: http://127.0.0.1:{eport}/v1/embeddings
      model: BAAI/bge-small-zh-v1.5
      api_key: ""
      timeout_ms: 1000
    vector_store:
      driver: qdrant
      search_concurrency: 32
      address: http://127.0.0.1:{qport}
      collection: {collection}
      api_key: ""
    reranker:
      endpoint: http://127.0.0.1:{rport}/rerank
      model: BAAI/bge-reranker-base
      api_key: ""
      timeout_ms: 1000
    stage1:
      index_refresh_ms: 30000
      local_budget_us: 10000
""", encoding="utf-8")
        env = {"MAAS_GATEWAY_PROJECT_ROOT": str(ROOT), "MAAS_GATEWAY_API_KEY": KEY}
        reproduce.run([str(bindir / "gateway.exe"), "-config", str(config), "-check-config"], ROOT, env, OUT / "check.log")
        gateway = spawn([str(bindir / "gateway.exe"), "-config", str(config), "-routing", "dynamic"], "gateway.log", env)
        reproduce.wait_http(f"http://{listen}/readyz", gateway, 60)
        (OUT / "warm").mkdir()
        (OUT / "measured").mkdir()
        reproduce.run([str(bindir / "loadgen.exe"), "-trace", str(warm), "-url", f"http://{listen}", "-key", KEY,
                       "-model", "mock", "-concurrency", "64", "-label", "l3-warm", "-out-dir", str(OUT / "warm")],
                      ROOT, env, OUT / "warm.log")
        started = time.time()
        csv_path = OUT / "measured" / "requests.csv"
        reproduce.run([str(bindir / "loadgen.exe"), "-trace", str(measured), "-url", f"http://{listen}", "-key", KEY,
                       "-model", "mock", "-concurrency", "1000", "-connection-warm", "1000", "-dial-concurrency", "128",
                       "-trace-send-for", "60s", "-drain", "30s", "-request-timeout", "60s",
                       "-label", "first_token_l3_on", "-out-dir", str(OUT / "measured"), "-csv", str(csv_path)],
                      ROOT, env, OUT / "measured.log")
        classes = reproduce.load_trace_classes(measured)
        summary = reproduce.summarize(csv_path, classes)
        summary["wall_seconds"] = time.time() - started
        summary["model_backend"] = backend
        summary["trace_sha256"] = reproduce.sha256(measured)
        layers: dict[str, int] = {}
        for row in csv_path.open(encoding="utf-8", newline=""):
            pass
        import csv
        for row in csv.DictReader(csv_path.open(encoding="utf-8", newline="")):
            if row.get("request_state") == "outside_send_window":
                continue
            layers[row.get("cache_layer") or ""] = layers.get(row.get("cache_layer") or "", 0) + 1
        summary["cache_layers"] = layers
        (OUT / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
        print(json.dumps({"ok": summary["success"], "fail": summary["failed"], "l3_layers": layers, "ttft_p99": summary["all"]["ttft_p99_ms"], "tpot": summary["all"]["tpot_mean_ms"]}, ensure_ascii=False))
    finally:
        for proc in reversed(owned):
            reproduce.stop(proc)


if __name__ == "__main__":
    main()
