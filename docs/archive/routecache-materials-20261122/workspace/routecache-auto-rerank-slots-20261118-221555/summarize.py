
import collections
import hashlib
import json
import math
import statistics
from pathlib import Path

root = Path.cwd()


def json_file(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def latency(values):
    samples = sorted(values)
    n = len(samples)
    if n == 0:
        return {"n":0}
    return dict(n=n, median_ms=statistics.median(samples),
                p99_ms=samples[math.ceil(.99*n)-1], max_ms=samples[-1])


def run_summary(directory, mode, expected_gateway):
    folder = directory/"runs"/mode
    summary = json_file(directory/"results.json")[mode]
    inputs = json_file(directory/"manifest.json")
    assert inputs["gateway_sha256"] == expected_gateway
    assert inputs["configured_requests"] == 128
    assert summary["status"] == "PASS" and summary["successes"] == summary["requests"] == 128
    assert summary["audit"]["peak_client_inflight"] == 64
    assert summary["audit"]["truth_answer_mismatch"] == summary["audit"]["new_reused"] == 0
    assert all(node["queue_threshold"]==0 for node in json_file(folder/"nodes-before.json"))
    inventory = json_file(folder/"native-rerank-slots.json")
    gateway_log = (folder/"gateway.log").read_text(encoding="utf-8")
    selected = [s for s in gateway_log.splitlines() if "semantic_rerank_slots_selected" in s]
    assert not selected if mode=="fixed" else len(selected)==1 and f'native_slots={inventory["count"]}' in selected[0]
    logs = {}
    for line in gateway_log.splitlines():
        if not line.startswith("{"):
            continue
        row = json.loads(line)
        if row.get("msg")=="request":
            logs[row["request_id"]]=row
    rows = json_file(folder/"requests-audited.json")
    opening = {r["request_id"] for r in sorted(rows,key=lambda r:r["start_perf_ns"])[:64]}
    hits = [r for r in rows if r["cache_layer"]=="L3"]
    assert all(r["truth_correct"] and r["observed_mock_terminal_records"]==0 for r in hits)
    first = [r for r in hits if r["request_id"] in opening]
    rank = [logs[r["request_id"]]["semantic_observation"]["rerank"] for r in first]
    def phase(key):
        return latency([r[key]/1e6 for r in rank if r[key] is not None])
    return dict(requests=len(rows),errors=summary["errors"],l3_hits=len(hits),opening_l3_hits=len(first),
                native_slots=inventory["count"],selected_slots_log=selected,
                overall_ttft=latency([r["ttft_ms"] for r in rows]),
                l3_ttft=latency([r["ttft_ms"] for r in hits]),
                opening_l3_ttft=latency([r["ttft_ms"] for r in first]),
                opening_rerank_gate=phase("gate_wait_ns"),
                opening_rerank_rpc=phase("work_ns")), rows


pairs = []
binary = digest(root/"gateway.exe")
for suffix, order in [("replay",["fixed","auto"]),("replay-reversed",["auto","fixed"])]:
    directory = root/suffix
    m = json_file(directory/"manifest.json")
    assert json_file(directory/"closed.json")["lease_released"]
    assert m["config_sha256"]["fixed"] == m["config_sha256"]["auto"]
    expected = m["gateway_sha256"]
    if suffix=="replay-reversed":
        assert expected == binary
    fixed, fixed_rows = run_summary(directory,"fixed",expected)
    auto, auto_rows = run_summary(directory,"auto",expected)
    assert fixed["native_slots"]==auto["native_slots"]
    assert fixed["l3_hits"] == auto["l3_hits"] == 40
    ids = lambda rows: {r["sequence"]:r["oracle_request_sha256"] for r in rows}
    assert ids(fixed_rows)==ids(auto_rows)
    pairs.append(dict(order=order,build_sha256=expected,fixed=fixed,auto=auto))
report=dict(gateway_sha256=binary,parent_overlay_sha256=(root/"parent-overlay-sha256.txt").read_text().strip(),
            switch="ROUTECACHE_RERANK_AUTO_SLOTS=1",
            scope="Two reversed-order paired C64 diagnostics using 128 identical requests per arm, four queue-disabled mocks, full L3. P99 uses nearest rank.",
            go_test=(root/"go-test.log").read_text(encoding="utf-8-sig").strip(),pairs=pairs)
(root/"validation.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
for result in pairs:
    print(result["order"], {mode:{k:result[mode][k] for k in ("overall_ttft","l3_ttft","opening_l3_ttft","errors")}
          for mode in ("fixed","auto")})
