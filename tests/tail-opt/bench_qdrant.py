#!/usr/bin/env python3
"""Build a synthetic collection with the experiment's shape and time the queries.

The preserved evidence directory must not be modified, so this script creates
its own collection with the same schema (8 fence payload keys, 512-dim cosine
vectors, one point per stored profile) and compares the gateway's search body
against a point fetch by id.
"""
from __future__ import annotations

import argparse
import json
import random
import socket
import statistics
import subprocess
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


def post(url: str, payload: dict, timeout: float = 60, method: str = "POST"):
    data = json.dumps(payload, ensure_ascii=False).encode()
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"}, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def get(url: str, timeout: float = 60):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return json.load(r)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--qdrant-exe", required=True)
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--points", type=int, default=5000)
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        http_port = s.getsockname()[1]
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        grpc_port = s.getsockname()[1]

    work = Path(args.workdir)
    work.mkdir(parents=True, exist_ok=True)
    cfg = {"telemetry_disabled": True, "log_level": "WARN",
           "service": {"host": "127.0.0.1", "http_port": http_port, "grpc_port": grpc_port},
           "storage": {"storage_path": str(work / "data"), "snapshots_path": str(work / "snapshots"),
                       "temp_path": str(work / "temp"),
                       "performance": {"max_search_threads": 4, "max_optimization_threads": 2}}}
    cfg_path = work / "bench.yaml"
    cfg_path.write_text(json.dumps(cfg), encoding="utf-8")
    log = (work / "bench-qdrant.log").open("w", encoding="utf-8")
    proc = subprocess.Popen([args.qdrant_exe, "--config-path", str(cfg_path)], stdout=log, stderr=subprocess.STDOUT)
    try:
        deadline = time.time() + 60
        while time.time() < deadline:
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{http_port}/readyz", timeout=1) as r:
                    if r.status < 500:
                        break
            except Exception:
                time.sleep(0.3)
        else:
            raise SystemExit("qdrant did not start")

        coll = "bench"
        try:
            post(f"http://127.0.0.1:{http_port}/collections/{coll}", {"vectors": {"size": 512, "distance": "Cosine"}}, method="PUT")
        except Exception:
            pass

        rng = random.Random(7)
        scopes = {k: f"scope-{k}" for k in
                  ("tenant_scope", "model_scope", "revision_scope", "knowledge_scope",
                   "constraint_scope", "extra_scope", "prompt_scope")}
        base_vec = [rng.gauss(0, 1) for _ in range(512)]
        points = []
        for i in range(args.points):
            payload = {"entry_kind": "routecache_semantic", **scopes}
            payload["question"] = "第 %d 题：请简要说明「主题%d」的三个要点。" % (i, i)
            payload["evidence"] = ""
            payload["session"] = "x" * 200
            payload["slots"] = {"quantity": str(i)}
            payload["stored_at"] = 1790000000
            payload["expires_at"] = 1790000000 + 86400
            payload["value"] = "YQ=="
            payload["content_type"] = "application/json"
            vec = [b + rng.gauss(0, 0.35) for b in base_vec]
            points.append({"id": "%08x-0000-0000-0000-000000000000" % i, "vector": vec, "payload": payload})
        t0 = time.perf_counter()
        for chunk in range(0, len(points), 256):
            post(f"http://127.0.0.1:{http_port}/collections/{coll}/points?wait=true",
                 {"points": points[chunk:chunk + 256]}, method="PUT")
        print(f"loaded {len(points)} points in {time.perf_counter()-t0:.1f}s")

        base = f"http://127.0.0.1:{http_port}/collections/{coll}"
        info = get(base)
        print("points_count:", info["result"]["points_count"])

        filt = {"must": [{"key": "entry_kind", "match": {"value": "routecache_semantic"}}]}
        for key, value in scopes.items():
            filt["must"].append({"key": key, "match": {"value": value}})
        ids = [p["id"] for p in points[:3]]
        narrowed = {"must": filt["must"] + [{"has_id": ids}]}

        body = {"query": base_vec, "filter": narrowed, "limit": 20, "with_payload": {"exclude": ["session"]}}
        body_full = {"query": base_vec, "filter": filt, "limit": 20, "with_payload": {"exclude": ["session"]}}
        body_novec = {"query": base_vec, "filter": narrowed, "limit": 20, "with_payload": True}

        def timeit(fn, n=40):
            vals = []
            for _ in range(n):
                t = time.perf_counter()
                fn()
                vals.append((time.perf_counter() - t) * 1000)
            return vals

        def p95(v):
            return sorted(v)[max(0, int(len(v) * 0.95) - 1)]

        for label, b in (("search has_id(3) ", body), ("search no has_id   ", body_full),
                         ("search with_payload", body_novec)):
            v = timeit(lambda b=b: post(base + "/points/query", b))
            print(f"{label} mean={statistics.fmean(v):7.2f}ms p95={p95(v):7.2f}ms max={max(v):7.2f}ms")

        v = timeit(lambda: get(base + "/points/" + ids[0]))
        print(f"point fetch by id     mean={statistics.fmean(v):7.2f}ms p95={p95(v):7.2f}ms max={max(v):7.2f}ms")

        for workers in (16, 64):
            def burst(workers=workers):
                with ThreadPoolExecutor(max_workers=workers) as pool:
                    list(pool.map(lambda _: post(base + "/points/query", body), range(128)))
            t = time.perf_counter()
            burst()
            wall = (time.perf_counter() - t) * 1000
            print(f"128 searches, {workers:3} workers: wall={wall:7.1f}ms -> {128000/wall:7.0f} q/s")

        if args.out:
            Path(args.out).write_text(json.dumps({"points": args.points}, ensure_ascii=False, indent=2), encoding="utf-8")
    finally:
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


if __name__ == "__main__":
    main()
