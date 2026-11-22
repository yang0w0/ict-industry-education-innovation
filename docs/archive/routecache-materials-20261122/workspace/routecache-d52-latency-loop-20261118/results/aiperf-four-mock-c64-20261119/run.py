"""C64 AIPerf direct round robin vs. the r3 gateway, with loopback-only dependencies."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from hashlib import sha256
import http.client
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import json
import os
import re
import shutil
import threading
import time
from urllib.request import Request, urlopen


HERE = Path(__file__).resolve().parent
WORKSPACE = HERE.parents[2]
PRIOR = HERE.parent / "c64-planning-point-r3-mock"
spec = spec_from_file_location("model_fixture", PRIOR / "mock_ab.py")
fixture = module_from_spec(spec)
spec.loader.exec_module(fixture)

AIPERF = WORKSPACE / "aiperf-mock-c200-60s-20261103-002925-0bb14c/venv/Scripts/aiperf.exe"
MODEL = "test-routecache-planning"
KEY = "sk-test-local-four-mock"
fixture.MODEL = MODEL
NODES = (
    ("mock-fast-1", "qwen-gpu0-a", 120, 8),
    ("mock-slow-1", "qwen-gpu0-b", 260, 14),
    ("mock-fast-2", "qwen-gpu1-a", 120, 8),
    ("mock-slow-2", "qwen-gpu1-b", 260, 14),
)
UNITS = 24
FLAG = "ROUTECACHE_PLANNING_POINT_LOOKUP"


def stable(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def hash_messages(messages):
    return sha256(stable(messages)).hexdigest()


def read_http(host_port, path, payload=None, method=None):
    req = Request(f"http://127.0.0.1:{host_port}{path}", data=None if payload is None else stable(payload),
                  headers={"Authorization": "Bearer " + KEY, "Content-Type": "application/json"}, method=method)
    with urlopen(req, timeout=3) as response:
        return json.load(response)


def staged_inputs(directory, count):
    assert fixture.digest(fixture.INPUTS / "main.jsonl") == fixture.INPUT_HASH
    assert fixture.digest(fixture.INPUTS / "main.labels.jsonl") == fixture.LABELS_HASH
    labels, seeds = [], []
    frozen = fixture.load_inputs("main", count)
    # Each four-URL stride gets one semantic and one NEW request per block.
    # The two kinds retain their original order within and across blocks.
    order = [base + i for base in range(0, count, 8) for i in (0, 1, 2, 3, 5, 4, 7, 6)]
    with (directory / "inputs.jsonl").open("wb") as input_stream:
        for index, source_index in enumerate(order):
            raw, label = frozen[source_index]
            body = json.loads(raw)
            body["model"] = MODEL
            packed = stable(body)
            input_stream.write(packed + b"\n")
            labels.append(label | {"index": index, "source_index": source_index,
                                   "original_payload_sha256": label["payload_sha256"],
                                   "payload_sha256": sha256(packed).hexdigest(),
                                   "message_sha256": hash_messages(body["messages"])})
    for raw, label in fixture.load_inputs("seed", 64):
        body = json.loads(raw)
        body["model"] = MODEL
        seeds.append((stable(body), label))
    assert sum(x["kind"] == "semantic" for x in labels) * 2 == len(labels)
    assert sum(x["kind"] == "new" for x in labels) * 2 == len(labels)
    assert len({x["message_sha256"] for x in labels}) == len(labels)
    fixture.record_rows(directory / "labels.jsonl", labels)
    return seeds


class TraceServer(fixture.ModelServer):
    def __init__(self, spec):
        from http.server import ThreadingHTTPServer
        self.node_id, self.gateway_id, self.first_ms, self.token_ms = spec
        ThreadingHTTPServer.__init__(self, ("127.0.0.1", 0), TraceHandler)
        self.sequence = self.active = self.peak = 0
        self.waiting = self.completed = 0
        self.ttft_seconds = self.tpot_seconds = self.e2e_seconds = 0.0
        self.calls = fixture.Counter()
        self.lock = threading.Lock()
        self.events = []
        self.scrapes = []


class TraceHandler(fixture.ModelHandler):
    def do_GET(self):
        if self.path != "/metrics":
            return super().do_GET()
        node = self.server
        labels = f'model_name="{MODEL}",engine="0"'
        with node.lock:
            running, waiting, completed = node.active - node.waiting, node.waiting, node.completed
            node.scrapes.append({"at_unix_ns": time.time_ns(), "running": running, "waiting": waiting, "completed": completed})
            metrics = {
                "num_requests_running": running, "num_requests_waiting": waiting,
                "time_to_first_token_seconds_sum": node.ttft_seconds,
                "time_to_first_token_seconds_count": completed,
                "request_time_per_output_token_seconds_sum": node.tpot_seconds,
                "request_time_per_output_token_seconds_count": completed,
                "e2e_request_latency_seconds_sum": node.e2e_seconds,
                "e2e_request_latency_seconds_count": completed,
            }
        raw = "".join(f"vllm:{name}{{{labels}}} {value}\n" for name, value in metrics.items()).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; version=0.0.4")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_POST(self):
        self.entry_wall, self.entry = time.time_ns(), time.perf_counter_ns()
        super().do_POST()

    def stream(self, body):
        received = time.perf_counter_ns()
        reason, answer = fixture.solve(body["messages"][-1]["content"])
        content = json.dumps({"reason": reason, "result": answer}, separators=(",", ":"))
        assert len(content) >= UNITS
        server = self.server
        with server.lock:
            server.sequence += 1
            sequence = server.sequence
            server.active += 1
            active = server.active
            server.peak = max(server.peak, active)
            delay_ms = min(1500, max(0, active - 16) * 40)
            queued = bool(delay_ms)
            server.waiting += queued
        common = {"id": f"chatcmpl-{server.node_id}-{sequence}", "model": MODEL, "object": "chat.completion.chunk",
                  "created": 1}
        content_times = []
        event = {"mock_node": server.node_id, "gateway_node": server.gateway_id,
                 "message_sha256": hash_messages(body["messages"]), "response_id": common["id"],
                 "incoming_request_id": self.headers.get("X-Request-ID"), "entry_unix_ns": self.entry_wall,
                 "handler_entry_perf_ns": self.entry, "body_parsed_perf_ns": received, "active_at_entry": active,
                 "configured_queue_ms": delay_ms, "configured_prefill_ms": server.first_ms,
                 "configured_fragment_interval_ms": server.token_ms, "status": "interrupted"}

        def packet(value):
            return b"data: " + json.dumps(common | value).encode() + b"\n\n"

        fragments = [
            packet({"choices": [{"index": 0, "delta": ({"role": "assistant"} if i == 0 else {})
                                 | {"content": content[i*len(content)//UNITS:(i+1)*len(content)//UNITS]},
                                 "finish_reason": None}]})
            for i in range(UNITS)
        ]
        end = packet({"choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]})
        usage = packet({"choices": [], "usage": {"prompt_tokens": 128, "completion_tokens": UNITS,
                                                "total_tokens": 128 + UNITS}}) + b"data: [DONE]\n\n"
        try:
            event["queue_start_perf_ns"] = time.perf_counter_ns()
            if delay_ms:
                time.sleep(delay_ms / 1000)
                with server.lock:
                    server.waiting -= 1
                    queued = False
            event["prefill_start_perf_ns"] = time.perf_counter_ns()
            time.sleep(server.first_ms / 1000)
            event["headers_write_perf_ns"] = time.perf_counter_ns()
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Content-Length", str(sum(map(len, fragments)) + len(end) + len(usage)))
            self.send_header("X-Backend-Id", server.node_id)
            if event["incoming_request_id"]:
                self.send_header("X-Request-Id", event["incoming_request_id"])
            self.end_headers()
            first = time.perf_counter_ns()
            for i, chunk in enumerate(fragments):
                wait_ns = first + i * server.token_ms * 1_000_000 - time.perf_counter_ns()
                if wait_ns > 0:
                    time.sleep(wait_ns / 1e9)
                self.wfile.write(chunk)
                self.wfile.flush()
                content_times.append(time.perf_counter_ns())
            self.wfile.write(end + usage)
            self.wfile.flush()
            event["status"] = "complete"
        finally:
            event.update(content_flush_perf_ns=content_times, done_perf_ns=time.perf_counter_ns(), done_unix_ns=time.time_ns())
            with server.lock:
                server.events.append(event)
                server.active -= 1
                server.waiting -= queued
                if event["status"] == "complete":
                    server.completed += 1
                    server.ttft_seconds += (content_times[0] - self.entry) / 1e9
                    server.tpot_seconds += (content_times[-1] - content_times[0]) / (1e9 * (len(content_times) - 1))
                    server.e2e_seconds += (event["done_perf_ns"] - self.entry) / 1e9


def prime(ports, seeds):
    def request(args):
        index, (payload, label) = args
        client = http.client.HTTPConnection("127.0.0.1", ports[index % len(ports)], timeout=10)
        try:
            client.request("POST", "/v1/chat/completions", body=payload,
                           headers={"Authorization": "Bearer " + KEY, "Content-Type": "application/json"})
            response = client.getresponse()
            blob = response.read()
            text = []
            for line in blob.splitlines():
                if line.startswith(b"data: ") and line != b"data: [DONE]":
                    for choice in json.loads(line[6:]).get("choices", []):
                        text.append(choice.get("delta", {}).get("content", ""))
            assert response.status == 200 and b"data: [DONE]" in blob and json.loads("".join(text))["result"] == label["answer"]
            return {"seed_index": index, "oracle_ok": True, "request_id": response.getheader("X-Request-Id")}
        finally:
            client.close()

    with ThreadPoolExecutor(max_workers=8) as pool:
        return list(pool.map(request, enumerate(seeds)))


def gateway_config(path, ports, gateway_port, qdrant_port, service_port):
    mapping = {28093: gateway_port, 6333: qdrant_port, 18191: service_port, 18193: service_port}
    mapping.update({19011 + i: number for i, number in enumerate(ports)})
    text = fixture.CONFIG.read_text("utf-8").replace("Qwen3.6-27B-INT4", MODEL)
    old = "auth:\n  api_keys: []\n  allow_anonymous: true"
    assert text.count(old) == 1
    text = text.replace(old, f"auth:\n  api_keys: ['{KEY}']\n  allow_anonymous: false\n  key_tenants:\n    '{KEY}': test-routecache")
    text = re.sub(r"127\.0\.0\.1:(\d+)", lambda m: f"127.0.0.1:{mapping[int(m[1])]}", text)
    text = re.sub(r"(?m)^(      collection:)\s+[^\n]+", r"\1 local_r3_ab", text)
    path.write_text(text, encoding="utf-8")


def run_face(output, face, input_rows, seeds, duration):
    directory = output / face
    directory.mkdir()
    env = {k: v for k, v in os.environ.items() if not k.startswith(("ROUTECACHE_", "QDRANT__", "MAAS_GATEWAY_"))}
    env.update(PYTHONUTF8="1", PYTHONIOENCODING="utf-8", HF_HUB_OFFLINE="1", NO_COLOR="1")
    env.update(AIPERF_DATASET_MMAP_CACHE_ENABLED="false", AIPERF_DATASET_MMAP_BASE_PATH=str(directory / "mmap"),
               TIKTOKEN_CACHE_DIR=str(AIPERF.parents[2] / "tiktoken-cache"), AIPERF_HTTP_CONNECTION_LIMIT="128")
    services = [TraceServer(node) for node in NODES]
    dependencies = fixture.ModelServer()
    for server in [*services, dependencies]:
        threading.Thread(target=server.serve_forever, daemon=True).start()
    backends = [server.server_port for server in services]
    try:
        with ExitStack() as stack:
            if face == "gateway":
                proxy_port, qdrant_port, grpc_port = fixture.port(), fixture.port(), fixture.port()
                qenv = env | {"QDRANT__SERVICE__HOST": "127.0.0.1", "QDRANT__SERVICE__HTTP_PORT": str(qdrant_port),
                              "QDRANT__SERVICE__GRPC_PORT": str(grpc_port), "QDRANT__TELEMETRY_DISABLED": "true",
                              "QDRANT__STORAGE__STORAGE_PATH": str(directory / "storage")}
                database = stack.enter_context(fixture.launch([fixture.QDRANT], directory, directory / "qdrant.log", qenv))
                fixture.wait_for(lambda: read_http(qdrant_port, "/"), database, "local Qdrant")
                assert read_http(qdrant_port, "/collections/local_r3_ab",
                                 {"vectors": {"size": 128, "distance": "Cosine"}}, "PUT")["result"]
                cfg = directory / "gateway.yaml"
                gateway_config(cfg, backends, proxy_port, qdrant_port, dependencies.server_port)
                genv = env | {"ROUTECACHE_PLANNING_POLICY_SHA256": fixture.POLICY, FLAG: "1",
                              "ROUTECACHE_PLANNING_DEFER_RERANK": "1", "ROUTECACHE_RERANK_NO_SPECULATION": "0",
                              "MAAS_GATEWAY_ENABLE_L3_DIAGNOSTICS": "1"}
                proxy = stack.enter_context(fixture.launch([fixture.GATEWAY, "-config", cfg], directory,
                                                           directory / "gateway.log", genv))
                fixture.wait_for(lambda: read_http(proxy_port, "/debug/cache"), proxy, "r3 gateway")
                urls = [proxy_port]
            else:
                urls = backends
            fixture.record_rows(directory / "seeds.jsonl", prime(urls, seeds))
            if face == "gateway":
                def primed():
                    count = read_http(qdrant_port, "/collections/local_r3_ab")["result"]["points_count"]
                    state = read_http(proxy_port, "/debug/cache")
                    index = state["semantic_l3"]["stage1_index"]
                    return state if count == 64 and index["ready"] and index["entries"] == 64 else None
                fixture.write_json(directory / "cache-before.json", fixture.wait_for(primed, proxy, "64 durable indexed seeds"))
            for server in services:
                with server.lock:
                    assert not server.active
                    server.events.clear()
                    server.scrapes.clear()
                    server.peak = 0
            command = [AIPERF, "profile", "--model", MODEL]
            for number in urls:
                command += ["--url", f"http://127.0.0.1:{number}"]
            command += ["--url-strategy", "round_robin", "--api-key", KEY, "--endpoint-type", "chat", "--streaming",
                        "--input-file", output / "inputs.jsonl", "--custom-dataset-type", "raw_payload",
                        "--dataset-sampling-strategy", "sequential", "--concurrency", "64",
                        "--benchmark-duration", str(duration or 180), "--benchmark-grace-period", "90", "--request-timeout-seconds", "30",
                        "--wait-for-model-timeout", "0", "--tokenizer", "builtin", "--use-server-token-count", "--random-seed", "20261119",
                        "--workers-max", "4", "--record-processors", "2", "--export-level", "raw", "--export-http-trace",
                        "--no-gpu-telemetry", "--no-server-metrics", "--ui", "none", "--log-level", "WARNING",
                        "--artifact-dir", directory / "aiperf"]
            count_cap = None if duration else input_rows
            if count_cap is not None:
                command += ["--request-count", str(count_cap)]
            fixture.write_json(directory / "command.json", {"argv": [str(x) for x in command], "concurrency": 64,
                               "requests": count_cap, "issue_seconds": duration,
                               "input_sha256": fixture.digest(output / "inputs.jsonl")})
            print(f"{face}: AIPerf C64/{str(duration) + 's' if duration else count_cap} starts", flush=True)
            with fixture.launch(command, directory, directory / "aiperf.log", env) as client:
                # Avoid stopping AIPerf while it is draining or exporting records.
                if client.wait(timeout=325) != 0:
                    raise RuntimeError(f"AIPerf {face} failed. Inspect {directory / 'aiperf.log'}")
            if face == "gateway":
                fixture.write_json(directory / "cache-after.json", read_http(proxy_port, "/debug/cache"))
            assert all(server.active == 0 and not server.calls["fixture_errors"] for server in services)
            assert not dependencies.calls["fixture_errors"]
            fixture.record_rows(directory / "mock.jsonl", [event for server in services for event in server.events])
            fixture.record_rows(directory / "mock-metrics-scrapes.jsonl",
                                [value | {"node": server.node_id} for server in services for value in server.scrapes])
            fixture.write_json(directory / "nodes.json", [
                {"address": f"127.0.0.1:{s.server_port}", "node": s.node_id, "gateway_id": s.gateway_id, "requests": len(s.events),
                 "peak": s.peak, "prefill_ms": s.first_ms, "fragment_interval_ms": s.token_ms} for s in services])
            report = json.loads((directory / "aiperf/profile_export_aiperf.json").read_bytes())
            assert report["is_complete"] and not report["was_cancelled"]
            print(f"{face}: AIPerf complete, {sum(len(s.events) for s in services)} Mock generations", flush=True)
    finally:
        for server in [*services, dependencies]:
            server.shutdown()
            server.server_close()


def main():
    parser = argparse.ArgumentParser()
    limit = parser.add_mutually_exclusive_group(required=True)
    limit.add_argument("--count", type=int)
    limit.add_argument("--duration", type=int)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--baseline-archive", type=Path)
    parser.add_argument("--gateway-binary", type=Path)
    parser.add_argument("--gateway-config", type=Path)
    args = parser.parse_args()
    if args.gateway_binary:
        fixture.GATEWAY = args.gateway_binary.resolve(strict=True)
    if args.gateway_config:
        fixture.CONFIG = args.gateway_config.resolve(strict=True)
    input_rows = 20000 if args.duration else args.count
    assert input_rows >= 64 and input_rows % 8 == 0
    output = args.out.resolve()
    output.mkdir()
    seeds = staged_inputs(output, input_rows)
    input_sha = fixture.digest(output / "inputs.jsonl")
    fixture.write_json(output / "manifest.json", {"concurrency": 64, "requests_per_face": args.count, "seeds_per_face": 64,
                       "issue_seconds": args.duration, "input_rows": input_rows,
                       "group_mix": {"semantic": input_rows // 2, "new": input_rows // 2},
                       "model_alias": MODEL, "origin_corpus_sha256": fixture.INPUT_HASH,
                       "inputs_sha256": input_sha,
                       "gateway_sha256": fixture.digest(fixture.GATEWAY),
                       "gateway_config_sha256": fixture.digest(fixture.CONFIG), "mock_output_units": UNITS,
                       "queue_policy": "min(1500, max(0, active-16)*40) ms",
                       "embedding_injected_ms": fixture.DELAYS["embedding_ms"], "rerank_injected_ms": fixture.DELAYS["rerank_ms"],
                       "schedule": "within each eight original rows send 0,1,2,3,5,4,7,6; same order in both arms",
                       "mock_exposes_observed_running_waiting_and_completion_metrics": True,
                       "baseline_archive": str(args.baseline_archive.resolve()) if args.baseline_archive else None,
                       "r3": True, "gateway_detailed_diagnostics": True, "formal_acceptance": False})
    if args.baseline_archive is None:
        run_face(output, "baseline", input_rows, seeds, args.duration)
    else:
        old = args.baseline_archive.resolve()
        command = json.loads((old / "command.json").read_bytes())
        assert command["concurrency"] == 64 and command["issue_seconds"] == args.duration
        assert command["requests"] is None and "--no-server-metrics" in command["argv"] and command["input_sha256"] == input_sha
        target = output / "baseline"
        artifacts = target / "aiperf"
        artifacts.mkdir(parents=True)
        for name in ("command.json", "seeds.jsonl", "mock.jsonl", "nodes.json"):
            shutil.copyfile(old / name, target / name)
        for name in ("profile_export.jsonl", "profile_export_raw.jsonl", "profile_export_aiperf.json"):
            shutil.copyfile(old / "aiperf" / name, artifacts / name)
        print("baseline: reused the matching 60s direct archive", flush=True)
    run_face(output, "gateway", input_rows, seeds, args.duration)


if __name__ == "__main__":
    main()
