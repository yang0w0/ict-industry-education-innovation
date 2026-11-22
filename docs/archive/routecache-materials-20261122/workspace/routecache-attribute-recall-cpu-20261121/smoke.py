"""Exercise the compiled gateway's YAML, fixture seed and chat endpoint on loopback."""

from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import secrets
import socket
import subprocess
from threading import Thread
import time

import httpx

from pipeline import OLD, ROOT, cpu, qdrant, read_plan


MODEL = "test-attribute-http"


def completion(answer):
    return {"id": "chatcmpl-attribute-fixture", "object": "chat.completion", "model": MODEL,
            "choices": [{"index": 0, "message": {"role": "assistant", "content": answer}, "finish_reason": "stop"}]}


class Origin(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def reply(self, data):
        output = json.dumps(data).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(output)))
        self.end_headers()
        self.wfile.write(output)

    def do_GET(self):
        self.reply({"status": "ok"})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        question = body["messages"][-1]["content"]
        answer = "4000秒" if "4000" in question else "900秒" if "到期" in question else "1条"
        self.reply(completion(answer))


@contextmanager
def origin():
    with ThreadingHTTPServer(("127.0.0.1", 0), Origin) as service:
        worker = Thread(target=service.serve_forever, daemon=True)
        worker.start()
        try:
            yield f"http://127.0.0.1:{service.server_port}"
        finally:
            service.shutdown()
            worker.join()


@contextmanager
def gateway(backend, embedding, rerank, vector, auth):
    config = json.loads((OLD / "G/gateway-config.safe.json").read_bytes())
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    config["server"]["listen"] = f"127.0.0.1:{port}"
    config["auth"] = {"api_keys": [auth], "key_tenants": {auth: "test-attribute-http"}}
    model = config["models"][0]
    model.update(name=MODEL, cache_revision="attribute-http-smoke-1")
    model["endpoints"] = [{**model["endpoints"][0], "url": backend}]
    l3 = config["cache"]["l3"]
    l3["attribute_reuse"] = {"enabled": True, **read_plan("selected-thresholds")["thresholds"]}
    l3.update(sync_budget_ms=2300, query_budget_ms=3500, knowledge_revision="attribute-http-smoke-1")
    l3["vector_store"].update(address=vector, collection="cpu_attribute")
    l3["embedding"].update(endpoint=embedding + "/v1/embeddings", timeout_ms=2000)
    l3["reranker"].update(endpoint=rerank + "/rerank", timeout_ms=2000)
    executable = ROOT / "gateway-attribute.exe"
    path = ROOT / "smoke.gateway.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    subprocess.run([executable, "-config", path, "-check-config"], cwd=ROOT, check=True, timeout=10)
    invalid = ROOT / "smoke.invalid.gateway.json"
    l3["attribute_reuse"]["embedding_floor"] = .74
    invalid.write_text(json.dumps(config), encoding="utf-8")
    invalid_run = subprocess.run([executable, "-config", invalid, "-check-config"], cwd=ROOT,
                                 capture_output=True, timeout=10)
    assert invalid_run.returncode != 0 and b"attribute_reuse" in invalid_run.stderr
    env = {key: value for key, value in os.environ.items() if not key.upper().startswith("ROUTECACHE_")}
    env.update(MAAS_GATEWAY_ENABLE_TEST_CACHE_FIXTURE="1", MAAS_GATEWAY_ENABLE_L3_DIAGNOSTICS="1", ROUTECACHE_EXACT_REWRITE="1")
    with (ROOT / "http-gateway.safe.log").open("wb") as log:
        process = subprocess.Popen([executable, "-config", path], cwd=ROOT, env=env, stdout=log,
                                   stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                   creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            address = f"http://127.0.0.1:{port}"
            with httpx.Client(trust_env=False, timeout=3) as client:
                for _ in range(80):
                    try:
                        if client.get(address + "/readyz").status_code == 200:
                            break
                    except httpx.HTTPError:
                        pass
                    if process.poll() is not None:
                        raise RuntimeError(f"gateway exited {process.returncode}")
                    time.sleep(.25)
                else:
                    raise RuntimeError("gateway failed readiness")
            yield address
        finally:
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=10)


def body(question, doc):
    return {"model": MODEL, "temperature": 0, "max_tokens": 16, "messages": [
            {"role": "system", "content": doc}, {"role": "user", "content": question}]}


def smoke():
    auth = "local-smoke-" + secrets.token_hex(16)
    a, b = "config A default TTL 1800", "config B default TTL 900"
    ttl = "跨实例共享缓存里的数据默认多久到期？"
    ranking = "重排器单次请求允许的候选数量上限是多少？"
    with origin() as source, qdrant("smoke") as vector:
        with cpu.model_server("http-embedding", "--embedding", "bge-small-zh-v1.5-f16.gguf", 4096, 4, 6) as emb:
            with cpu.model_server("http-rerank", "--reranking", "bge-reranker-base-q4_k_m.gguf", 4096, 4, 8) as rank:
                with gateway(source, emb, rank, vector, auth) as address, httpx.Client(
                    trust_env=False, timeout=12, headers={"Authorization": f"Bearer {auth}", "X-Tenant-Id": "test-attribute-http"}
                ) as client:
                    for question, answer in (("跨副本共享缓存层里的条目，默认会保留多长时间？", "1800秒"),
                                             ("调用重排接口时，一次最多会带上多少条候选？", "2条")):
                        seeded = client.post(address + "/__test/cache/seed",
                                             json={"request": body(question, a), "response": completion(answer), "store_semantic": True})
                        if seeded.status_code != 201:
                            raise RuntimeError((seeded.status_code, seeded.text[:250]))
                    for _ in range(80):
                        points = client.get(vector + "/collections/cpu_attribute").json()["result"]["points_count"]
                        if points == 2:
                            break
                        time.sleep(.25)
                    else:
                        raise RuntimeError("fixture profiles never became visible")
                    results = []
                    for label, question, doc, expected_hit, gold in (
                        ("ttl", ttl, a, True, "1800秒"),
                        ("rerank_limit", ranking, a, True, "2条"),
                        ("document_mismatch", ttl, b, False, "900秒"),
                        ("explicit_override", "本工单把 L2 缓存默认有效期临时改为 4000 秒，现在是多久？", a, False, "4000秒"),
                        ("different_attribute", "重排接口一次最多返回多少条候选结果？", a, False, "1条"),
                    ):
                        response = client.post(address + "/v1/chat/completions", json=body(question, doc))
                        response.raise_for_status()
                        layer = response.headers.get("X-Cache-Layer", "")
                        answer = response.json()["choices"][0]["message"]["content"]
                        results.append({"case": label, "layer": layer, "answer": answer, "expected_hit": expected_hit})
                        assert (layer == "L3") == expected_hit and answer == gold, results[-1]
    (ROOT / "http-smoke.safe.json").write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("HTTP passed", [r["case"] for r in results], flush=True)


if __name__ == "__main__":
    smoke()
