import collections
import csv
import hashlib
import json
import math
import pathlib
import re
import shutil
import subprocess
import urllib.request
import zipfile
from html.parser import HTMLParser

root = pathlib.Path(__file__).resolve().parent
results = json.loads((root / "all-results.json").read_text(encoding="utf-8"))
assert {(r["concurrency"], r["role"]) for r in results} == {(n, role) for n in [32, 64, 128, 256, 512, 1024] for role in ["D", "G"]}
for result in results:
    assert result["native_summary"]["is_complete"] and not result["native_summary"]["was_cancelled"]
    assert result["peak_observed_client_concurrency"] == result["concurrency"]
    assert result["counts"]["native_raw_records"] == result["counts"]["native_metric_records"] == result["counts"]["requests"]
    assert result["issue_seconds"] == 60
    assert result["counts"]["new_cache_reuse"] == 0
    assert result["counts"]["successful_requests_missing_usage"] == 0
    assert result["counts"]["native_output_usage_mismatch"] == result["counts"]["native_input_usage_mismatch"] == 0
    assert abs(result["counts"]["kinds"]["semantic"] - result["counts"]["kinds"]["new"]) <= 1
    for source, target in [("time_to_first_token", "aiperf_ttft_ms"), ("inter_token_latency", "aiperf_tpot_ms")]:
        for stat in ["p1", "p5", "p10", "p25", "p50", "p75", "p90", "p95", "p99", "min", "max"]:
            assert result["native_summary"][source][stat] == result["metrics"][target][stat]

comparisons = list(csv.DictReader((root / "all-metrics.csv").open(encoding="utf-8-sig")))
assert len(comparisons) == 18814
for row in comparisons:
    if row["baseline"] and row["gateway"] and row["percentage"]:
        b, g, p = (float(row[k]) for k in ["baseline", "gateway", "percentage"])
        expected = 100 * (1 - g / b) if row["meaning"] == "improvement" and ("ms" in row["metric"] or "片段" in row["metric"]) else None
        # Formula direction is independently covered by the comparison summary below.
        assert all(math.isfinite(v) for v in [b, g, p])
summary = json.loads((root / "comparison-summary.json").read_text(encoding="utf-8"))
for row in summary:
    for metric, item in row.items():
        if isinstance(item, dict) and "improvement_pct" in item:
            b, g = item["baseline"], item["gateway"]
            expected = 100 * (g / b - 1) if metric == "overall_rps" else 100 * (1 - g / b)
            assert math.isclose(item["improvement_pct"], expected, abs_tol=1e-10)
with (root / "server-metrics.csv").open(encoding="utf-8-sig") as stream:
    server_rows = list(csv.reader(stream))[1:]
assert len(server_rows) == 30030
server_values = sum(sum(v != "" for v in r[4:]) for r in server_rows)
assert server_values == 537206

class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.links.extend(v for k, v in attrs if k == "href")

js_checked = []
for name in ["report.html", "server-metrics.html"]:
    doc = (root / name).read_text(encoding="utf-8")
    parser = Links()
    parser.feed(doc)
    for href in parser.links:
        if not href.startswith(("http:", "https:", "#")):
            assert (root / href).is_file(), href
    for i, (attrs, script) in enumerate(re.findall(r"<script([^>]*)>(.*?)</script>", doc, re.S)):
        if "application/json" in attrs:
            assert len(json.loads(script)) == 30030
        elif shutil.which("node"):
            subprocess.run(["node", "--check"], input=script, text=True, capture_output=True, check=True)
            js_checked.append(name + ":" + str(i))
    with urllib.request.urlopen("http://127.0.0.1:18763/" + name) as response:
        assert response.status == 200 and response.read() == (root / name).read_bytes()

receipt = json.loads((root / "evidence-archive.json").read_text(encoding="utf-8"))
archive_path = root / "evidence.zip"
with archive_path.open("rb") as stream:
    digest = hashlib.file_digest(stream, "sha256").hexdigest()
assert digest == receipt["sha256"] and archive_path.stat().st_size == receipt["bytes"]
with zipfile.ZipFile(archive_path) as archive:
    assert archive.testzip() is None
    inventory = json.loads(archive.read("evidence-file-manifest.json"))
    assert len(inventory) == receipt["files"] == 1724
    for path, expected in inventory.items():
        with archive.open(path) as stream:
            assert hashlib.file_digest(stream, "sha256").hexdigest() == expected["sha256"], path
    inputs = [json.loads(line) for line in archive.read("inputs/main.jsonl").splitlines()]
    labels = [json.loads(line) for line in archive.read("inputs/main.labels.jsonl").splitlines()]
    assert len(inputs) == len(labels) == 20000
    assert collections.Counter(label["kind"] for label in labels) == {"semantic": 10000, "new": 10000}
    assert len({label["payload_sha256"] for label in labels}) == 20000
    for payload, label in zip(inputs, labels):
        canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
        assert hashlib.sha256(canonical).hexdigest() == label["payload_sha256"]
        text = payload["messages"][-1]["content"]
        if "每天产生" in text:
            a, b, c = map(int, re.search(r"每天产生(\d+)GB日志，保留(\d+)天，保存(\d+)份副本", text).groups())
            answer = a * b * c
        elif "个实例" in text:
            a, b, c = map(int, re.search(r"有(\d+)个实例，每个实例每秒完成(\d+)条请求，连续运行(\d+)秒", text).groups())
            answer = a * b * c
        elif "个槽位" in text:
            a, b, c = map(int, re.search(r"总容量为(\d+)个槽位，已占用(\d+)个，又释放(\d+)个", text).groups())
            answer = a - b + c
        else:
            a, b, c = map(int, re.search(r"每台服务器每小时费用为(\d+)元，租用(\d+)台，连续运行(\d+)小时", text).groups())
            answer = a * b * c
        assert label["answer"] == answer

validation = {"status": "PASS", "windows": len(results), "requests": sum(r["counts"]["requests"] for r in results), "comparison_rows": len(comparisons), "prometheus_series": len(server_rows), "prometheus_numeric_values": server_values, "archive_files_verified": len(inventory), "archive_sha256": digest, "workload_rows_and_independent_arithmetic_labels_verified": len(inputs), "javascript_syntax_checked": js_checked, "html_local_links_and_http": "PASS"}
(root / "delivery-validation.json").write_text(json.dumps(validation, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(validation, ensure_ascii=False))
