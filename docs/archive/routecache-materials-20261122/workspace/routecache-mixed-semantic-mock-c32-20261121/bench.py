"""Serial C32 loopback A/B using four fixture-aware Mock backends and native L3."""

import asyncio
from collections import Counter
from contextlib import contextmanager, ExitStack
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
import time

import httpx

from fixture import Case, controls, dump_bytes, ROOT, WORK, MODEL, PREVIOUS, seed_roles
from summarize import compare, describe, read_rows


OLD_CONFIG = WORK / "routecache-aiperf-semantic-c64-20261118-220037" / "configs" / "G.json"
TOOLS = WORK / "tools" / "l3"
SOURCE = WORK / "ict-industry-education-innovation-develop"
LEASE = WORK / "routecache-performance-runtime.lock.json"
AUTH = "local-mixed-mock-" + secrets.token_hex(16)
TENANT = "test-mixed-semantic"
C = PREVIOUS["lanes"]
SECONDS = PREVIOUS["issue_window_s"]
TIMEOUT = PREVIOUS["client_timeout_s"]
HOST = "127.0.0.1"
FLAGS = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
OPTS = ["-base-latency-ms", "120", "-tpot-ms", "8", "-tokens-min", "256", "-tokens-max", "256",
        "-max-inflight", "200", "-queue-threshold", "0", "-tpot-batch-profile", "legacy",
        "-prefix-cache-capacity", "0", "-deterministic-request-seed",
        "-answer-fixture", str(ROOT / "answers.safe.json"), "-answer-fixture-miss", "reject",
        "-diagnostic-timings", "-model-name", MODEL]


def save(path, obj):
    temporary = path.with_suffix(".tmp")
    temporary.write_bytes(dump_bytes(obj) + b"\n")
    temporary.replace(path)


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def address(port):
    return f"http://{HOST}:{port}"


def get_json(port, suffix):
    with httpx.Client(trust_env=False, timeout=10) as client:
        reply = client.get(address(port) + suffix)
        reply.raise_for_status()
        return reply.json()


def reserve_ports(size):
    with ExitStack() as stack:
        sockets = [stack.enter_context(socket.socket()) for _ in range(size)]
        for sock in sockets:
            sock.bind((HOST, 0))
        return [sock.getsockname()[1] for sock in sockets]


@contextmanager
def lease(mode):
    note = {"pid": os.getpid(), "task": ROOT.name, "mode": mode, "unix": time.time()}
    with LEASE.open("xb") as handle:
        handle.write(dump_bytes(note))
    try:
        yield
    finally:
        if LEASE.exists() and json.loads(LEASE.read_bytes()) == note:
            LEASE.unlink()


def stop(process):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(10)


def start(stack, folder, label, executable, args, extra_env=None):
    env = {key: val for key, val in os.environ.items() if not key.upper().startswith("ROUTECACHE_")}
    env.update(NO_PROXY="127.0.0.1,localhost")
    env.update(extra_env or {})
    log = stack.enter_context((folder / f"{label}.safe.log").open("xb"))
    process = subprocess.Popen([str(executable), *map(str, args)], cwd=folder, env=env,
                               stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                               creationflags=FLAGS)
    stack.callback(stop, process)
    return process


def ready(process, port, route):
    cutoff = time.monotonic() + 60
    with httpx.Client(trust_env=False, timeout=1) as client:
        while process.poll() is None and time.monotonic() < cutoff:
            try:
                if client.get(address(port) + route).status_code == 200:
                    return
            except httpx.HTTPError:
                pass
            time.sleep(.2)
    raise RuntimeError(f"Port {port} {route} failed readiness. Process exit {process.poll()}.")


def start_mocks(stack, folder, ports):
    services = []
    for index, port in enumerate(ports, 1):
        args = ["-addr", f"{HOST}:{port}", "-node-id", f"mock-{index}",
                "-rng-seed", str(2026112100 + index), *OPTS]
        services.append(start(stack, folder, f"mock-{index}", ROOT / "mock-backend.exe", args))
    for process, port in zip(services, ports, strict=True):
        ready(process, port, "/health")
    save(folder / "mock-before.safe.json", [get_json(port, "/admin/status") for port in ports])


def configure(folder, ports, variant):
    _, _, _, _, g, q, _, emb, rr = ports
    config = json.loads(OLD_CONFIG.read_bytes())
    config["auth"] = {"api_keys": [AUTH]}
    config["server"]["listen"] = f"{HOST}:{g}"
    config["models"][0]["cache_revision"] = f"mixed-semantic-c32-{variant}"
    for endpoint, port in zip(config["models"][0]["endpoints"], ports[:4], strict=True):
        endpoint["url"] = address(port)
    config["routing"]["max_concurrency_per_instance"] = PREVIOUS["per_replica_cap"]
    config["routing"]["queue"]["enabled"] = True
    semantic = config["cache"]["l3"]
    for old_option in ("overlap_upstream", "execution_core", "max_response_bytes", "canonical_rerank_order",
                       "coalesce_profiles", "complete_lookup", "complete_lookup_max_workflows"):
        semantic.pop(old_option, None)
    semantic["knowledge_revision"] = f"mixed-semantic-c32-{variant}"
    semantic["vector_store"].update(address=address(q), collection="mixed_semantic_c32")
    semantic["embedding"]["endpoint"] = address(emb) + "/v1/embeddings"
    semantic["reranker"]["endpoint"] = address(rr) + "/rerank"
    config["upstream"] = {"response_header_timeout_ms": TIMEOUT * 1000}
    path = folder / "gateway.private.json"
    save(path, config)
    save(folder / "gateway-config.safe.json", {**config, "auth": {"api_keys": []}})
    check = subprocess.run([ROOT / "gateway.exe", "-config", path, "-check-config"], cwd=folder,
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=25,
                           creationflags=FLAGS)
    if check.returncode:
        raise RuntimeError(f"Configuration failed: {check.stderr[-2000:]}")
    return path


def start_gateway(stack, folder, ports, variant, device):
    g, q, grpc, emb, rr = ports[4:]
    config = configure(folder, ports, variant)
    qpath = folder / "qdrant.yaml"
    save(qpath, {"log_level": "WARN", "telemetry_disabled": True,
                 "service": {"host": HOST, "http_port": q, "grpc_port": grpc, "enable_cors": False},
                 "storage": {"storage_path": str(folder / "qdrant-data"), "snapshots_path": str(folder / "qdrant-snapshots"),
                             "performance": {"max_optimization_threads": 2, "max_search_threads": 8},
                             "wal": {"wal_capacity_mb": 1, "wal_segments_ahead": 0}}})
    vp = start(stack, folder, "qdrant", TOOLS / "qdrant" / "qdrant.exe",
               ["--config-path", qpath, "--disable-telemetry"])
    server = TOOLS / ("llamacpp-cuda" if device == "cuda" else "llamacpp") / "llama-server.exe"
    extra = ["--device", "CUDA0", "-ngl", "99"] if device == "cuda" else ["-ngl", "0"]
    deps = []
    for label, port, name, mode, context, parallel in (
        ("embedding", emb, "bge-small-zh-v1.5-f16.gguf", "--embedding", 4096, 8),
        ("reranker", rr, "bge-reranker-base-q4_k_m.gguf", "--reranking", 2048, 4),
    ):
        proc = start(stack, folder, label, server,
                     ["-m", TOOLS / "models" / name, "--host", HOST, "--port", port, "--no-webui", mode,
                      "-c", context, "-np", parallel, "-t", 8, "-tb", 8, *extra])
        deps.append((proc, port))
    ready(vp, q, "/healthz")
    for proc, port in deps:
        ready(proc, port, "/health")
    with httpx.Client(trust_env=False, timeout=30) as client:
        data = client.post(address(emb) + "/v1/embeddings",
                           json={"model": "BAAI/bge-small-zh-v1.5", "input": ["向量维度是多少？"]})
        data.raise_for_status()
        assert len(data.json()["data"][0]["embedding"]) == 512
        query = {"model": "BAAI/bge-reranker-base", "query": "向量维度是多少？",
                 "documents": ["向量维度是512。", "这是一条天气预报。"]}
        query["texts"] = query["documents"]
        r = client.post(address(rr) + "/rerank", json=query)
        r.raise_for_status()
        scores = r.json()
        rank = scores["results"] if isinstance(scores, dict) else scores
        assert len(rank) == 2
        assert sorted(rank, key=lambda x: x.get("relevance_score", x.get("score")), reverse=True)[0]["index"] == 0
        collection = client.put(address(q) + "/collections/mixed_semantic_c32",
                                json={"vectors": {"size": 512, "distance": "Cosine"}})
        collection.raise_for_status()
    gateway = start(stack, folder, "gateway", ROOT / "gateway.exe",
                    ["-config", config, "-semantic-shutdown-drain", "8s"],
                    {"ROUTECACHE_EXACT_REWRITE": "1"})
    ready(gateway, g, "/readyz")
    print(f"{variant} full gateway ready with {device} embedding and reranker", flush=True)


async def exchange(client, case, port, tag, sent_hash=None, origin=None):
    body = dump_bytes(case.request())
    actual_hash = sha256(body).hexdigest()
    assert not sent_hash or sent_hash == actual_hash
    req_id = f"{tag}-{case.ordinal}"
    now = time.perf_counter_ns
    started = now()
    headers = {"Content-Type": "application/json", "X-Request-Id": req_id,
               "X-Tenant-Id": TENANT, "Authorization": f"Bearer {AUTH}"}
    out = {"ordinal": case.ordinal, "kind": case.kind, "length": case.length, "output": case.output,
           "locality": case.locality, "scope": case.scope, "intent": case.intent, "request_id": req_id,
           "body_sha256": actual_hash, "start_ns": started, "status": None, "first_ms": None,
           "tpot_ms": None, "origin": origin, "layer": "", "cache_status": "", "done": False}
    usage, text, finish, first = {}, [], None, None
    try:
        async with asyncio.timeout(TIMEOUT):
            async with client.stream("POST", address(port) + "/v1/chat/completions",
                                     content=body, headers=headers) as incoming:
                out["status"] = incoming.status_code
                out["cache_status"] = incoming.headers.get("X-Cache-Status", "")
                out["layer"] = incoming.headers.get("X-Cache-Layer", "").upper()
                out["origin"] = incoming.headers.get("X-Backend-Id", origin)
                out["gateway_id"] = incoming.headers.get("X-Request-Id")
                out["l3_ms"] = incoming.headers.get("X-Semantic-Query-Ms")
                if incoming.status_code != 200:
                    out["error"] = f"HTTP {incoming.status_code}"
                    out["error_detail"] = (await incoming.aread())[:250].decode("utf-8", "replace")
                else:
                    async for line in incoming.aiter_lines():
                        stamp = now()
                        if not line.startswith("data:"):
                            continue
                        fragment = line[5:].strip()
                        if fragment == "[DONE]":
                            out["done"] = True
                            continue
                        reply = json.loads(fragment)
                        if reply.get("error"):
                            out["error"] = "upstream_stream"
                        usage = reply.get("usage") or usage
                        out["native_id"] = reply.get("id") or out.get("native_id")
                        for choice in reply.get("choices", []):
                            content = choice.get("delta", {}).get("content")
                            if isinstance(content, str) and content:
                                if first is None:
                                    first = stamp
                                    out["first_ms"] = (stamp - started) / 1e6
                                text.append(content)
                            if choice.get("finish_reason"):
                                out["finish_reason"] = choice["finish_reason"]
                                finish = stamp
    except TimeoutError:
        out["error"] = "deadline"
    except (httpx.HTTPError, ValueError) as error:
        out["error"] = type(error).__name__
    out["end_ns"] = now()
    answer = "".join(text)
    out["answer"] = answer.strip()
    out["correct"] = out["answer"] == case.answer
    out["prompt_units"] = usage.get("prompt_tokens")
    out["completion_units"] = usage.get("completion_tokens")
    is_hit = out["cache_status"] in ("HIT", "MERGED")
    if out["origin"] and not is_hit and first and finish and finish > first:
        out["tpot_ms"] = (finish - first) / (case.output - 1) / 1e6
    if out["origin"] and not is_hit and (
            out["prompt_units"] != case.length or out["completion_units"] != case.output):
        out.setdefault("error", "unexpected_usage")
    out["ok"] = out["status"] == 200 and out["done"] and first is not None and out["correct"] and "error" not in out
    return out


def client_for(concurrency):
    return httpx.AsyncClient(trust_env=False, timeout=None,
                             limits=httpx.Limits(max_connections=concurrency, keepalive_expiry=1))


async def warm(folder, ports, gateway_mode, cases):
    blocks = [asyncio.Semaphore(8) for _ in ports[:4]]
    async with client_for(C) as client:
        async def call(index, case):
            node = index % 4
            async with blocks[node]:
                return await exchange(client, case, ports[4] if gateway_mode else ports[node], "warm",
                                      origin=None if gateway_mode else f"mock-{node+1}")
        rows = await asyncio.gather(*(call(index, case) for index, case in enumerate(cases)))
    save(folder / "warm.safe.json", rows)
    failed = [row for row in rows if not row["ok"]]
    if failed:
        raise RuntimeError(f"Warm request validation failed: {failed[:2]}")
    print(folder.name, "warm complete", len(rows), flush=True)


def wait_index(vector_port, warm_count):
    seen = 0
    start_time, last_update = time.monotonic(), time.monotonic()
    while time.monotonic() < start_time + 120:
        data = get_json(vector_port, "/collections/mixed_semantic_c32")["result"]
        value = int(data["points_count"] or 0)
        if value != seen:
            seen, last_update = value, time.monotonic()
        if seen >= warm_count and time.monotonic() - last_update >= 4:
            return seen
        if seen and time.monotonic() - last_update >= 20:
            return seen
        time.sleep(1)
    return seen


async def timed(folder, ports, tag):
    g = tag == "G"
    ledger_path = folder / "requests.safe.jsonl"
    with (ROOT / "frozen-inputs.safe.jsonl").open("rb") as source, ledger_path.open("wb") as ledger:
        start_ns = time.perf_counter_ns()
        cutoff = start_ns + SECONDS * 10**9
        count = 0
        async with client_for(C) as client:
            async def lane(slot):
                nonlocal count
                node = slot % 4
                while time.perf_counter_ns() < cutoff:
                    line = source.readline()
                    if not line:
                        raise RuntimeError("Frozen request sequence exhausted before 600 seconds.")
                    plan = json.loads(line)
                    body_hash = plan.pop("body_sha256")
                    plan.pop("fixture_key")
                    case = Case(**plan)
                    row = await exchange(client, case, ports[4] if g else ports[node], tag, body_hash,
                                         origin=None if g else f"mock-{node+1}")
                    ledger.write(dump_bytes(row) + b"\n")
                    count += 1
                    if count % 500 == 0:
                        ledger.flush()
                        print(tag, count, round((time.perf_counter_ns()-start_ns)/1e9, 1), "seconds", flush=True)
            print(tag, "started", SECONDS, "seconds at C", C, flush=True)
            await asyncio.gather(*(lane(slot) for slot in range(C)))
        elapsed = (time.perf_counter_ns() - start_ns) / 1e9
    rows = read_rows(ledger_path)
    assert [r["ordinal"] for r in rows] == list(range(len(rows)))
    status = {"arm": tag, "seconds": SECONDS, "concurrency": C, **describe(rows, elapsed)}
    print(tag, "finished", status["issued"], status["successful"], "P99", status["ttft"]["p99_ms"], flush=True)
    return status


def probe(device):
    folder = Path(tempfile.mkdtemp(prefix=f"probe-{device}-", dir=ROOT))
    ports = reserve_ports(9)
    with ExitStack() as stack:
        start_mocks(stack, folder, ports[:4])
        start_gateway(stack, folder, ports, "probe", device)
        seed, positive, negative = controls()
        asyncio.run(warm(folder, ports, True, [seed]))
        points = wait_index(ports[5], 1)
        if points <= 0:
            raise RuntimeError("L3 seed was not published to the isolated collection.")
        async def call():
            async with client_for(2) as client:
                return [await exchange(client, case, ports[4], "probe") for case in (seed, positive, negative)]
        exact, semantic, new = asyncio.run(call())
        report = {"ports": ports, "points": points, "exact": exact, "semantic": semantic, "near_negative": new}
        save(folder / "probe.safe.json", report)
        print(json.dumps({label: {key: row[key] for key in ("ok","layer","cache_status","answer")}
                          for label, row in (("exact", exact), ("semantic", semantic), ("new", new))},
                         ensure_ascii=False), flush=True)
        assert exact["ok"] and exact["layer"] in ("L1", "L2")
        assert semantic["ok"] and semantic["l3_ms"] is not None, "Paraphrase did not exercise L3"
        assert new["ok"] and new["origin"] and new["layer"] != "L3", "Hard negative control failed"
        save(ROOT / "probe.safe.json", report | {"device": device, "folder": folder.name})


def record_metrics(folder, port, when):
    with httpx.Client(trust_env=False, timeout=10) as client:
        data = client.get(address(port) + "/metrics")
        data.raise_for_status()
        (folder / f"gateway-{when}.safe.prom").write_bytes(data.content)


def run(device):
    checked = json.loads((ROOT / "probe.safe.json").read_bytes())
    assert checked["device"] == device
    assert checked["semantic"]["ok"] and checked["semantic"]["l3_ms"] is not None
    assert checked["near_negative"]["ok"]
    manifest = json.loads((ROOT / "workload.safe.json").read_bytes())
    assert digest(ROOT / "answers.safe.json") == manifest["answers_sha256"]
    assert digest(ROOT / "frozen-inputs.safe.jsonl") == manifest["frozen_sha256"]
    seeds = seed_roles()
    base = {"status": "RUNNING", "workload": manifest, "embedding_reranker": device, "arms": {},
            "gateway_sha256": digest(ROOT / "gateway.exe"), "mock_sha256": digest(ROOT / "mock-backend.exe"),
            "gateway_source_head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=SOURCE, text=True).strip(),
            "mock_queue_threshold": 0, "mock_prefix_simulation": False}
    path = ROOT / "results.safe.json"
    save(path, base)
    try:
        for tag in ("D", "G"):
            folder = ROOT / tag
            folder.mkdir()
            ports = reserve_ports(9)
            base["current"] = tag
            save(path, base)
            with ExitStack() as stack:
                start_mocks(stack, folder, ports[:4])
                if tag == "G":
                    start_gateway(stack, folder, ports, "formal", device)
                asyncio.run(warm(folder, ports, tag == "G", seeds))
                if tag == "G":
                    base["indexed_after_warm"] = wait_index(ports[5], len(seeds))
                    record_metrics(folder, ports[4], "before")
                base["arms"][tag] = asyncio.run(timed(folder, ports, tag))
                if tag == "G":
                    record_metrics(folder, ports[4], "after")
                save(folder / "mock-after.safe.json", [get_json(port, "/admin/status") for port in ports[:4]])
            base["arms"][tag]["processes_released"] = True
            base["arms"][tag]["ports"] = ports
            save(path, base)
        left, right = (read_rows(ROOT / tag / "requests.safe.jsonl") for tag in ("D","G"))
        base["pair"] = compare(left, right)
        base["status"] = "COMPLETED"
        print("COMPLETE", base["pair"]["all"], flush=True)
    except BaseException as error:
        base["status"] = "FAILED"
        base["failure"] = str(error)
        raise
    finally:
        save(path, base)


if __name__ == "__main__":
    action, device = sys.argv[1:]
    assert action in ("probe", "run") and device in ("cpu", "cuda")
    with lease(action):
        (probe if action == "probe" else run)(device)
