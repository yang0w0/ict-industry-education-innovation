import collections
import datetime as dt
import hashlib
import json
from pathlib import Path
import tarfile

import yaml


HERE = Path(__file__).resolve().parent
WORK = HERE.parent
QWEN = WORK / "routecache-real4-closed-concurrency-20261122-180217" / "qwen" / "1B-C128-scout-gateway"
RECOVERY = WORK / "routecache-real4-c64-recovery-20261122-133927"


def as_time(row):
    return dt.datetime.fromisoformat(row["ts"])


def extract(label, folder, evidence_path):
    evidence = json.loads(evidence_path.read_text(encoding="utf-8-sig"))
    archive_path = folder / "raw-aiperf.tar.gz"
    with tarfile.open(archive_path, "r:gz") as archive:
        cfg = yaml.safe_load(archive.extractfile("gateway.yaml"))
        rows = []
        for line in archive.extractfile("gateway.log"):
            try:
                rows.append(json.loads(line))
            except ValueError:
                pass
    requests = [row for row in rows if row.get("msg") == "request" and "status" in row]
    window = cfg["breaker"]["outlier"]["window_seconds"]
    upstream_timeouts = [row for row in requests if row.get("upstream_failure_scope") == "upstream_prefill"]
    windows = []
    for open_event in rows:
        if open_event.get("reason") != "error_rate_outlier" or open_event.get("breaker") != "open":
            continue
        opened = as_time(open_event)
        instance = open_event["instance"]
        cutoff = int(opened.timestamp()) - window
        events = [row for row in requests if row.get("backend_id") == instance and
                  int(as_time(row).timestamp()) > cutoff and as_time(row) <= opened]
        non200 = collections.Counter((row["status"], row.get("terminal"), row.get("error"), row.get("cache_delivery_mode"))
                                     for row in events if row["status"] != 200)
        success = sum(row["status"] == 200 and row.get("backend_generation_complete", False) for row in events)
        mistaken = non200[(499, "client_canceled", "context canceled", "live_fanout")]
        windows.append({
            "event": open_event,
            "access_rows": len(events),
            "completed_origin": success,
            "misclassified_live_499": mistaken,
            "reconstructed_error_rate": mistaken / (success + mistaken),
            "non_200": [{"status": k[0], "terminal": k[1], "error": k[2], "delivery_mode": k[3], "count": n}
                        for k, n in non200.items()],
            "stream_warnings": dict(collections.Counter(row["warning"] for row in events if "warning" in row)),
        })
    return {
        "scenario": label,
        "evidence": str(evidence_path),
        "archive": str(archive_path),
        "archive_sha256": hashlib.sha256(archive_path.read_bytes()).hexdigest(),
        "evidence_statuses": evidence.get("gateway_http_statuses", evidence.get("statuses")),
        "archive_statuses": dict(collections.Counter(row["status"] for row in requests)),
        "threshold": cfg["breaker"]["outlier"]["error_rate"],
        "minimum_requests": cfg["breaker"]["outlier"]["min_requests"],
        "window_seconds": window,
        "delivery_mode": cfg["cache"]["singleflight"]["delivery_mode"],
        "post_header_timeouts": [{"ts": row["ts"], "backend_id": row.get("backend_id")} for row in upstream_timeouts],
        "other_gateway_503": sum(row["status"] == 503 and not row.get("upstream_failure_scope") for row in requests),
        "windows": windows,
    }


if __name__ == "__main__":
    result = {
        "method": "Per-replica access rows in the configured whole-second buckets, through the transition timestamp. Breaker votes reconstructed from complete origin generations and live context-canceled reads; historical transitions omit the actual numerator and denominator.",
        "cases": [
            extract("Qwen C128", QWEN, QWEN / "c64-live-evidence.json"),
            extract("12.914 RPS", RECOVERY / "2B-step-06", RECOVERY / "break-evidence.json"),
        ],
    }
    (HERE / "archive-evidence.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
