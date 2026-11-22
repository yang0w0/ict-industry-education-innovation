import argparse
import concurrent.futures
import contextlib
import hashlib
import json
import os
from pathlib import Path
import random
import runpy
import socket
import subprocess
import threading
import time
import urllib.request

OUT = Path(__file__).resolve().parent
CONCURRENCY = 64
SEED = 20261121
FAMILIES = 48
WORK_UNITS = 64
NODES = ("mock-a", "mock-b", "mock-c", "mock-d")
ENV = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
ENV.update(PYTHONUTF8="1", PYTHONIOENCODING="utf-8", NO_COLOR="1", TERM="dumb")


def save(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def append_progress(message):
    print(message, flush=True)
    with (OUT / "progress.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps({"unix": time.time(), "state": message}) + "\n")


def digest(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def payload(system, content):
    return {"model": "mock", "messages": [{"role": "system", "content": system}, {"role": "user", "content": content}],
            "temperature": 0, "max_tokens": WORK_UNITS, "stream": True}


def dataset():
    primes, semantic, fresh = [], [], []
    introductions = ("请核对", "麻烦告知", "请帮忙确认", "能否说明", "想查询", "请明确", "烦请说明", "请查一下")
    endings = ("服务的缓存保留时间是多少小时？", "服务的缓存条目会保留多少小时？")
    for i in range(FAMILIES):
        subject = f"索引 RC{i+1:03d}"
        scope = f"仅按合成业务登记册中 {subject} 的独立配置回答。"
        answer = f"{subject} 服务的登记缓存保留时间为 {120+i} 小时。"
        seed = payload(scope, f"请给出{subject}服务的缓存保留期限，单位为小时。")
        primes.append({"kind": "seed", "id": f"seed-{i}", "request": seed, "answer": answer})
        for a, intro in enumerate(introductions):
            for b, ending in enumerate(endings):
                req = payload(scope, f"{intro}{subject}{ending}")
                semantic.append({"kind": "semantic", "id": f"semantic-{i}-{a}-{b}", "request": req, "answer": answer})
    for i in range(len(semantic)):
        subject = f"档案 GX{i+1:04d}"
        scope = f"在独立档案登记册中，仅依据 {subject} 的编号核对配置。"
        req = payload(scope, f"请提供{subject}的归档副本校验间隔，精确到整数小时。")
        fresh.append({"kind": "new", "id": f"new-{i}", "request": req,
                      "answer": f"{subject} 的归档副本校验间隔为 {2000+i} 小时。"})
    rng = random.Random(SEED)
    rng.shuffle(semantic)
    rng.shuffle(fresh)
    rows = []
    for a, b in zip(semantic, fresh, strict=True):
        rows.extend((a, b) if rng.getrandbits(1) else (b, a))
    assert len({json.dumps(r["request"], sort_keys=True) for r in primes + rows}) == len(primes) + len(rows)
    with (OUT / "requests.jsonl").open("w", encoding="utf-8", newline="\n") as f:
        for row in rows:
            f.write(json.dumps({"session_id": row["id"], "payload": row["request"]}, ensure_ascii=False) + "\n")
    save(OUT / "truth.json", {"warmup": primes, "measured": rows})
    save(OUT / "fixture.json", {"schema": "routecache-mock-answers-v1",
                               "entries": [{"request": r["request"], "answer": r["answer"]} for r in primes + rows]})
    return primes, rows


def http(port, path, data=None, timeout=8):
    req = urllib.request.Request(f"http://127.0.0.1:{port}/{path}", headers={"Content-Type": "application/json"},
                                 data=None if data is None else json.dumps(data, ensure_ascii=False).encode("utf-8"))
    with urllib.request.urlopen(req, timeout=timeout) as res:
        return res.headers, res.read()


def ready(port, path, proc, seconds=40):
    deadline = time.monotonic() + seconds
    error = None
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(f"Service on {port} exited: {proc.returncode}")
        try:
            http(port, path, timeout=2)
            return
        except OSError as exc:
            error = exc
            time.sleep(.15)
    raise RuntimeError(f"Service {path} on {port} failed readiness: {error}")


def free_ports(n):
    with contextlib.ExitStack() as stack:
        sockets = [stack.enter_context(socket.socket()) for _ in range(n)]
        for sock in sockets:
            sock.bind(("127.0.0.1", 0))
        return [sock.getsockname()[1] for sock in sockets]


class Processes:
    def __init__(self, folder):
        self.folder = folder
        self.processes = []
        folder.mkdir()

    def start(self, name, args):
        self.folder.joinpath(f"{name}-command.json").write_text(json.dumps(list(map(str, args)), ensure_ascii=False),
                                                               encoding="utf-8")
        with (self.folder / f"{name}.log").open("wb") as log:
            proc = subprocess.Popen(list(map(str, args)), stdout=log, stderr=subprocess.STDOUT, env=ENV,
                                    creationflags=subprocess.CREATE_NO_WINDOW)
        self.processes.append(proc)
        return proc

    def close(self):
        for proc in reversed(self.processes):
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(5)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


def gateway_config(project, folder, mock_ports, port, embedding, reranker, redis, collection, epoch):
    yaml = (OUT / "profile.yaml").read_text(encoding="utf-8")
    for old, new in {
        "0.0.0.0:8080": f"127.0.0.1:{port}",
        "mock-a:9001": f"127.0.0.1:{mock_ports[0]}",
        "mock-b:9001": f"127.0.0.1:{mock_ports[1]}",
        "redis:6379": f"127.0.0.1:{redis}",
        "l3-embedding:8080": f"127.0.0.1:{embedding}",
        "http://l3-reranker/rerank": f"http://127.0.0.1:{reranker}/rerank",
        'collection: "blueprint"': f'collection: "{collection}"',
        "epoch: 1": f"epoch: {epoch}",
        "blueprint-demo-v1": collection,
    }.items():
        if old not in yaml:
            raise ValueError(f"Missing profile setting {old}")
        yaml = yaml.replace(old, new)
    old = f'      - {{id: "mock-b", url: "http://127.0.0.1:{mock_ports[1]}", weight: 1}}\n'
    if yaml.count(old) != 1:
        raise ValueError("Expected a single anchored mock-b endpoint")
    extra = "".join(f'      - {{id: "{name}", url: "http://127.0.0.1:{port}", weight: 1}}\n'
                    for name, port in zip(NODES[2:], mock_ports[2:], strict=True))
    yaml = yaml.replace(old, old + extra, 1)
    marker = "metrics: {enabled: true, stats_interval_ms: 1000}"
    assert yaml.count(marker) == 1
    yaml = yaml.replace(marker, "metrics: {enabled: true, stats_interval_ms: 1000, latency_phases: {enabled: true}}")
    config = folder / "gateway.yaml"
    config.write_text(yaml, encoding="utf-8")
    return config


def warm(primes, ports):
    def request(index_row):
        index, row = index_row
        headers, data = http(ports[index % len(ports)], "v1/chat/completions", row["request"])
        if b'"finish_reason":"stop"' not in data or b"data: [DONE]" not in data:
            raise ValueError(f"Bad warmup stream {row['id']}")
        body = "".join(
            (c.get("delta") or {}).get("content") or ""
            for line in data.decode().splitlines() if line.startswith("data: {")
            for c in json.loads(line[6:]).get("choices", [])
        )
        if body.rstrip() != row["answer"]:
            raise ValueError(f"Bad warmup response {row['id']}")
        return headers.get("X-Cache-Status", "")
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        return list(pool.map(request, enumerate(primes)))


def native_args(aiperf, urls, folder, count):
    urls = [value for port in urls for value in ("--url", f"http://127.0.0.1:{port}")]
    return [aiperf, "profile", "--model", "mock", *urls, "--endpoint-type", "chat", "--streaming",
            "--input-file", OUT / "requests.jsonl", "--custom-dataset-type", "mooncake_trace",
            "--no-fixed-schedule", "--dataset-sampling-strategy", "sequential", "--concurrency", str(CONCURRENCY),
            "--request-count", str(count), "--request-timeout-seconds", "45", "--wait-for-model-timeout", "0",
            "--tokenizer", "builtin", "--use-server-token-count", "--use-legacy-max-tokens",
            "--random-seed", str(SEED), "--workers-max", "4", "--record-processors", "2", "--ui", "none",
            "--no-gpu-telemetry", "--no-server-metrics", "--export-level", "raw", "--export-http-trace",
            "--url-strategy", "round_robin", "--artifact-dir", folder / "aiperf"]


def arm(role, opts, primes, count, epoch):
    ports = free_ports(len(NODES) + 2)
    mock_ports = ports[:len(NODES)]
    gateway_port, rerank_port = ports[len(NODES):]
    folder = OUT / role
    with Processes(folder) as owned:
        for index, (name, port) in enumerate(zip(NODES, mock_ports, strict=True)):
            proc = owned.start(name, [OUT / "mock.exe", "-addr", f"127.0.0.1:{port}", "-node-id", name,
                                     "-model-name", "mock", "-tokens-min", WORK_UNITS, "-tokens-max", WORK_UNITS,
                                     "-base-latency-ms", "120", "-tpot-ms", "8", "-queue-threshold", "16",
                                     "-max-inflight", "200", "-rng-seed", SEED+index, "-answer-fixture", OUT / "fixture.json"])
            ready(port, "health", proc)
        with contextlib.ExitStack() as server_cleanup:
            urls = mock_ports
            if role == "gateway":
                script = opts.project / "services/embedding-onnx/server.py"
                embedding = runpy.run_path(str(script))
                batcher = embedding["Batcher"](embedding["Embedder"](opts.onnx, 4))
                server = embedding["EmbeddingHTTP"](("127.0.0.1", 0), batcher)
                threading.Thread(target=server.serve_forever, daemon=True).start()
                server_cleanup.callback(server.server_close)
                server_cleanup.callback(server.shutdown)
                rerank = owned.start("reranker", [opts.reranker, "-m", opts.reranker_model, "--host", "127.0.0.1",
                                                  "--port", rerank_port, "--no-webui", "-t", "4", "-tb", "4",
                                                  "-ngl", "99", "--reranking", "-c", "8192", "-np", "8",
                                                  "--device", "CUDA0", "-b", "512", "-ub", "512"])
                ready(rerank_port, "health", rerank, 65)
                config = gateway_config(opts.project, folder, mock_ports, gateway_port, server.server_port,
                                        rerank_port, opts.redis, f"quick_c64_{epoch}", epoch)
                gw = owned.start("gateway", [OUT / "gateway.exe", "-config", config])
                ready(gateway_port, "healthz", gw)
                urls = [gateway_port]
            append_progress(f"{role}: warmup {len(primes)} seed requests")
            statuses = warm(primes, urls)
            save(folder / "warmup.json", statuses)
            if role == "gateway":
                deadline = time.monotonic() + 25
                while True:
                    before = json.loads(http(gateway_port, "debug/cache")[1])
                    if before["semantic_l3"]["stores"] >= len(primes):
                        break
                    if time.monotonic() > deadline:
                        break
                    time.sleep(.12)
                save(folder / "cache-before.json", before)
                append_progress(f"gateway: L3 loaded {before['semantic_l3']['stores']}/{len(primes)} warmup entries")
            save(folder / "nodes-before.json", [json.loads(http(p, "admin/status")[1]) for p in mock_ports])
            if role == "direct":
                time.sleep(.25)
            append_progress(f"{role}: native AIPerf C64 started")
            if role == "gateway":
                stop_monitoring = threading.Event()
                def monitor_breakers():
                    with (folder / "breaker-samples.jsonl").open("w", encoding="utf-8") as f:
                        while not stop_monitoring.is_set():
                            try:
                                states = json.loads(http(gateway_port, "debug/instances", timeout=.5)[1])["instances"]
                                row = {"time": time.time(), "instances": [
                                    {"id": x["id"], "breaker": x["breaker"], "healthy": x["healthy"]}
                                    for x in states
                                ]}
                            except Exception as exc:
                                row = {"time": time.time(), "sampling_error": str(exc)}
                            f.write(json.dumps(row) + "\n")
                            f.flush()
                            stop_monitoring.wait(.25)
                observer = threading.Thread(target=monitor_breakers)
                observer.start()
                server_cleanup.callback(observer.join)
                server_cleanup.callback(stop_monitoring.set)
            started = time.monotonic()
            proc = owned.start("aiperf", native_args(opts.aiperf, urls, folder, count))
            exit_code = proc.wait(240)
            receipt = {"role": role, "exit_code": exit_code, "process_wall_s": time.monotonic()-started,
                       "concurrency": CONCURRENCY, "requests": count, "ports": urls}
            save(folder / "native-receipt.json", receipt)
            if role == "gateway":
                save(folder / "cache-after.json", json.loads(http(gateway_port, "debug/cache")[1]))
            save(folder / "nodes-after.json", [json.loads(http(p, "admin/status")[1]) for p in mock_ports])
            append_progress(f"{role}: AIPerf exited {exit_code}; analysis pending")
            return receipt


def main():
    parser = argparse.ArgumentParser()
    for name in ("project", "aiperf", "onnx", "reranker", "reranker-model"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--redis", type=int, required=True)
    parser.add_argument("--reference-plan", type=Path, required=True)
    opts = parser.parse_args()
    for path in (opts.project, opts.aiperf, opts.onnx, opts.reranker, opts.reranker_model):
        if not path.is_absolute() or not path.exists():
            raise ValueError(f"Missing asset: {path}")
    with socket.create_connection(("127.0.0.1", opts.redis), timeout=4):
        pass
    primes, rows = dataset()
    epoch = time.time_ns() // 1_000_000
    plan = {"anchor_count": len(primes), "count": len(rows), "c": CONCURRENCY, "seed": SEED,
         "semantic": len(rows)//2, "new": len(rows)//2, "aiperf": "0.13.0", "phase_limit": "fixed count only",
         "layout": "four fresh local Mock nodes per arm, direct first, same fixture and warmup, quantized CUDA reranker",
         "mock_nodes": list(NODES),
         "mock": {"work_units": WORK_UNITS, "base_latency_ms": 120, "tpot_ms": 8, "queue_threshold": 16,
                  "max_inflight": 200, "tpot_batch_profile": "legacy"},
         "sha256": {name: digest(OUT / name) for name in ("requests.jsonl", "truth.json", "fixture.json", "gateway.exe", "mock.exe")},
         "model_sha256": {"embedding": digest(opts.onnx / "model_int8.onnx"), "reranker": digest(opts.reranker_model)}}
    reference = json.loads(opts.reference_plan.read_text(encoding="utf-8"))
    assert all(plan[key] == reference[key] for key in ("mock", "c", "seed", "count", "model_sha256"))
    assert all(digest == reference["sha256"][name] for name, digest in plan["sha256"].items() if name != "gateway.exe")
    plan["reference_gateway_sha256"] = reference["sha256"]["gateway.exe"]
    plan["reference_plan_sha256"] = digest(opts.reference_plan)
    plan["gateway_profile_sha256"] = digest(OUT / "profile.yaml")
    save(OUT / "plan.json", plan)
    append_progress("fixture, Mock and model fingerprints verified against the C64 4-Mock baseline")
    receipts = []
    for role in ("direct", "gateway"):
        receipts.append(arm(role, opts, primes, len(rows), epoch))
    save(OUT / "native-receipts.json", receipts)


if __name__ == "__main__":
    main()
