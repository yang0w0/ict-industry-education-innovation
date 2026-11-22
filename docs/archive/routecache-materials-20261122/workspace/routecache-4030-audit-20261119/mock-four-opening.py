"""Isolate cold physical grouping across one C64 burst of NEW requests."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import json
import os
from pathlib import Path
from threading import Barrier, Thread
import time
from urllib.request import Request, urlopen

import yaml

from mock_joint_ab import HARNESS, load
from replay import distribution


def request_wave(gateway_port, fixture, workload):
    start = Barrier(64)

    def issue(row):
        payload, label = row
        req = Request(f"http://127.0.0.1:{gateway_port}/v1/chat/completions", data=payload,
                      headers={"Authorization": "Bearer " + fixture.KEY, "Content-Type": "application/json"})
        start.wait(timeout=15)
        issued = time.perf_counter_ns()
        chunks, done, finish, first = [], False, None, None
        with urlopen(req, timeout=15) as response:
            for line in response:
                if line.strip() == b"data: [DONE]":
                    done = True
                elif line.startswith(b"data: "):
                    for choice in json.loads(line[6:]).get("choices", []):
                        finish = choice.get("finish_reason") or finish
                        if text := choice.get("delta", {}).get("content"):
                            if first is None:
                                first = time.perf_counter_ns()
                            chunks.append(text)
            if response.status != 200 or not done or finish != "stop" or first is None:
                raise ValueError("Incomplete mock opening response")
            if json.loads("".join(chunks))["result"] != label["answer"]:
                raise ValueError("Mock opening returned the wrong answer")
            return {"first_ns": first, "ttft_ms": (first - issued) / 1e6,
                    "cache": response.headers["X-Cache-Status"], "backend": response.headers["X-Backend-Id"],
                    "input_sha256": label["payload_sha256"]}

    with ThreadPoolExecutor(max_workers=64) as pool:
        return list(pool.map(issue, workload))


def opening(directory, fixture, backend_ports, qport, service, env, backends, workload, independent):
    tag = directory.name
    proxy = fixture.fixture.port()
    directory.mkdir()
    assert fixture.read_http(qport, f"/collections/{tag}",
                             {"vectors": {"size": 128, "distance": "Cosine"}}, "PUT")["result"]
    config_path = directory / "gateway.yaml"
    fixture.gateway_config(config_path, backend_ports, proxy, qport, service.server_port)
    config = yaml.safe_load(config_path.read_text("utf-8"))
    config["cache"]["l3"]["vector_store"]["collection"] = tag
    config["models"][0]["cache_revision"] = tag
    joint = config["routing"]["first_token_joint"]
    joint.update(prefill_cohort=False, steady_gpu_groups={})
    if independent:
        joint["cold_gpu_groups"] = {node[1]: f"mock-gpu-{i}" for i, node in enumerate(fixture.NODES)}
    config_path.write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
    genv = env | {"ROUTECACHE_PLANNING_POLICY_SHA256": fixture.fixture.POLICY, fixture.FLAG: "1",
                  "ROUTECACHE_PLANNING_DEFER_RERANK": "1", "ROUTECACHE_RERANK_NO_SPECULATION": "0",
                  "MAAS_GATEWAY_ENABLE_L3_DIAGNOSTICS": "1"}
    with fixture.fixture.launch([fixture.fixture.GATEWAY, "-config", config_path], directory,
                                directory / "gateway.log", genv) as gateway:
        fixture.fixture.wait_for(lambda: fixture.read_http(proxy, "/debug/cache"), gateway, "isolated gateway")
        for backend in backends:
            with backend.lock:
                assert backend.active == 0
                backend.events.clear()
        client = request_wave(proxy, fixture, workload)
        origin = [event for backend in backends for event in backend.events]
        fixture.fixture.record_rows(directory / "client.jsonl", client)
        fixture.fixture.record_rows(directory / "backend.jsonl", origin)
    if len(origin) != 64 or any(row["cache"] != "MISS" for row in client):
        raise ValueError("Expected exactly one mock origin call for all 64 NEW requests")
    if max(row["body_parsed_perf_ns"] for row in origin) >= min(row["first_ns"] for row in client):
        raise ValueError("The wave did not reach all mock origins before the first client content")
    counts = dict(Counter(row["backend"] for row in client))
    if independent and sorted(counts.values()) != [16, 16, 16, 16]:
        raise ValueError(f"The independent grouping did not distribute the complete wave: {counts}")
    return {"successes": 64, "by_backend": counts,
            "ttft_ms": distribution(row["ttft_ms"] for row in client),
            "with_mock_queue": sum(row["configured_queue_ms"] > 0 for row in origin),
            "max_mock_queue_ms": max(row["configured_queue_ms"] for row in origin)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    root = parser.parse_args().out.resolve()
    root.mkdir()
    fixture = load("run", HARNESS / "run.py")
    workload = [(fixture.stable(json.loads(payload) | {"model": fixture.MODEL}), label)
                for payload, label in fixture.fixture.load_inputs("main", 128) if label["kind"] == "new"]
    assert len(workload) == 64
    fixture.fixture.record_rows(root / "inputs.jsonl", [json.loads(data) for data, _ in workload])
    backends = [fixture.TraceServer((node, instance, 550, 8)) for node, instance, _, _ in fixture.NODES]
    dependencies = fixture.fixture.ModelServer()
    services = [*backends, dependencies]
    for service in services:
        Thread(target=service.serve_forever, daemon=True).start()
    ports = [backend.server_port for backend in backends]
    qport, grpc = fixture.fixture.port(), fixture.fixture.port()
    env = {key: val for key, val in os.environ.items() if not key.startswith(("ROUTECACHE_", "QDRANT__", "MAAS_GATEWAY_"))}
    env["PYTHONUTF8"] = "1"
    try:
        with ExitStack() as stack:
            qenv = env | {"QDRANT__SERVICE__HOST": "127.0.0.1", "QDRANT__SERVICE__HTTP_PORT": str(qport),
                          "QDRANT__SERVICE__GRPC_PORT": str(grpc), "QDRANT__TELEMETRY_DISABLED": "true",
                          "QDRANT__STORAGE__STORAGE_PATH": str(root / "storage")}
            db = stack.enter_context(fixture.fixture.launch([fixture.fixture.QDRANT], root, root / "qdrant.log", qenv))
            fixture.fixture.wait_for(lambda: fixture.read_http(qport, "/"), db, "isolated Qdrant")
            result = {name: opening(root / name, fixture, ports, qport, dependencies, env, backends, workload, aligned)
                      for name, aligned in (("two_groups", False), ("four_groups", True))}
        receipt = {"scope": "C64 cold single wave, identical isolated mock backends, no semantic reuse",
                   "gateway_sha256": fixture.fixture.digest(fixture.fixture.GATEWAY), "arms": result}
        fixture.fixture.write_json(root / "summary.json", receipt)
        print(root / "summary.json")
    finally:
        for service in services:
            service.shutdown()
            service.server_close()


if __name__ == "__main__":
    main()
