#!/usr/bin/env python3
"""Bounded OpenAI-compatible BGE INT8 embedding for the engineering profile."""

# --- 模块边界声明 ---
# 模块: M19 ONNX Embedding 侧车 (services/embedding-onnx/)
# 职责: 承载本地 ONNX 向量推理、动态合批与 HTTP 接口。
# 允许修改: services/embedding-onnx/ 下的文件。
# 禁止修改: 网关缓存准入、语义裁决和路由策略由各自模块维护。
# 接口文档: docs/interfaces/embedding-onnx.md
# 改接口时必须同步: docs/interfaces/embedding-onnx.md
# ---

import argparse
import concurrent.futures
import http.server
import json
import queue
import threading
import time
from pathlib import Path

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer


MODEL = "BAAI/bge-small-zh-v1.5"
MAX_BATCH = 32
MAX_QUEUE = 128
BATCH_WINDOW_SECONDS = 0.002
MAX_BODY_BYTES = 256 * 1024


class Embedder:
    def __init__(self, model_dir, threads):
        self.tokenizer = Tokenizer.from_file(str(model_dir / "tokenizer.json"))
        self.tokenizer.enable_truncation(512)
        self.tokenizer.enable_padding(pad_id=0, pad_token="[PAD]")
        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        options.inter_op_num_threads = 1
        self.session = ort.InferenceSession(
            model_dir / "model_int8.onnx", options, providers=["CPUExecutionProvider"]
        )
        self.inputs = [item.name for item in self.session.get_inputs()]
        self.output = self.session.get_outputs()[0].name
        if self.encode(["准备完成"]).shape != (1, 512):
            raise RuntimeError("unexpected BGE embedding dimensions")

    def encode(self, texts):
        encoded = self.tokenizer.encode_batch(texts)
        fields = {
            "input_ids": [item.ids for item in encoded],
            "attention_mask": [item.attention_mask for item in encoded],
            "token_type_ids": [item.type_ids for item in encoded],
        }
        inputs = {name: np.asarray(fields[name], dtype=np.int64) for name in self.inputs}
        states = self.session.run([self.output], inputs)[0]
        cls = states[:, 0, :]
        norms = np.linalg.norm(cls, axis=1, keepdims=True)
        if not np.isfinite(cls).all() or not (norms > 0).all():
            raise RuntimeError("invalid BGE embedding")
        return cls / norms


class Batcher:
    def __init__(self, embedder):
        self.embedder = embedder
        self.queue = queue.Queue(MAX_QUEUE)
        threading.Thread(target=self.run, name="embedding-batch", daemon=True).start()

    def submit(self, texts):
        result = concurrent.futures.Future()
        self.queue.put_nowait((texts, result))
        try:
            return result.result(timeout=3)
        except concurrent.futures.TimeoutError:
            result.cancel()
            raise

    def run(self):
        next_item = None
        while True:
            item = next_item if next_item is not None else self.queue.get()
            next_item = None
            batches = [item]
            count = len(item[0])
            deadline = time.monotonic() + BATCH_WINDOW_SECONDS
            while count < MAX_BATCH:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                try:
                    item = self.queue.get(timeout=remaining)
                except queue.Empty:
                    break
                if count + len(item[0]) > MAX_BATCH:
                    next_item = item
                    break
                batches.append(item)
                count += len(item[0])
            active = [(items, result) for items, result in batches if result.set_running_or_notify_cancel()]
            if not active:
                continue
            try:
                vectors = self.embedder.encode([text for items, _ in active for text in items])
                offset = 0
                for items, result in active:
                    end = offset + len(items)
                    result.set_result(vectors[offset:end].tolist())
                    offset = end
            except Exception:
                for _, result in active:
                    if not result.done():
                        result.set_exception(RuntimeError("embedding inference failed"))


class EmbeddingHTTP(http.server.ThreadingHTTPServer):
    def __init__(self, address, batcher):
        super().__init__(address, Handler)
        self.batcher = batcher
        self.slots = threading.BoundedSemaphore(MAX_QUEUE)

    def process_request(self, request, client_address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        super().process_request(request, client_address)

    def process_request_thread(self, request, client_address):
        try:
            request.settimeout(5)
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def handle(self):
        try:
            super().handle()
        except (ConnectionError, TimeoutError):
            self.close_connection = True

    def log_message(self, *_):
        pass

    def respond(self, status, payload):
        data = json.dumps(payload, separators=(",", ":")).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/health":
            self.respond(200, {"status": "ready"})
        else:
            self.respond(404, {"error": "unknown endpoint"})

    def do_POST(self):
        if self.path != "/v1/embeddings":
            self.close_connection = True
            self.respond(404, {"error": "unknown endpoint"})
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= MAX_BODY_BYTES:
                self.close_connection = True
                self.respond(413, {"error": "invalid request length"})
                return
            request = json.loads(self.rfile.read(size))
            if not isinstance(request, dict) or request.get("model", MODEL) != MODEL:
                raise ValueError("invalid model")
            items = request.get("input")
            if isinstance(items, str):
                items = [items]
            if not isinstance(items, list) or not 0 < len(items) <= MAX_BATCH or not all(
                isinstance(item, str) and item.strip() for item in items
            ):
                raise ValueError("invalid input")
        except (ValueError, UnicodeError):
            self.respond(400, {"error": "expected nonempty embedding text"})
            return
        try:
            vectors = self.server.batcher.submit(items)
        except (queue.Full, concurrent.futures.TimeoutError):
            self.respond(503, {"error": "embedding capacity unavailable"})
            return
        except (RuntimeError, ValueError, KeyError):
            self.respond(502, {"error": "embedding inference failed"})
            return
        self.respond(200, {"object": "list", "model": MODEL, "data": [
            {"object": "embedding", "index": i, "embedding": vector}
            for i, vector in enumerate(vectors)
        ]})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model-dir", type=Path, default=Path("/opt/bge"))
    parser.add_argument("--listen", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--threads", type=int, default=4)
    args = parser.parse_args()
    with EmbeddingHTTP((args.listen, args.port), Batcher(Embedder(args.model_dir, args.threads))) as server:
        server.serve_forever()


if __name__ == "__main__":
    main()
