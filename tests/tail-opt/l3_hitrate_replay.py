#!/usr/bin/env python3
"""Replay a slice of the real trace against a gateway build and report hits.

This is the fast feedback loop for the L3 hit-rate work: it uses the same
prompts, the same gateway options and the same native dependencies as the
one-minute ablation, but replays a bounded slice of the trace so a change can
be judged in minutes instead of an hour.

It can point at any gateway binary, so the pre-fix and post-fix builds are
compared with exactly the same input.

  python tests/tail-opt/l3_hitrate_replay.py --trace <measured.jsonl> \\
      --gateway <path-to-gateway.exe> --out <dir> --intents 40
"""
from __future__ import annotations

import argparse
import json
import os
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

KEY = "sk-replay-local"
TENANT = "test-replay"
MODEL = "test-mock"


def post(url: str, payload: dict, timeout: float = 120) -> dict:
    data = json.dumps(payload, ensure_ascii=False).encode()
    req = urllib.request.Request(url, data=data, headers={
        "Authorization": "Bearer " + KEY, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        raw = response.read().decode("utf-8", "replace")
        return {"status": response.status, "request_id": response.headers.get("X-Request-Id", ""),
                "cache_status": response.headers.get("X-Cache-Status", ""), "bytes": len(raw)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--trace", required=True)
    ap.add_argument("--gateway", required=True, help="gateway.exe to test")
    ap.add_argument("--out", required=True)
    ap.add_argument("--intents", type=int, default=40)
    ap.add_argument("--rows-per-intent", type=int, default=24)
    ap.add_argument("--range-start", type=int, default=0)
    ap.add_argument("--range-end", type=int, default=0)
    ap.add_argument("--concurrency", type=int, default=1)
    ap.add_argument("--gap", type=float, default=0.12)
    ap.add_argument("--query-budget-ms", type=int, default=45)
    ap.add_argument("--sync-budget-ms", type=int, default=0)
    args = ap.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    trace = [json.loads(l) for l in Path(args.trace).read_text(encoding="utf-8").splitlines() if l.strip()]

    by_intent: dict[str, list[dict]] = defaultdict(list)
    for row in trace:
        by_intent[row["intent_id"]].append(row)
    if args.range_end > args.range_start:
        # Contiguous window of the interleaved trace: keeps the repeat/new mix
        # and the request order exactly as the one-minute ablation sees them.
        rows = [r for r in trace if args.range_start <= int(r["i"]) <= args.range_end]
    else:
        # Keep intents that carry several rewrites of the same topic.
        chosen = [i for i, rs in by_intent.items() if len(rs) >= args.rows_per_intent][: args.intents]
        rows = []
        for intent in chosen:
            rows.extend(by_intent[intent][: args.rows_per_intent])
        rows.sort(key=lambda r: int(r["i"]))
    print(f"replaying {len(rows)} rows, concurrency={args.concurrency}")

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
        base.run(["go", "build", "-o", str(binaries / "mock.exe"), "./services/mock-backend"], ROOT, env,
                 out / "mock-build.log")
        ports = vf.native(out, own)
        collection = "replay_" + str(int(time.time()))
        l3 = vf.l3_options(ports, collection)
        l3["query_budget_ms"] = args.query_budget_ms
        if args.sync_budget_ms:
            l3["sync_budget_ms"] = args.sync_budget_ms

        mock_port = base.free_port()
        mock = own([str(binaries / "mock.exe"), "-addr", f"127.0.0.1:{mock_port}", "-node-id", "node-1",
                    "-model-name", "mock", "-base-latency-ms", "10", "-tpot-duration", "1000000ns",
                    "-tokens-min", "512", "-tokens-max", "512", "-max-inflight", "256",
                    "-queue-threshold", "16", "-queue-slope-ms", "4", "-max-queue-delay-ms", "400",
                    "-tpot-batch-profile", "weak", "-prefix-cache-capacity", "0"], "mock.log")
        base.wait_http(f"http://127.0.0.1:{mock_port}/health", mock, 30)

        gp = base.free_port()
        url = f"http://127.0.0.1:{gp}"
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
        gateway = own([args.gateway, "-config", str(out / "gateway.json")], "gateway.log")
        base.wait_http(url + "/readyz", gateway, 60)

        results = []
        url_target = url + "/v1/chat/completions"

        def send(row: dict) -> dict:
            body = {"model": MODEL, "temperature": 0, "max_tokens": 512, "stream": True,
                    "stream_options": {"include_usage": True},
                    "messages": [{"role": "system", "content": row["system"]},
                                 {"role": "user", "content": row["prompt"]}]}
            resp = post(url_target, body)
            return {"i": row["i"], "intent_id": row["intent_id"], "kind": row["kind"],
                    "rewrite_kind": row["rewrite_kind"], "cache_status": resp["cache_status"],
                    "request_id": resp["request_id"]}

        if args.concurrency <= 1:
            for row in rows:
                results.append(send(row))
                time.sleep(args.gap)
        else:
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(max_workers=args.concurrency) as pool:
                results = list(pool.map(send, rows))
        time.sleep(1.5)

        reasons: dict[str, str] = {}
        with (out / "gateway.log").open(encoding="utf-8", errors="replace") as handle:
            for line in handle:
                line = line.strip()
                if not line.startswith("{"):
                    continue
                try:
                    d = json.loads(line)
                except Exception:
                    continue
                rid = d.get("request_id")
                if rid and "semantic_reason" in d:
                    reasons[rid] = d.get("semantic_reason") or ""

        agg = defaultdict(Counter)
        for r in results:
            reason = reasons.get(r["request_id"], "")
            bucket = f"{r['kind']}/{r['rewrite_kind']}"
            agg[bucket]["n"] += 1
            agg[bucket][reason] += 1
            if r["cache_status"] in {"HIT", "MERGED"}:
                agg[bucket]["HIT"] += 1

        print(f"\n{'bucket':26} {'n':>5} {'HIT':>5} {'rate%':>8}   reasons")
        total_n = total_h = 0
        for bucket in sorted(agg):
            c = agg[bucket]
            rate = 100.0 * c["HIT"] / c["n"] if c["n"] else 0
            print(f"{bucket:26} {c['n']:5} {c['HIT']:5} {rate:7.2f}%   {dict((k, v) for k, v in c.most_common() if k not in ('n', 'HIT'))}")
            total_n += c["n"]
            total_h += c["HIT"]
        print(f"\nOVERALL n={total_n} hits={total_h} rate={100.0*total_h/total_n if total_n else 0:.2f}%")

        stats = None
        try:
            req = urllib.request.Request(url + "/debug/cache", headers={"Authorization": "Bearer " + KEY})
            with urllib.request.urlopen(req, timeout=30) as response:
                stats = json.load(response)
            (out / "cache-after.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
            l3stats = stats.get("semantic_l3", {})
            print("\nL3 rejections:", json.dumps(l3stats.get("rejections", {}), ensure_ascii=False))
            print("L3 stage:", json.dumps(l3stats.get("stage", {}), ensure_ascii=False))
            print("L3 stores:", l3stats.get("stores"), " hits:", l3stats.get("hits"), " lookups:", l3stats.get("lookups"))
        except Exception as exc:  # pragma: no cover - diagnostics only
            print("cache stats unavailable:", exc)

        (out / "replay-results.json").write_text(json.dumps(
            {"results": results, "reasons": reasons,
             "overall": {"n": total_n, "hits": total_h}},
            ensure_ascii=False, indent=2), encoding="utf-8")
    finally:
        for proc in reversed(owned):
            base.stop(proc)


if __name__ == "__main__":
    main()
