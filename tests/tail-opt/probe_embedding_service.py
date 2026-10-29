#!/usr/bin/env python3
"""Probe the local BGE embedding / rerank services directly.

If two different questions produce the same vector (or the same rerank logit),
the dependency is returning a stale result and the L3 decision pipeline is
scoring against the wrong text.
"""
from __future__ import annotations

import json
import math
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NATIVE = ROOT.parent / "tools" / "l3"


def post(url: str, payload: dict, timeout: float = 120) -> dict:
    data = json.dumps(payload, ensure_ascii=False).encode()
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.load(response)


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def main() -> None:
    free = lambda: int(subprocess.run(
        ["python", "-c", "import socket;s=socket.socket();s.bind(('127.0.0.1',0));print(s.getsockname()[1]);s.close()"],
        capture_output=True, text=True).stdout.strip())
    eport = free()
    emb_log = ROOT.parent / "tail-diag-embed-probe.log"
    handle = emb_log.open("w", encoding="utf-8")
    proc = subprocess.Popen([str(NATIVE / "llamacpp-cuda" / "llama-server.exe"), "-m",
                              str(NATIVE / "models" / "bge-small-zh-v1.5-f16.gguf"),
                              "--host", "127.0.0.1", "--port", str(eport), "--embedding", "-c", "2048",
                              "-np", "8", "-t", "4", "--no-webui", "-ngl", "99", "--device", "CUDA0"],
                             stdout=handle, stderr=subprocess.STDOUT)
    try:
        deadline = time.time() + 180
        while time.time() < deadline:
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{eport}/health", timeout=1) as r:
                    if r.status < 500:
                        break
            except Exception:
                time.sleep(0.5)
        else:
            raise SystemExit("embedding server did not become healthy")

        queries = [
            "第 10 题：请简要说明「车险的报案时限」的三个要点。",
            "第 10 题：「车险的报案时限」的三个要点是什么？",
            "第 10 题：关于「车险的报案时限」，如果只保留最核心的三条结论，你会怎么概括？",
            "第 38 题：请简要说明「停车位的租赁方式」的三个要点。",
        ]
        vecs = []
        for q in queries:
            out = post(f"http://127.0.0.1:{eport}/v1/embeddings", {"model": "BAAI/bge-small-zh-v1.5", "input": q})
            vecs.append(out["data"][0]["embedding"])
        print(f"vector dim={len(vecs[0])}")
        for i, q in enumerate(queries):
            print(f"  [{i}] {q[:48]}")
        print("\npairwise cosine:")
        for i in range(len(vecs)):
            for j in range(i + 1, len(vecs)):
                print(f"  v{i}·v{j} = {cosine(vecs[i], vecs[j]):.6f}")
        same = [i for i in range(len(vecs)) if all(abs(a - b) < 1e-12 for a, b in zip(vecs[0], vecs[i]))]
        print(f"\nvectors identical to v0: {same}")
        print(f"v0 == v1 (different question, same intent)? {all(abs(a-b)<1e-12 for a,b in zip(vecs[0],vecs[1]))}")
    finally:
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


if __name__ == "__main__":
    main()
