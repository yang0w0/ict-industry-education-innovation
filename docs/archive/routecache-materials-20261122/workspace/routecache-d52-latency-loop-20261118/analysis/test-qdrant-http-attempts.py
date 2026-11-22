import hashlib
import json
import shutil
import subprocess
import sys
import unittest
from uuid import uuid4

from analysis import qdrant_http_attempts as reducer


class QdrantHTTPAttemptsTest(unittest.TestCase):
    def test_local_reducer_and_collect_payload(self):
        workspace = reducer.HERE.parent.resolve()
        temp = workspace / (".test-qdrant-http-" + uuid4().hex)
        temp.mkdir()
        try:
            folder = temp / reducer.WINDOW
            (folder / "prometheus").mkdir(parents=True)

            def write(name, data):
                (folder / name).write_text(json.dumps(data), encoding="utf-8")

            manifest = {"role": "G", "concurrency": 32, "gateway_sha256": reducer.observer_sha()}
            write("manifest.json", manifest)
            ms = 1_000_000
            http = {reducer.WALL: 30 * ms, reducer.ACQUIRE: ms, reducer.WRITE: 2 * ms,
                    reducer.FIRST: 10 * ms, reducer.TO_WRITE: 5 * ms, reducer.TO_FIRST: 15 * ms,
                    reducer.HEADERS: 20 * ms, reducer.DECODE: 4 * ms, "get_conn_calls": 1,
                    "wrote_request_calls": 1, "write_ok": True, "reused": True, "was_idle": True,
                    "http_status": 200, "outcome": "completed", "url": "private-value"}
            cases = [
                ("new", 0, http, 40, "HIT", 100),
                ("new", 0, {**http, "reused": False, "was_idle": False, reducer.DECODE: None}, 39, "MISS", 10),
                ("join", 0, http, 40, "HIT", 30),  # Same worker snapshot as the creator.
                ("new", 0, {**http, "wrote_request_calls": 2}, 40, "MISS", 20),
                ("new", 5, http, 60, "MISS", 20),
                ("new", 0, None, 40, "MISS", 20),
                ("direct", 0, {**http, "reused": False, "was_idle": False}, 40, "MISS", 20),
            ]
            rows, events = [], []
            for i, (mode, retry, snapshot, caller, cache, ttft) in enumerate(cases, 1):
                rid = f"sensitive-request-{i}"
                rows.append({"request_id": hashlib.sha256(rid.encode()).hexdigest(), "ok": True,
                             "start_ns": i, "end_ns": 200 * ms, "cache_status": cache, "ttft_ms": ttft})
                lookup = {"refresh_retries": retry, "prior_omitted": 2 if retry else 0,
                          "final": {"mode": mode, "http": snapshot}}
                if retry:
                    lookup["prior"] = [{"mode": "join", "http": http}, {"mode": "new", "http": None},
                                       {"mode": "new", "http": {**http, "outcome": "canceled"}}]
                events.append({"msg": "request", "request_id": rid, "semantic_observation": {"qdrant_http": lookup,
                               "vector": {"mode": mode, "caller_ns": caller * ms, "rpc_started": True,
                                          "rpc_done": True, "status": "completed"}}})
            native = "".join(json.dumps(row) + "\n" for row in rows).encode()
            name = "requests-audited.safe.jsonl"
            (folder / name).write_bytes(native)
            write("safe-export.json", {"schema": "routecache.d52.safe-evidence.v1", "arm": folder.name,
                  "files": {name: {"source": "requests-audited.jsonl", "rows": len(rows),
                                   "output_sha256": hashlib.sha256(native).hexdigest()}}})
            (folder / "gateway.log").write_bytes(b"\n".join(json.dumps(event).encode() for event in events))

            def cache(epoch, rpc):
                return {"semantic_l3": {"qdrant_http": epoch, "rpc": {"lookup": {"vector_search": rpc}}}}

            stats = {"epoch": 1, "phase_limits_ns": reducer.LIMITS, "started": 7, "finished": 7,
                     "completed": 5, "failed": 1, "canceled": 1, "deadline": 0,
                     "get_conn_calls": 7, "wrote_request_calls": 8}
            for phase in reducer.PHASES:
                stats[phase] = {"bins": [0, 0, 4, 0, 0, 1, 0, 0, 0], "missing": 2}
            stats[reducer.WRITE] = {"bins": [0] * 9, "missing": 6}  # Inconsistent with finished.
            prime = cache(None, 4)
            del prime["semantic_l3"]["qdrant_http"]
            write("cache-after-prime.json", prime)
            write("cache-after-drain.json", cache(stats, 13))
            self.assertIsNone(reducer.store_summary(folder)["finished"])

            labels = 'endpoint="/collections/{name}/points/query",method="POST",status="200"'
            for cut, total in (("after-prime", 20), ("after", 26)):
                (folder / "prometheus" / f"{cut}-gateway.prom").write_text("process_start_time_seconds 1\n")
                (folder / "prometheus" / f"{cut}-qdrant.prom").write_text("\n".join(
                    f"rest_responses_duration_seconds_{kind}{{{labels}{extra}}} {value}"
                    for kind, extra, value in (("bucket", ',le="0.005"', total), ("bucket", ',le="+Inf"', total),
                                               ("count", "", total), ("sum", "", total / 1000))))

            local = subprocess.check_output([sys.executable, "-B", reducer.__file__, str(folder)])
            staged = subprocess.check_output([sys.executable, "-B", "-", str(folder)], input=reducer.collector_source())
            self.assertNotIn(b"sensitive-request", local)
            self.assertNotIn(b"private-value", local)
            result = json.loads(local)
            self.assertEqual(result, json.loads(staged))
            requests = result["requests"]
            self.assertEqual(requests["request_disposition"], {"included_new": 2, "joined_worker": 1,
                             "multiple_transport_hooks": 1, "recognized_retry": 1, "final_http_missing": 1,
                             "included_direct": 1})
            self.assertEqual(requests["snapshot_accounting"]["known_prior_omitted"], 2)
            self.assertEqual(requests["snapshots"]["prior"]["http_snapshot_missing"], 1)
            self.assertEqual(requests["snapshots"]["final"]["outcomes"]["completed"], 6)
            groups = requests["zero_retry_successful_worker_creators"]
            self.assertEqual(groups["new"]["ge40ms"]["reused_idle"]["do_headers_unattributed_ms"]["p50"], 7)
            self.assertEqual(groups["slow_hit_new"]["ge40ms"]["all"]["n"], 1)
            self.assertIsNone(groups["new"]["lt40ms"]["fresh"]["headers_to_full_decode_ms"]["p99"])
            self.assertEqual(groups["new"]["lt40ms"]["fresh"]["complete_phase_pairs"]["n"], 0)
            store = result["store_http_do"]
            self.assertEqual((store["finished"], store["canceled"], store["lookup_vector_search_minus_observed_started"]),
                             (7, 1, 2))
            self.assertEqual(store["histograms"][reducer.WALL]["missing"], 2)
            self.assertIsNone(store["histograms"][reducer.WRITE])
            self.assertEqual(result["qdrant_server"]["at_most_5ms"], 6)
            self.assertEqual(result["qdrant_server"]["server_200_minus_store_completed_at_prime_cut"], 1)

            (folder / "diagnostics").mkdir(exist_ok=True)
            write("diagnostics/before-cache.json", cache(None, 5))
            prom = folder / "prometheus"
            (prom / "after-prime-gateway.prom").rename(prom / "before-gateway.prom")
            (prom / "after-prime-qdrant.prom").rename(prom / "before-qdrant.prom")
            (prom / "before-qdrant.prom").write_text("# No query series yet\n")
            before_native = reducer.store_summary(folder)
            self.assertEqual((before_native["scope"], before_native["lookup_vector_search_delta"]),
                             ("pre_native_to_after_drain", 8))
            cumulative = reducer.server_summary(folder, before_native)
            self.assertEqual((cumulative["scope"], cumulative["successful_http_200"]),
                             ("closing_cumulative_query_series_absent_at_opening", 26))
            self.assertIsNone(cumulative["server_200_minus_store_completed_at_prime_cut"])
            (prom / "before-gateway.prom").write_text("process_start_time_seconds 2\n")
            self.assertEqual(reducer.store_summary(folder)["status"], "gateway_process_changed")

            write("manifest.json", {**manifest, "gateway_sha256": "0" * 64})
            invalid = subprocess.run([sys.executable, "-B", reducer.__file__, str(folder)], capture_output=True)
            self.assertEqual(invalid.returncode, 2)
            self.assertIn(b"Observer gateway SHA mismatch", invalid.stderr)
        finally:
            if temp.resolve() == temp and temp.parent == workspace:
                shutil.rmtree(temp)


if __name__ == "__main__":
    unittest.main()
