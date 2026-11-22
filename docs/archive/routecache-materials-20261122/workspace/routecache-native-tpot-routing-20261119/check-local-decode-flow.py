"""Smoke /v1/chat/completions through Linux gateway and vLLM metric fixture."""
from __future__ import annotations

from contextlib import ExitStack, contextmanager
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import threading
import time


HERE = Path(__file__).resolve().parent
BASE = json.loads((HERE / "control.json").read_bytes())
MODEL = BASE["models"][0]["name"]
EXPORT_MODEL = BASE["models"][0]["backend_model"]


class SimulatedVLLM(ThreadingHTTPServer):
    def __init__(self, first_seconds, decode_ms):
        super().__init__(("127.0.0.1", 0), Wire)
        self.first_seconds = first_seconds
        self.decode_ms = decode_ms
        self.samples = 0
        self.sample_mutex = threading.Lock()

    def metrics(self):
        with self.sample_mutex:
            self.samples += 10
            count = self.samples
        labels = f'{{model_name="{EXPORT_MODEL}",engine="0"}}'
        return "".join(f"vllm:{k}{labels} {value}\n" for k, value in [
            ("inter_token_latency_seconds_sum", count * self.decode_ms / 1000),
            ("inter_token_latency_seconds_count", count),
            ("num_requests_running", 0),
            ("num_requests_waiting", 0),
            ("gpu_cache_usage_perc", .1),
        ]).encode()


class Wire(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path == "/metrics":
            body = self.server.metrics()
        elif self.path == "/v1/models":
            body = json.dumps({"data": [{"id": EXPORT_MODEL}]}).encode()
        elif self.path in ("/health", "/healthz", "/readyz"):
            body = b"ok"
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        self.rfile.read(int(self.headers.get("content-length", "0")))
        if self.path != "/v1/chat/completions":
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Connection", "close")
        self.end_headers()
        common = {"id": "chatcmpl-local", "object": "chat.completion.chunk", "model": EXPORT_MODEL, "created": 1}
        def send(delta, finish=None):
            event = common | {"choices": [{"index": 0, "delta": delta, "finish_reason": finish}]}
            self.wfile.write(b"data: " + json.dumps(event).encode() + b"\n\n")
            self.wfile.flush()
        send({"role": "assistant"})
        time.sleep(self.server.first_seconds)
        send({"content": "42"})
        send({}, "stop")
        usage = common | {"choices": [], "usage": {"prompt_tokens": 8, "completion_tokens": 2, "total_tokens": 10}}
        self.wfile.write(b"data: " + json.dumps(usage).encode() + b"\n\ndata: [DONE]\n\n")
        self.close_connection = True


@contextmanager
def backend(first, decode):
    with SimulatedVLLM(first, decode) as server:
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            worker.join(timeout=5)


def gateway_request(port, number):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        body = {"model": MODEL, "messages": [{"role": "user", "content": f"Case {number}. Give the integer."}],
                "temperature": 0, "max_tokens": 12, "stream": True, "stream_options": {"include_usage": True}}
        conn.request("POST", "/v1/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"})
        response = conn.getresponse()
        raw = response.read()
        if response.status != 200:
            raise RuntimeError(f"chat HTTP {response.status}: {raw[:256]!r}")
        frames = [x.removeprefix(b"data: ") for x in raw.splitlines() if x.startswith(b"data: ")]
        assert frames[-1] == b"[DONE]" and frames.count(b"[DONE]") == 1
        choices = [ch for frame in frames[:-1] for ch in json.loads(frame).get("choices", [])]
        assert "".join(c.get("delta", {}).get("content", "") or "" for c in choices) == "42"
        assert [x["finish_reason"] for x in choices if x.get("finish_reason")] == ["stop"]
        return response.getheader("X-Backend-Id")
    finally:
        conn.close()


def verify(program, temp, endpoints, weight):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    config = json.loads(json.dumps(BASE))
    config["server"]["listen"] = f"127.0.0.1:{port}"
    config["models"][0]["endpoints"] = [{"id": key, "url": f"http://127.0.0.1:{p}", "weight": 1} for key, p in endpoints.items()]
    config["cache"]["enabled"] = False
    config["cache"]["l3"]["enabled"] = False
    config["routing"]["tie_epsilon"] = .25
    config["routing"]["weights"]["tpot"] = weight
    path = temp / f"profile-{weight}.json"
    path.write_text(json.dumps(config))
    logs = temp / f"gateway-{weight}.log"
    with logs.open("w") as log:
        process = subprocess.Popen([program, "-config", path], stdout=log, stderr=subprocess.STDOUT, cwd=temp)
        try:
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    raise RuntimeError(f"gateway exited: {logs.read_text()[-1200:]}")
                with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as check:
                    if check.connect_ex(("127.0.0.1", port)) == 0:
                        break
                time.sleep(.10)
            else:
                raise TimeoutError("gateway listener not ready")
            time.sleep(3.1)
            origins = [gateway_request(port, i) for i in range(12)]
        finally:
            process.terminate()
            try:
                process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
    text = logs.read_text()
    count = text.count("first_token_decode_preferred=true")
    if weight:
        assert count >= 5 and origins[2:].count("fast-decode") >= 8, (origins, count)
    else:
        assert count == 0, (origins, count)
    return {"weight":weight, "wire_correct":len(origins), "replay_backend_order":origins, "admitted_decode_changes":count}


def main():
    with ExitStack() as stack:
        workspace = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="routecache-tpot-wire-")))
        gateway = workspace / "gateway"
        shutil.copyfile(HERE / "gateway", gateway)
        gateway.chmod(0o700)
        endpoints = {"fast-first": stack.enter_context(backend(.080, 90)),
                     "fast-decode": stack.enter_context(backend(.084, 35))}
        proofs = [verify(gateway, workspace, endpoints, w) for w in (0, .15)]
    result = {"scope":"local HTTP fixture with the vLLM 0.19.1 counter family",
              "simulated_backend_tpot_ms":[90,35],"controls":proofs}
    (HERE/"local-wire.safe.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
