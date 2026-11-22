"""Plan/read-only Qdrant search microbench. Default is offline plan; --run is required for HTTP.

Queries: JSONL {query_id, vector:[512 floats], filter:{must:[all 8 exact scope filters]},
                 expected_ids:[optional semantic gold IDs]}.
Collections and real vectors must already exist. This helper never ingests, indexes, or starts services.
"""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import csv
import hashlib
import http.client
import json
import math
from pathlib import Path
import statistics
import threading
import time
from urllib.parse import quote, urlsplit

FIELDS = ("entry_kind", "tenant_scope", "model_scope", "revision_scope", "knowledge_scope", "constraint_scope", "extra_scope", "prompt_scope")


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(value):
    return hashlib.sha256(encode(value)).hexdigest()


def stats(values):
    values = sorted(v for v in values if isinstance(v, (int, float)) and math.isfinite(v))
    return {"count": len(values), "avg": statistics.mean(values) if values else None,
            "min": values[0] if values else None, "max": values[-1] if values else None,
            **{f"p{p}": values[math.ceil(len(values)*p/100)-1] if values else None for p in (50, 95, 99)}}


def load_queries(path, limit):
    data = []
    with path.open(encoding="utf-8-sig") as stream:
        for number, line in enumerate(stream):
            if not line.strip():
                continue
            row = json.loads(line)
            vector = row.get("vector", row.get("embedding", row.get("query_vector")))
            if not isinstance(vector, list) or len(vector) != 512 or not all(isinstance(v, (int, float)) and math.isfinite(v) for v in vector) or not any(vector):
                raise ValueError(f"line {number+1}: expected a nonzero, finite 512d real vector")
            filters = row.get("filter") or {}
            scopes = {condition["key"]: condition["match"]["value"] for condition in filters.get("must", [])
                      if isinstance(condition, dict) and "key" in condition and isinstance(condition.get("match"), dict) and "value" in condition["match"]}
            if not set(FIELDS) <= scopes.keys() or any(not isinstance(scopes[field], str) for field in FIELDS) or not scopes["entry_kind"]:
                raise ValueError(f"line {number+1}: all 8 exact keyword fences and a nonempty entry_kind are required")
            body = {"vector": vector, "filter": filters, "limit": limit,
                    "with_payload": {"include": list(FIELDS)}, "with_vector": False}
            data.append({"id": str(row.get("query_id", row.get("id", number))), "body": body,
                         "hash": digest(body), "scopes": scopes, "gold": set(map(str, row.get("expected_ids") or []))})
    if not data or len({q["id"] for q in data}) != len(data):
        raise ValueError("queries must be nonempty with unique IDs")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--queries", type=Path, required=True)
    parser.add_argument("--collection", required=True)
    parser.add_argument("--base-url", default="http://127.0.0.1:6333")
    parser.add_argument("--params", default="{}", help="version-pinned SearchParams JSON")
    parser.add_argument("--top-k", type=int, default=20)
    parser.add_argument("--concurrency", type=int, default=64)
    parser.add_argument("--requests", type=int, default=4096)
    parser.add_argument("--timeout", type=float, default=10)
    parser.add_argument("--oracle", type=Path)
    parser.add_argument("--oracle-out", type=Path, help="produce exact original-vector reference, one search per query at C1")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--api-key-env", default="QDRANT_API_KEY")
    parser.add_argument("--run", action="store_true", help="explicitly authorize read-only requests to the supplied Qdrant")
    args = parser.parse_args()
    if min(args.top_k, args.concurrency, args.requests, args.timeout) <= 0:
        parser.error("positive top-k/concurrency/requests/timeout required")
    params = json.loads(args.params)
    if not isinstance(params, dict) or set(params) - {"hnsw_ef", "exact", "quantization", "indexed_only"}:
        parser.error("params must use the pinned Qdrant 1.15.1 SearchParams fields")
    if params.get("indexed_only"):
        parser.error("indexed_only=true can exclude data and is not permitted for this quality comparison")
    if args.oracle_out:
        params = {"exact": True, "quantization": {"ignore": True}}
    queries = load_queries(args.queries, args.top_k)
    plan = {"mode": "read_only_exact_oracle" if args.oracle_out else "read_only_benchmark", "will_send_http": args.run,
            "base_url": args.base_url, "collection": args.collection, "queries": len(queries),
            "query_file_sha256": hashlib.sha256(args.queries.read_bytes()).hexdigest(),
            "top_k": args.top_k, "params": params, "concurrency": 1 if args.oracle_out else args.concurrency,
            "requests": len(queries) if args.oracle_out else args.requests,
            "payload_projection": list(FIELDS), "generation_or_semantic_replay_accuracy": "NOT_MEASURED_BY_NATIVE_VECTOR_BENCH"}
    if not args.run:
        print(json.dumps(plan, ensure_ascii=True, indent=2))
        return
    if not args.output or (not args.oracle_out and not args.oracle):
        parser.error("--run needs --output and either --oracle or --oracle-out")
    base = urlsplit(args.base_url)
    if base.scheme not in ("http", "https") or base.username or base.password or base.query or base.fragment:
        parser.error("base-url must be HTTP(S), with no embedded credentials/query/fragment")
    import os
    key = os.environ.get(args.api_key_env)
    headers = {"Content-Type": "application/json"}
    if key:
        headers["api-key"] = key
    prefix = base.path or ""
    prefix = prefix.rstrip("/") + "/collections/" + quote(args.collection, safe="")

    def connection():
        cls = http.client.HTTPSConnection if base.scheme == "https" else http.client.HTTPConnection
        return cls(base.hostname, base.port, timeout=args.timeout)

    def call(conn, method, path, body=None):
        conn.request(method, path, body=body, headers=headers)
        response = conn.getresponse()
        content = response.read(32 * 1024 * 1024 + 1)
        if len(content) > 32 * 1024 * 1024:
            raise ValueError("response exceeds 32MiB")
        value = json.loads(content)
        if response.status != 200 or value.get("status") != "ok":
            raise ValueError(f"Qdrant HTTP/status failure: {response.status}")
        return value

    conn = connection()
    initial = call(conn, "GET", prefix)["result"]
    if initial.get("status") != "green" or initial.get("optimizer_status") != "ok":
        raise RuntimeError("collection/index optimization not settled; time build/wait separately")
    missing_indexes = [field for field in FIELDS if initial.get("payload_schema", {}).get(field, {}).get("data_type") != "keyword"]
    if missing_indexes:
        raise RuntimeError("required keyword indexes missing: " + ",".join(missing_indexes))
    conn.close()
    oracle = {}
    if args.oracle:
        with args.oracle.open(encoding="utf-8-sig") as stream:
            oracle = {row["query_id"]: row for row in map(json.loads, stream) if row}
        for query in queries:
            if query["id"] not in oracle or oracle[query["id"]].get("query_sha256") != query["hash"]:
                raise ValueError("exact oracle does not match query/filter/top-k: " + query["id"])
    prepared = [encode({**query["body"], "params": params}) for query in queries]
    count, workers = plan["requests"], min(plan["concurrency"], plan["requests"])
    barrier = threading.Barrier(workers + 1)

    def worker(worker_id):
        conn = connection()
        result = []
        barrier.wait()
        for index in range(worker_id, count, workers):
            query_index = index % len(queries)
            query = queries[query_index]
            start = time.perf_counter_ns()
            payload = error = None
            try:
                payload = call(conn, "POST", prefix + "/points/search", prepared[query_index])
                if not isinstance(payload.get("result"), list):
                    raise ValueError("result must be a list")
            except Exception as problem:
                error = type(problem).__name__
                conn.close()
                conn = connection()
            end = time.perf_counter_ns()
            hits = payload.get("result", []) if payload and not error else []
            ids = [str(point["id"]) for point in hits]
            violations = sum(any(point.get("payload", {}).get(field) != query["scopes"][field] for field in FIELDS) for point in hits)
            expected = set(map(str, oracle.get(query["id"], {}).get("ids", [])))
            recall = len(set(ids) & expected) / len(expected) if expected and not error else None
            row = {"request_index": index, "query_id": query["id"], "query_sha256": query["hash"],
                   "success": error is None, "error_type": error, "start_perf_ns": start, "end_perf_ns": end,
                   "client_rpc_ms": (end-start)/1e6, "server_reported_ms": payload.get("time", 0)*1000 if payload and not error else None,
                   "recall_at_k": recall, "empty_oracle_query": bool(oracle) and not expected,
                   "unexpected_hits_on_empty_oracle": query["id"] in oracle and not expected and bool(ids),
                   "fence_violations": violations, "gold_hit_at_k": bool(set(ids) & query["gold"]) if query["gold"] else None,
                   "ids": ids, "scores": [point.get("score") for point in hits]}
            result.append(row)
        conn.close()
        return result

    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = [executor.submit(worker, index) for index in range(workers)]
        start = time.perf_counter_ns()
        barrier.wait()
        records = [row for future in futures for row in future.result()]
        elapsed = (time.perf_counter_ns()-start)/1e9
    conn = connection()
    final = call(conn, "GET", prefix)["result"]
    conn.close()
    changes = Counter()
    for row in records:
        changes[row["start_perf_ns"]] += 1
        changes[row["end_perf_ns"]] -= 1
    active = peak = 0
    for _, change in sorted(changes.items()):
        active += change
        peak = max(peak, active)
    good = [row for row in records if row["success"]]
    summary = {"plan": plan, "elapsed_s": elapsed, "requests": len(records), "success": len(good),
               "errors": len(records)-len(good), "success_rps": len(good)/elapsed,
               "client_rpc_ms": stats(row["client_rpc_ms"] for row in good),
               "server_reported_ms": stats(row["server_reported_ms"] for row in good),
               "recall_at_k": stats(row["recall_at_k"] for row in good),
               "fence_violations": sum(row["fence_violations"] for row in records),
               "unexpected_hits_on_empty_oracle": sum(row["unexpected_hits_on_empty_oracle"] for row in records),
               "observed_peak_client_rpc_concurrency": peak,
               "collection_points_initial_final": [initial.get("points_count"), final.get("points_count")],
               "collection_config_unchanged": initial.get("config") == final.get("config"),
               "collection_info_initial": initial, "collection_info_final": final,
               "cold_warm_policy": "no hidden warmup; connection-start cost included; caller must prescribe identical external warmup",
               "notes": ["Only vector-search RPC timings; embedding, reranker, M8 admission/memo/has_id planning not measured.",
                         "Exact oracle IDs must come from the same frozen corpus; same point count does not prove equal vector content.",
                         "HNSW presence does not prove every filtered query traversed it; check Qdrant search telemetry/cardinality."]}
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    with (args.output / "requests.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)
    if args.oracle_out:
        args.oracle_out.parent.mkdir(parents=True, exist_ok=True)
        with args.oracle_out.open("w", encoding="utf-8") as stream:
            for row in sorted(records, key=lambda row: row["request_index"]):
                if not row["success"] or row["fence_violations"]:
                    raise RuntimeError("failed/fence-violating exact request cannot create oracle")
                stream.write(json.dumps({key: row[key] for key in ("query_id", "query_sha256", "ids", "scores")}, ensure_ascii=False)+"\n")
    print(json.dumps({key: summary[key] for key in ("requests", "success", "errors", "success_rps", "client_rpc_ms", "recall_at_k", "fence_violations", "observed_peak_client_rpc_concurrency")}, ensure_ascii=True))


if __name__ == "__main__":
    main()
