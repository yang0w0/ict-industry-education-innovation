"""Exercise the helper entirely in memory: fake HTTP connections, no services or network."""
from contextlib import redirect_stdout
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("microbench", ROOT / "microbench.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
calls = []
scopes = {key: "scope-value" for key in module.FIELDS}


class FakeConnection:
    def __init__(self, *args, **kwargs):
        pass

    def request(self, method, path, body=None, headers=None):
        calls.append((method, path))
        if method == "GET":
            result = {"status": "green", "optimizer_status": "ok", "points_count": 1, "indexed_vectors_count": 1,
                      "config": {"vectors": {"size": 512}},
                      "payload_schema": {key: {"data_type": "keyword"} for key in module.FIELDS}}
        else:
            request = json.loads(body)
            assert request["limit"] == 20 and len(request["vector"]) == 512
            result = [{"id": "point-1", "score": 1.0, "payload": scopes}]
        self.response = json.dumps({"status": "ok", "time": 0.001, "result": result}).encode()

    def getresponse(self):
        return self

    status = 200

    def read(self, limit):
        return self.response

    def close(self):
        pass


module.http.client.HTTPConnection = FakeConnection
module.http.client.HTTPSConnection = FakeConnection
with tempfile.TemporaryDirectory(prefix="offline-helper-", dir=ROOT) as temporary:
    folder = Path(temporary)
    assert folder.resolve().parent == ROOT.resolve()
    queries, oracle = folder / "queries.jsonl", folder / "oracle.jsonl"
    row = {"query_id": "q1", "vector": [1.0] + [0.0] * 511,
           "filter": {"must": [{"key": key, "match": {"value": value}} for key, value in scopes.items()]},
           "expected_ids": ["point-1"]}
    queries.write_text(json.dumps(row) + "\n", encoding="utf-8")
    common = ["microbench.py", "--queries", str(queries), "--collection", "offline-only", "--base-url", "http://invalid.example/prefix"]
    with redirect_stdout(io.StringIO()):
        sys.argv = common
        module.main()
        assert not calls, "default plan must perform zero HTTP calls"
        sys.argv = common + ["--run", "--oracle-out", str(oracle), "--output", str(folder / "oracle-output")]
        module.main()
        sys.argv = common + ["--run", "--oracle", str(oracle), "--output", str(folder / "bench-output"), "--concurrency", "2", "--requests", "4", "--params", '{"hnsw_ef":64}']
        module.main()
    summary = json.loads((folder / "bench-output/summary.json").read_text(encoding="utf-8"))
    assert summary["success"] == 4 and summary["errors"] == 0
    assert summary["fence_violations"] == 0 and summary["recall_at_k"]["avg"] == 1
    assert summary["observed_peak_client_rpc_concurrency"] <= 2
    assert all(path.startswith("/prefix/collections/offline-only") for _, path in calls)
print("offline self-test PASS: no network or services; default plan sends zero requests")
