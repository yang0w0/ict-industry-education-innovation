#!/usr/bin/env python3
"""Reproduce one intent's L3 decisions with the per-request diagnostic enabled.

Purpose: separate the *matching rule* rejections (low_margin, slot_conflict)
from the *dependency* rejections (timeout) without load pressure in the way.
It replays real trace rows against a real gateway with real Qdrant / BGE
embedding / BGE reranker, and extracts the `l3_diagnostic` stage record for
every request from the access log.

Usage:
  python tests/tail-opt/diagnose_l3_match.py --trace <measured.jsonl> \\
      --intents anchor-0010,anchor-0038 --out <evidence-dir>
"""
from __future__ import annotations

import argparse
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "tail-opt"))
import verify_fixes as vf  # noqa: E402
import reproduce as base  # noqa: E402

KEY = "sk-diag-local"
TENANT = "test-diag"
MODEL = "test-mock"


def post(url: str, payload: dict, timeout: float = 120) -> dict:
    """POST a chat completion. The body may be JSON or SSE; only the status matters."""
    data = json.dumps(payload, ensure_ascii=False).encode()
    req = urllib.request.Request(url, data=data, headers={
        "Authorization": "Bearer " + KEY, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        raw = response.read().decode("utf-8", "replace")
        status = response.status
        ctype = response.headers.get("Content-Type", "")
        request_id = response.headers.get("X-Request-Id", "")
    if "json" in ctype:
        try:
            out = json.loads(raw)
            out["_status"] = status
            out["_request_id"] = request_id
            return out
        except Exception:
            pass
    return {"status": status, "sse_bytes": len(raw), "_status": status, "_request_id": request_id}


def get(url: str, timeout: float = 60) -> dict:
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + KEY})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.load(response)


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--trace", required=True)
    ap.add_argument("--intents", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--per-intent", type=int, default=12)
    ap.add_argument("--gap", type=float, default=0.35, help="seconds between requests")
    ap.add_argument("--no-build", action="store_true")
    args = ap.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    wanted = [s.strip() for s in args.intents.split(",") if s.strip()]

    trace = load_jsonl(Path(args.trace))
    by_intent: dict[str, list[dict]] = defaultdict(list)
    for row in trace:
        by_intent[row["intent_id"]].append(row)
    rows: list[dict] = []
    for intent in wanted:
        rows.extend(by_intent[intent][: args.per_intent])
    rows.sort(key=lambda r: int(r["i"]))

    env = dict(os.environ)
    env["GOMAXPROCS"] = "1"
    env["MAAS_GATEWAY_PROJECT_ROOT"] = str(ROOT)
    env["MAAS_GATEWAY_ENABLE_L3_DIAGNOSTICS"] = "1"
    owned: list[subprocess.Popen] = []

    def own(cmd, log):
        handle = (out / log).open("w", encoding="utf-8")
        merged = dict(env)
        proc = subprocess.Popen(cmd, cwd=ROOT, env=merged, stdout=handle,
                                stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
        owned.append(proc)
        return proc

    try:
        binaries = out / "bin"
        binaries.mkdir(exist_ok=True)
        if not args.no_build:
            for name, target in [("gateway", "./cmd/gateway"), ("mock", "./services/mock-backend")]:
                base.run(["go", "build", "-o", str(binaries / (name + ".exe")), target], ROOT, env,
                         out / (name + "-build.log"))

        ports = vf.native(out, own)
        q, e, r = ports
        collection = "diag_" + str(int(time.time()))
        l3 = vf.l3_options(ports, collection)

        mock_port = base.free_port()
        mock = own([str(binaries / "mock.exe"), "-addr", f"127.0.0.1:{mock_port}", "-node-id", "node-1",
                    "-model-name", "mock", "-base-latency-ms", "10", "-tpot-duration", "1000000ns",
                    "-tokens-min", "512", "-tokens-max", "512", "-max-inflight", "64",
                    "-queue-threshold", "16", "-queue-slope-ms", "4", "-max-queue-delay-ms", "400",
                    "-tpot-batch-profile", "weak", "-prefix-cache-capacity", "0"], "mock.log")
        base.wait_http(f"http://127.0.0.1:{mock_port}/health", mock, 30)

        gp = base.free_port()
        url = f"http://127.0.0.1:{gp}"
        l3["query_budget_ms"] = 5000  # isolate the matching rule from the 45ms budget
        cfg = {
            "server": {"listen": f"127.0.0.1:{gp}"},
            "auth": {"api_keys": [KEY], "key_tenants": {KEY: TENANT}},
            "upstream": {"max_idle_conns": 2048, "max_idle_conns_per_host": 512,
                         "max_conns_per_host": 512, "max_concurrent_dials": 16},
            "metrics": {"enabled": True},
            "routing": {"strategy": "first_token", "max_concurrency_per_instance": 512,
                        "ttft_normalize_ms": 3000, "tie_epsilon": 0.002},
            "models": [{"name": MODEL, "backend_model": "mock",
                        "endpoints": [{"id": "node-1", "url": f"http://127.0.0.1:{mock_port}", "weight": 1}]}],
            "cache": {"enabled": True,
                      "l1": {"max_entries": 10000, "ttl_seconds": 600},
                      "l2": {"driver": "memory", "ttl_seconds": 600},
                      "l3": l3},
        }
        (out / "gateway.json").write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
        gateway = own([str(binaries / "gateway.exe"), "-config", str(out / "gateway.json")], "gateway.log")
        base.wait_http(url + "/readyz", gateway, 60)

        results = []
        for row in rows:
            body = {"model": MODEL, "temperature": 0, "max_tokens": 512, "stream": True,
                    "stream_options": {"include_usage": True},
                    "messages": [{"role": "system", "content": row["system"]},
                                 {"role": "user", "content": row["prompt"]}]}
            started = time.time()
            resp = post(url + "/v1/chat/completions", body)
            elapsed = time.time() - started
            results.append({"i": row["i"], "intent_id": row["intent_id"], "rewrite_kind": row["rewrite_kind"],
                            "kind": row["kind"], "status": resp.get("status"),
                            "request_id": resp.get("_request_id", ""),
                            "prompt": row["prompt"], "elapsed_s": elapsed})
            time.sleep(args.gap)

        time.sleep(1.0)
        # Pull the diagnostics out of the access log, preserving request order.
        ordered = []
        with (out / "gateway.log").open(encoding="utf-8", errors="replace") as handle:
            for line in handle:
                line = line.strip()
                if not line.startswith("{"):
                    continue
                try:
                    d = json.loads(line)
                except Exception:
                    continue
                d3 = d.get("l3_diagnostic")
                if not d3:
                    continue
                rid = d3.get("request_id")
                stages = {s["stage"]: s for s in d3.get("stages", [])}
                scoring = stages.get("scoring", {})
                candval = stages.get("candidate_validation", {})
                qd = stages.get("qdrant", {})
                ordered.append({
                    "request_id": rid,
                    "semantic_reason": d.get("semantic_reason"),
                    "cache_status": d.get("cache_status"),
                    "stage1_verdict": (stages.get("stage1") or {}).get("verdict"),
                    "stage1_reason": (stages.get("stage1") or {}).get("reason"),
                    "stage1_candidates": (stages.get("stage1") or {}).get("candidate_count"),
                    "qdrant_returned": qd.get("returned_count"),
                    "candval_status": candval.get("status"),
                    "candval_reason": candval.get("reason"),
                    "top1_id": scoring.get("top1_id"),
                    "top2_id": scoring.get("top2_id"),
                    "top1_semantic": scoring.get("top1_semantic"),
                    "top1_rerank": scoring.get("top1_rerank"),
                    "top1_fused": scoring.get("top1_fused"),
                    "margin": scoring.get("margin"),
                    "target_mismatch": scoring.get("target_mismatch"),
                    "candidates": scoring.get("candidates"),
                    "stages": d3.get("stages"),
                })
        by_id = {v["request_id"]: v for v in ordered}
        joined = []
        for res in results:
            row = dict(res)
            row["diagnostic"] = by_id.get(res.get("request_id"))
            joined.append(row)
        (out / "l3-diagnostics.json").write_text(json.dumps(ordered, ensure_ascii=False, indent=2), encoding="utf-8")
        (out / "requests-with-diagnostics.json").write_text(json.dumps(joined, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"diagnostics captured for {len(ordered)} requests -> {out / 'l3-diagnostics.json'}")
        print("semantic_reason counts:", dict(Counter(v["semantic_reason"] for v in ordered)))
    finally:
        for proc in reversed(owned):
            base.stop(proc)
    print("done")


if __name__ == "__main__":
    main()
