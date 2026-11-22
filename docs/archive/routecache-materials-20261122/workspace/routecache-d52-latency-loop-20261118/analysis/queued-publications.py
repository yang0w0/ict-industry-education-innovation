"""Join queue observer rows to the native measured arm before reducing them."""
import argparse
import hashlib
import json
from pathlib import Path
from analyze_remote import collect, HERE


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("window")
    parser.add_argument("receipt", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    proof = json.loads(args.receipt.read_bytes())
    if proof.get("status") != "PASS_OFFLINE" or proof.get("activation") != "job-local binary":
        raise ValueError("Queue observer build receipt does not bind job-local activation")
    code = (HERE.parent / "candidate/queue-shadow/summarize.py").read_text().split('if __name__ == "__main__":')[0]
    script = r'''
from pathlib import Path
folder = Path(sys.argv[1])
manifest = json.loads((folder / "manifest.json").read_bytes())
assert manifest["role"] == "G" and manifest["concurrency"] == 256 and manifest["gateway_sha256"] == EXPECTED
with (folder / "requests-audited.jsonl").open() as source:
    clients = list(map(json.loads, source))
ids = {r["request_id"] for r in clients if r["request_id"]}
expected = {r["request_id"] for r in clients if r["ok"]}
seen, eligible, lines = set(), set(), []
with (folder / "gateway.log").open() as source:
    for line in source:
        try:
            event = json.loads(line)
        except ValueError:
            continue
        rid = event.get("request_id")
        if event.get("msg") != "request" or rid not in ids:
            continue
        assert rid not in seen
        seen.add(rid)
        if event.get("cache_outcome") == "MISS" and (event.get("phase_segments") or {}).get("queue_wait_ms", 0) > 0:
            eligible.add(rid)
        if "queue_shadow_v1" in event:
            lines.append((rid, line))
assert expected <= seen
counts = summarize(line for _, line in lines)
assert counts["queued_actual_misses"] == len(lines) and counts["queued_actual_misses"] > 0
observed = {rid for rid,_ in lines}
counts.update(native_attempts=len(clients), matched_gateway_rows=len(seen),
              missing_gateway_on_failed_attempts=len(ids-seen), visible_positive_queue_wait_misses=len(eligible),
              positive_queue_wait_without_shadow=len(eligible-observed), shadow_without_positive_queue_wait=len(observed-eligible))
print(json.dumps(counts))
'''
    data = collect(args.window, (code + "\nEXPECTED=" + repr(proof["candidate_sha256"]) + "\n" + script).encode())
    args.output.write_text(json.dumps({"gateway_sha256":proof["candidate_sha256"], "build_receipt_sha256":hashlib.sha256(args.receipt.read_bytes()).hexdigest(),
                                      "counts":data, "scope":"Native request ID join includes drain. Positive observed queue wait is a cross-check; local publications do not establish native re-hit eligibility or correctness."}, indent=2), encoding="utf8")
    print(json.dumps(data))


if __name__ == "__main__":
    main()
