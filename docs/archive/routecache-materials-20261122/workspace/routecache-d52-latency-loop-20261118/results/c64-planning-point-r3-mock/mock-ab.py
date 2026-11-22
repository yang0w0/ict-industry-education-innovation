"""Run the frozen C64 planning corpus against r3 with local model substitutes."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from hashlib import file_digest, sha256, shake_256
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import json
import math
import os
import re
import socket
import subprocess
import threading
import time
from urllib.request import Request, urlopen


HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[1]
INPUTS = PROJECT.parent / "routecache-joint4030-local-20261118/inputs"
QDRANT = PROJECT.parent / "tools/l3/qdrant/qdrant.exe"
CONFIG = PROJECT / "results/c64-reranker-four-ts2/latency-loop-ts2-capture/gateway.yaml"
GATEWAY = HERE / "gateway-r3.exe"
MODEL = "Qwen3.6-27B-INT4"
INPUT_HASH = "991f2c4dc5905900577ef7e7e4ef491a3923e4f8c97f16b6b711650a464229f9"
LABELS_HASH = "4f9c2b8dcdc0f024f56b688366060c3c1df573389bf6c73db872dba0ce362c16"
POLICY = "14cba39b172e1138ffe4f49d96a9afcc91fa55a2cf9709c3de376d43540c889e"
COLLECTION = "local_r3_ab"
# Rounded typical D52 TS2 timings. These constants only determine the Mock traffic pace.
DELAYS = {"origin_first_chunk_ms": 320, "origin_finish_ms": 1550, "embedding_ms": 25, "rerank_ms": 31}
CLIENT_CONCURRENCY = 64


def digest(path):
    with path.open("rb") as source:
        return file_digest(source, "sha256").hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=True, allow_nan=False) + "\n", encoding="utf-8")


def task_key(question):
    header, body = question.strip().splitlines()[:2]
    rule, kind = re.match(r"^规则(\d+)：此处只做(存储预算|请求总量|费用预算|剩余容量)", header).groups()
    a, b, c = map(int, re.findall(r"[0-9]+", body)[:3])
    unit = re.search(r"(?i)\d+(mib|gib|tib|mb|gb|tb)", body)[1].lower() if kind == "存储预算" else ""
    return rule, kind, a, b, c, unit


def solve(question):
    _, kind, a, b, c, _ = task_key(question)
    if kind == "剩余容量":
        intermediate = a - b
        return f"{a}-{b}={intermediate},{intermediate}+{c}={intermediate+c}", intermediate + c
    intermediate = a * b
    return f"{a}*{b}={intermediate},{intermediate}*{c}={intermediate*c}", intermediate * c


def embedding(question):
    try:
        value = repr(task_key(question))
    except (AttributeError, ValueError, TypeError):
        # Startup probes do not carry a planning question.
        value = question
    return [(value - 127.5) / 128 for value in shake_256(value.encode()).digest(128)]


def load_inputs(name, limit):
    requests = []
    with (INPUTS / f"{name}.jsonl").open("rb") as raw, (INPUTS / f"{name}.labels.jsonl").open("rb") as labels:
        for i, (request, label) in enumerate(zip(raw, labels, strict=True)):
            if i == limit:
                break
            payload = json.loads(request)
            label = json.loads(label)
            canonical = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
            assert sha256(canonical.encode()).hexdigest() == label["payload_sha256"]
            assert sha256(payload["messages"][0]["content"].strip().encode()).hexdigest() == POLICY
            assert payload["stream"] and solve(payload["messages"][-1]["content"])[1] == label["answer"], (name, i)
            requests.append((request.strip(), label))
    assert len(requests) == limit
    return requests


class ModelServer(ThreadingHTTPServer):
    request_queue_size = 256
    daemon_threads = True

    def __init__(self):
        super().__init__(("127.0.0.1", 0), ModelHandler)
        self.calls = Counter()
        self.lock = threading.Lock()
        self.sequence = 0

    def record(self, kind):
        with self.lock:
            self.calls[kind] += 1
            self.sequence += 1
            return self.sequence


class ModelHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def handle(self):
        try:
            super().handle()
        except (BrokenPipeError, ConnectionResetError):
            pass

    def log_message(self, *_):
        pass

    def reply(self, body):
        raw = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if self.path == "/v1/models":
            self.reply({"object": "list", "data": [{"id": MODEL, "object": "model", "max_model_len": 32768}]})
        elif self.path == "/metrics":
            name = f'model_name="{MODEL}",engine="0"'
            raw = (
                f"vllm:num_requests_running{{{name}}} 0\n"
                f"vllm:num_requests_waiting{{{name}}} 0\n"
                f"vllm:kv_cache_usage_perc{{{name}}} 0\n"
            ).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
        else:
            self.reply({"status": "ok"})

    def do_POST(self):
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))))
            if self.path == "/v1/embeddings":
                self.server.record("embedding")
                time.sleep(DELAYS["embedding_ms"] / 1000)
                self.reply({"data": [{"embedding": embedding(body["input"])}]})
            elif self.path == "/rerank":
                self.server.record("rerank")
                time.sleep(DELAYS["rerank_ms"] / 1000)
                documents = body["documents"]
                if body["query"] == "routecache readiness probe":
                    matches = [True] * len(documents)
                else:
                    query = task_key(body["query"])
                    matches = [task_key(doc) == query for doc in documents]
                self.reply({"results": [{"index": i, "relevance_score": 12 if match else -12}
                                        for i, match in enumerate(matches)]})
            elif self.path == "/v1/chat/completions":
                self.stream(body)
            else:
                self.send_error(404)
        except (BrokenPipeError, ConnectionResetError):
            # Cancelled upstream calls can close before the stub has replied.
            pass
        except (KeyError, TypeError, ValueError, AttributeError):
            self.server.record("fixture_errors")
            self.send_error(400, "unsupported mock request")

    def stream(self, body):
        reason, answer = solve(body["messages"][-1]["content"])
        sequence = self.server.record("origins")
        common = {"id": f"chatcmpl-{self.server.server_port}-{sequence}", "model": MODEL,
                  "object": "chat.completion.chunk", "created": 1}
        first = common | {"choices": [{"index": 0, "delta": {"role": "assistant", "content":
                                        json.dumps({"reason": reason, "result": answer}, separators=(",", ":"))},
                                       "finish_reason": None}]}
        last = common | {"choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]}
        usage = common | {"choices": [], "usage": {"prompt_tokens": 128, "completion_tokens": 24, "total_tokens": 152}}
        data = lambda chunk: b"data: " + json.dumps(chunk).encode() + b"\n\n"
        head, tail = data(first), data(last) + data(usage) + b"data: [DONE]\n\n"
        time.sleep(DELAYS["origin_first_chunk_ms"] / 1000)
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Content-Length", str(len(head) + len(tail)))
        self.end_headers()
        self.wfile.write(head)
        self.wfile.flush()
        time.sleep(DELAYS["origin_finish_ms"] / 1000)
        self.wfile.write(tail)


def port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def read_http(number, path, value=None):
    request = Request(f"http://127.0.0.1:{number}{path}")
    if value is not None:
        request = Request(request.full_url, json.dumps(value).encode(),
                          {"Content-Type": "application/json"}, method="PUT")
    with urlopen(request, timeout=2) as r:
        return json.load(r)


def wait_for(fn, process, label, timeout=20):
    deadline = time.monotonic() + timeout
    error = None
    while time.monotonic() < deadline:
        if process is not None and process.poll() is not None:
            raise RuntimeError(f"{label}: process exited with {process.returncode}")
        try:
            result = fn()
            if result:
                return result
        except OSError as failure:
            error = failure
        time.sleep(.05)
    raise RuntimeError(f"timed out waiting for {label}: {error}")


@contextmanager
def launch(args, directory, log, env):
    with log.open("wb") as stream:
        child = subprocess.Popen([str(v) for v in args], cwd=directory, env=env, stdout=stream,
                                 stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            yield child
        finally:
            if child.poll() is None:
                child.terminate()
                child.wait(timeout=10)


def fire(gateway_port, requests, concurrency, label):
    active, peak = 0, 0
    lock, local = threading.Lock(), threading.local()

    def call(pair):
        nonlocal active, peak
        index, (body, oracle) = pair
        with lock:
            active += 1
            peak = max(active, peak)
        if not hasattr(local, "client"):
            local.client = http.client.HTTPConnection("127.0.0.1", gateway_port, timeout=20)
        start = time.perf_counter()
        result = {"index": index, "kind": oracle["kind"], "payload_sha256": oracle["payload_sha256"],
                  "oracle_answer": oracle["answer"]}
        try:
            local.client.request("POST", "/v1/chat/completions", body=body, headers={"Content-Type": "application/json"})
            response = local.client.getresponse()
            raw = response.read()
            result.update(status=response.status, request_id=response.getheader("X-Request-Id"),
                          layer=response.getheader("X-Cache-Layer"), cache=response.getheader("X-Cache-Status"))
            if response.status != 200:
                result["error"] = raw[:240].decode("utf-8", "replace")
                return result
            elements, terminal = [], []
            for line in raw.splitlines():
                if not line.startswith(b"data: ") or line == b"data: [DONE]":
                    continue
                for choice in json.loads(line[6:]).get("choices", []):
                    delta = choice.get("delta", {}).get("content")
                    if isinstance(delta, str):
                        elements.append(delta)
                    if choice.get("finish_reason"):
                        terminal.append(choice["finish_reason"])
            answer = json.loads("".join(elements))["result"]
            result.update(answer=answer, oracle_ok=type(answer) is int and answer == oracle["answer"],
                          done=b"data: [DONE]" in raw, finish=terminal)
            return result
        except (OSError, http.client.HTTPException, ValueError, KeyError) as error:
            result["error"] = str(error)
            local.client.close()
            return result
        finally:
            result["elapsed_ms"] = (time.perf_counter() - start) * 1000
            with lock:
                active -= 1

    began = time.perf_counter()
    with ThreadPoolExecutor(max_workers=concurrency, thread_name_prefix=label) as workers:
        rows = list(workers.map(call, enumerate(requests)))
    return rows, peak, time.perf_counter() - began


def lookup_rows(path, client_rows):
    by_id = {row.get("request_id"): row for row in client_rows}
    assert len(by_id) == len(client_rows) and None not in by_id
    seen = set()
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            try:
                event = json.loads(line)
            except ValueError:
                continue
            request_id = event.get("request_id")
            if event.get("msg") != "request" or request_id not in by_id:
                continue
            assert request_id not in seen, request_id
            seen.add(request_id)
            observation = event.get("semantic_observation", {})
            row = by_id[request_id]
            row["l3_ms"] = event["phase_segments"]["cache_semantic_ms"]
            row["semantic_reason"] = event.get("semantic_reason")
            row["point_marker"] = observation.get("planning_point_hit") is True
            row["verified_point"] = (
                row["point_marker"] and row.get("layer") == "L3" and row.get("oracle_ok") is True
                and row["semantic_reason"] == "verified_planning"
                and not any(observation.get(stage, {}).get("rpc_started") is True
                            for stage in ("embedding", "vector", "rerank"))
                and not event.get("request_execution_lookup_abandoned")
            )
    assert seen == by_id.keys(), f"{len(seen)} of {len(by_id)} request logs"


def record_rows(path, rows):
    with path.open("w", encoding="utf-8") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=True) + "\n")


def arm(directory, enabled, seeds, requests):
    directory.mkdir()
    qdrant_port, grpc_port, gateway_port = port(), port(), port()
    services = [ModelServer() for _ in range(5)]
    threads = [threading.Thread(target=server.serve_forever, daemon=True) for server in services]
    for thread in threads:
        thread.start()
    mock_ports = [server.server_port for server in services]
    loopback_ports = {28093: gateway_port, 6333: qdrant_port, 18191: mock_ports[-1], 18193: mock_ports[-1]}
    loopback_ports.update({19011 + i: mock_ports[i] for i in range(4)})
    yaml = re.sub(r"127\.0\.0\.1:(\d+)", lambda m: f"127.0.0.1:{loopback_ports[int(m[1])]}", CONFIG.read_text("utf-8"))
    yaml = re.sub(r"(?m)^(      collection:)\s+[^\n]+", rf"\1 {COLLECTION}", yaml)
    assert f"collection: {COLLECTION}" in yaml
    config_path = directory / "gateway.yaml"
    config_path.write_text(yaml, encoding="utf-8")
    env = {key: val for key, val in os.environ.items() if not key.startswith(("ROUTECACHE_", "QDRANT__"))}
    qdrant_env = env | {"QDRANT__SERVICE__HOST": "127.0.0.1", "QDRANT__SERVICE__HTTP_PORT": str(qdrant_port),
                       "QDRANT__SERVICE__GRPC_PORT": str(grpc_port), "QDRANT__STORAGE__STORAGE_PATH": str(directory / "storage"),
                       "QDRANT__TELEMETRY_DISABLED": "true"}
    gateway_env = env | {"ROUTECACHE_PLANNING_POLICY_SHA256": POLICY, "ROUTECACHE_PLANNING_POINT_LOOKUP": str(int(enabled)),
                         "ROUTECACHE_PLANNING_DEFER_RERANK": "1", "ROUTECACHE_RERANK_NO_SPECULATION": "0"}
    gateway_log = directory / "gateway.log"
    collection = lambda: read_http(qdrant_port, f"/collections/{COLLECTION}")["result"]
    cache = lambda: read_http(gateway_port, "/debug/cache")
    status = lambda: sum(server.calls.get("fixture_errors", 0) for server in services)
    try:
        with launch([QDRANT], directory, directory / "qdrant.log", qdrant_env) as database:
            wait_for(lambda: read_http(qdrant_port, "/"), database, "private Qdrant")
            created = read_http(qdrant_port, f"/collections/{COLLECTION}", {"vectors": {"size": 128, "distance": "Cosine"}})
            assert created["result"] is True
            with launch([GATEWAY, "-config", config_path], directory, gateway_log, gateway_env) as gateway:
                wait_for(lambda: cache(), gateway, "gateway cache endpoint")
                # The main window starts from the same 64 completed independent seed writes.
                seed_rows, _, _ = fire(gateway_port, seeds, 8, "prime")
                record_rows(directory / "seeds.jsonl", seed_rows)
                assert all(good(row) and not row.get("layer") for row in seed_rows), "invalid seed response"
                wait_for(lambda: collection().get("points_count") == len(seeds), database, "all seeds persisted")
                before = cache()
                write_json(directory / "before-cache.json", before)
                print(f"{directory.name}: primed {len(seeds)} points, submitting {len(requests)} requests", flush=True)
                rows, peak, duration = fire(gateway_port, requests, CLIENT_CONCURRENCY, directory.name)
                after = cache()
                write_json(directory / "after-cache.json", after)
                record_rows(directory / "client-raw.jsonl", rows)
                assert peak == CLIENT_CONCURRENCY and status() == 0, (peak, status())
                lookup_rows(gateway_log, rows)
                record_rows(directory / "requests.jsonl", rows)
                assert all(good(row) for row in rows), "transport, completion or answer failure"
                assert all(row["verified_point"] == row["point_marker"] for row in rows), "unbound point marker"
                assert sum(row["layer"] == "L3" and row["kind"] == "new" for row in rows) == 0, "new request reused"
                counters = {
                    lane: {k: value - before["semantic_l3"]["rpc"][lane][k] for k, value in after["semantic_l3"]["rpc"][lane].items()}
                    for lane in ("lookup", "background")}
                print(f"{directory.name}: full responses and access log matched, point hits {sum(r['verified_point'] for r in rows)}", flush=True)
                return rows, {"peak": peak, "duration_s": duration, "seed_correct": len(seeds), "rpc_delta": counters,
                              "config_sha256": digest(config_path), "gateway_log_sha256": digest(gateway_log),
                              "requests_sha256": digest(directory / "requests.jsonl"),
                              "flag": gateway_env["ROUTECACHE_PLANNING_POINT_LOOKUP"]}
    finally:
        for service in services:
            service.shutdown()
            service.server_close()


def good(row):
    return (row.get("status") == 200 and not row.get("error") and row.get("done") is True
            and row.get("finish") == ["stop"] and row.get("oracle_ok") is True)


def percentile(values, p):
    values = sorted(values)
    if not values:
        return None
    position = (len(values) - 1) * p
    left, right = math.floor(position), math.ceil(position)
    return values[left] + (values[right] - values[left]) * (position - left)


def dist(values):
    return {"n": len(values), "p50": percentile(values, .5), "p99": percentile(values, .99)}


def compare(off, on):
    assert not any(row["verified_point"] for row in off)
    assert all(a["payload_sha256"] == b["payload_sha256"] and a["kind"] == b["kind"] for a, b in zip(off, on, strict=True))
    assert len(set(row["payload_sha256"] for row in on)) == len(on)
    pairs = list(zip(off, on, strict=True))
    hits_off = {a["index"] for a in off if a["layer"] == "L3" and a["oracle_ok"]}
    hits_on = {b["index"] for b in on if b["layer"] == "L3" and b["oracle_ok"]}
    semantic = [(a, b) for a, b in pairs if b["kind"] == "semantic"]
    point = [(a, b) for a, b in pairs if b["verified_point"]]
    common = [(a, b) for a, b in semantic if b["index"] in hits_off & hits_on]
    assert len(semantic) * 2 == len(on)

    def paired(rows):
        x, y = ([r[i]["l3_ms"] for r in rows] for i in (0, 1))
        d = [b - a for a, b in zip(x, y, strict=True)]
        return {"off_ms": dist(x), "on_ms": dist(y), "paired_on_minus_off_ms": dist(d),
                "slower_by_more_than_5ms": sum(v > 5 for v in d), "faster_by_more_than_5ms": sum(v < -5 for v in d)}

    return {"paired_requests": len(on), "semantic_requests": len(semantic),
            "correct": {"off": len(hits_off), "on": len(hits_on), "retained": len(hits_off & hits_on),
                        "gained": len(hits_on - hits_off), "lost": len(hits_off - hits_on)},
            "point_hits": len(point), "wrong_cache_hits": 0, "transport_failures": 0, "wrong_answers": 0,
            "paired": {"all": paired(pairs), "semantic": paired(semantic), "common_correct_hits": paired(common),
                       "point_on": paired(point),
                       "semantic_without_point_on": paired([(a, b) for a, b in semantic if not b["verified_point"]]),
                       "common_hits_without_point_on": paired([(a, b) for a, b in common if not b["verified_point"]])}}


def main():
    args = argparse.ArgumentParser()
    args.add_argument("--requests", type=int, default=2000)
    args.add_argument("--out", type=Path, required=True)
    opts = args.parse_args()
    out = opts.out.resolve()
    out.mkdir()
    observed = (digest(INPUTS / "main.jsonl"), digest(INPUTS / "main.labels.jsonl"))
    assert observed == (INPUT_HASH, LABELS_HASH), observed
    seeds, requests = load_inputs("seed", 64), load_inputs("main", opts.requests)
    off, a = arm(out / "off", False, seeds, requests)
    on, b = arm(out / "on", True, seeds, requests)
    summary = {"scope": "local Mock model services, real r3 Go gateway and local Qdrant", "formal_acceptance": False,
               "same_corpus_sha256": observed[0], "same_labels_sha256": observed[1], "origin_delay_model": DELAYS,
               "gateway_sha256": digest(GATEWAY), "off": a, "on": b, **compare(off, on)}
    write_json(out / "summary.json", summary)
    print(json.dumps(summary["correct"] | {"point_hits": summary["point_hits"], "out": str(out)}, ensure_ascii=True), flush=True)


if __name__ == "__main__":
    main()
