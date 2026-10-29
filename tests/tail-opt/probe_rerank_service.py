#!/usr/bin/env python3
"""Probe the local BGE reranker service directly.

Checks whether the reranker actually uses the query: the same document scored
against three different queries must produce three different logits. Identical
logits mean the service is answering from the document alone.
"""
from __future__ import annotations

import json
import subprocess
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NATIVE = ROOT.parent / "tools" / "l3"


def free_port() -> int:
    out = subprocess.run(["python", "-c",
                          "import socket;s=socket.socket();s.bind(('127.0.0.1',0));print(s.getsockname()[1]);s.close()"],
                         capture_output=True, text=True).stdout.strip()
    return int(out)


def post(url: str, payload: dict, timeout: float = 120):
    data = json.dumps(payload, ensure_ascii=False).encode()
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.load(response)


def main() -> None:
    rport = free_port()
    log = ROOT.parent / "tail-diag-rerank-probe.log"
    handle = log.open("w", encoding="utf-8")
    proc = subprocess.Popen([str(NATIVE / "llamacpp-cuda" / "llama-server.exe"), "-m",
                              str(NATIVE / "models" / "bge-reranker-base-q4_k_m.gguf"),
                              "--host", "127.0.0.1", "--port", str(rport), "--reranking", "-c", "1024",
                              "-np", "4", "-t", "4", "--no-webui", "-ngl", "99", "--device", "CUDA0"],
                             stdout=handle, stderr=subprocess.STDOUT)
    try:
        deadline = time.time() + 240
        while time.time() < deadline:
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{rport}/health", timeout=1) as r:
                    if r.status < 500:
                        break
            except Exception:
                time.sleep(0.5)
        else:
            raise SystemExit("reranker did not become healthy")

        doc = "第 10 题：请简要说明「车险的报案时限」的三个要点。"
        queries = [
            doc,
            "第 10 题：「车险的报案时限」的三个要点是什么？",
            "第 10 题：关于「车险的报案时限」，如果只保留最核心的三条结论，你会怎么概括？",
            "第 38 题：请简要说明「停车位的租赁方式」的三个要点。",
        ]
        for q in queries:
            out = post(f"http://127.0.0.1:{rport}/rerank",
                       {"model": "BAAI/bge-reranker-base", "query": q, "documents": [doc]})
            results = out.get("results") or out.get("data")
            print(f"query={q[:52]}")
            print(f"   -> {json.dumps(results, ensure_ascii=False)}")

        print("\n--- same query, different documents ---")
        for d in [doc, "第 38 题：请简要说明「停车位的租赁方式」的三个要点。",
                  "完全无关的内容：请介绍宇宙的起源。"]:
            out = post(f"http://127.0.0.1:{rport}/rerank",
                       {"model": "BAAI/bge-reranker-base", "query": queries[1], "documents": [d]})
            results = out.get("results") or out.get("data")
            print(f"doc={d[:46]} -> {json.dumps(results, ensure_ascii=False)}")
    finally:
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


if __name__ == "__main__":
    main()
