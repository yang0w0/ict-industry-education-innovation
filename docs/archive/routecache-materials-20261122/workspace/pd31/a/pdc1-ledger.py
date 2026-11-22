"""Offline eight-request pdc1 timing ledger; never sends traffic."""
import base64
import collections
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
import statistics
import subprocess
import time

ROOT = Path(__file__).resolve().parent
RUN = ROOT.parents[1] / "pdc1/run"
REPO = Path.cwd()


def fingerprint(path):
    b = path.read_bytes()
    return {"path": str(path), "bytes": len(b), "sha256": hashlib.sha256(b).hexdigest()}


def write(name, value):
    with (ROOT / name).open("x", encoding="utf-8") as f:
        json.dump(value, f, ensure_ascii=False, indent=2)
        f.write("\n")


with (RUN / "warmup/requests.csv").open(encoding="utf-8-sig", newline="") as f:
    csv_rows = list(csv.DictReader(f))
with gzip.open(RUN / "warmup/responses.jsonl.gz", "rt", encoding="utf-8") as f:
    raw_rows = [json.loads(x) for x in f if x.strip()]
raw_by_key = {(r["run_id"], int(r["trace_index"])): r for r in raw_rows}
assert len(csv_rows) == len(raw_rows) == len(raw_by_key) == 8
rows = []
for c in csv_rows:
    assert c["status_code"] == "200" and c["terminal_class"] == "success"
    assert c["warmup"] == "true" and c["cache_status"] == ""
    assert all(c[k] == "true" for k in ("response_complete", "output_units_valid", "first_content_observed"))
    key = (c["run_id"], int(c["trace_index"]))
    raw = raw_by_key[key]
    assert raw["response_status"] == 200 and not raw["capture_error"] and not raw["capture_limit_exceeded"]
    assert not raw["response_close_error"]
    body = base64.b64decode(raw["response_entity_base64"], validate=True)
    req_body = base64.b64decode(raw["request_body_base64"], validate=True)
    assert hashlib.sha256(body).hexdigest() == raw["response_entity_sha256"]
    assert hashlib.sha256(req_body).hexdigest() == raw["request_body_sha256"]
    assert len(body) == raw["response_entity_bytes"] == raw["captured_bytes"]
    headers = {k.lower(): v for k, v in raw["response_headers_redacted"].items()}
    assert "x-cache-status" not in headers and "x-cache-layer" not in headers
    req = json.loads(req_body)
    assert req["max_tokens"] == 512 and req["stream"] is True
    events = []
    done = False
    for block in body.decode("utf-8").replace("\r\n", "\n").split("\n\n"):
        data = "\n".join(line[5:].lstrip(" ") for line in block.splitlines() if line.startswith("data:"))
        if not data:
            continue
        assert not done
        if data == "[DONE]":
            done = True
        else:
            events.append(json.loads(data))
    assert done
    usages = [e["usage"] for e in events if isinstance(e.get("usage"), dict)]
    n = int(c["completion_tokens"])
    assert len(usages) == 1 and usages[0]["completion_tokens"] == n
    contents = [choice["delta"]["content"] for e in events for choice in e.get("choices", [])
                if isinstance(choice.get("delta"), dict) and isinstance(choice["delta"].get("content"), str)
                and choice["delta"]["content"]]
    assert len(contents) == math.ceil(n / 8)
    def ns(k):
        return int(c[k]) if c[k] else None
    clocks = {k: ns(k) for k in ("request_prep_elapsed_ns", "connection_wait_ns", "request_written_elapsed_ns",
              "first_response_byte_elapsed_ns", "response_headers_available_elapsed_ns", "first_frame_elapsed_ns",
              "first_content_elapsed_ns", "last_content_elapsed_ns", "total_elapsed_ns", "dispatch_lag_ns")}
    deltas = {
        "write_to_first_byte_ns": clocks["first_response_byte_elapsed_ns"] - clocks["request_written_elapsed_ns"],
        "first_byte_to_first_frame_ns": clocks["first_frame_elapsed_ns"] - clocks["first_response_byte_elapsed_ns"],
        "first_frame_to_first_content_ns": clocks["first_content_elapsed_ns"] - clocks["first_frame_elapsed_ns"],
        "first_content_to_last_content_ns": clocks["last_content_elapsed_ns"] - clocks["first_content_elapsed_ns"],
    }
    assert all(x >= 0 for x in deltas.values())
    rows.append({"run_id": key[0], "trace_index": key[1], "actual_output_work_units": n,
                 "raw_cache_status": c["cache_status"], "observed_request_prep": c["request_prep_observed"],
                 "observed_connection_wait": c["connection_wait_observed"], "client_sample_origin_ns": clocks,
                 "same_request_client_deltas_ns": deltas, "client_generation_window_tpot_ms": float(c["client_tpot_valid_ms"]),
                 "raw_full_entity_sha256": raw["response_entity_sha256"], "request_body_sha256": raw["request_body_sha256"],
                 "request_message_roles": [m["role"] for m in req["messages"]],
                 "complete_usage_and_DONE": True, "content_event_count": len(contents),
                 "mock_diagnostic_present": any("mock_diagnostic" in e for e in events),
                 "actual_cache_header_absent": True})

stages = []
for line_no, line in enumerate((RUN / "mock.log").read_text(encoding="utf-8").splitlines(), 1):
    at = line.find('{"event":"mock_request_stages"')
    if at >= 0:
        stage = json.loads(line[at:])
        assert stage["status"] == "completed"
        stage["physical_log_line"] = line_no
        stage["same_mock_request_after_prefill_to_first_content_ms"] = stage["first_content_elapsed_ms"] - stage["prefill_end_elapsed_ms"]
        stage["same_mock_request_decode_wall_per_work_unit_ms"] = stage["decode_wall_ms"] / stage["output_work_units"]
        stages.append(stage)
assert len(stages) == 8
assert collections.Counter(s["output_work_units"] for s in stages) == collections.Counter(r["actual_output_work_units"] for r in rows)
assert not any(s.get("request_id") for s in stages)

old_source = subprocess.check_output(["git", "show", "HEAD:services/mock-backend/main.go"])
before = json.loads((ROOT / "rng-seed-before.json").read_text(encoding="utf-8"))
assert hashlib.sha256(old_source).hexdigest() == before["files"]["services/mock-backend/main.go"]["sha256"]
old_lines = old_source.decode("utf-8").splitlines()
spans = [(155, 166), (210, 227), (397, 425), (557, 610), (671, 747), (759, 786), (798, 849), (1203, 1208)]
source_proof = {"repo_path": "services/mock-backend/main.go", "epoch": "before RNG change; git HEAD bytes equal A before-receipt",
                "sha256": hashlib.sha256(old_source).hexdigest(),
                "excerpts": [{"physical_first_line": a, "physical_last_line": b,
                              "text": "\n".join(old_lines[a-1:b]) + "\n"} for a, b in spans]}
source_paths = ["frozen-plan.json", "mock-status-before.json", "mock.log", "summary.json", "execution-identity.json",
                "warmup/requests.csv", "warmup/responses.jsonl.gz", "warmup/responses.jsonl.gz.index.jsonl",
                "warmup/requests_control.json", "warmup/requests.csv.manifest.json"]
ledger = {"schema": "pd31_A_pdc1_eight_warmup_timing_v1", "generated_unix_ns": time.time_ns(),
          "original_group_result": "failed statistics gate expected NONE; not repaired or promoted", "warmup_count": 8,
          "formal_dispatched": 0, "formal_not_dispatched": 24, "raw_cache_status": "empty preserved; no cache headers on verified direct Mock",
          "scope": "Eight warmup samples only, not a stable/sensitive rate qualification or formal goal result",
          "sources": [fingerprint(RUN / p) for p in source_paths], "rows": rows, "mock_stage_rows": stages,
          "mock_stage_pairing": "No request_id in direct stage log. Never paired to CSV by completion order or by output units, despite aggregate count reconciliation.",
          "clock_boundary": "Only same-client-origin ns deltas and separate same-Mock-request log deltas; no cross-process time or P99 subtraction.",
          "zero_boundary": "Observed zero prep/wait timestamps remain valid recorded zero within timer granularity, not a proof of physically zero cost. Connection wait overlaps request-to-write; not added twice.",
          "mechanism": "After prefill header/role are flushed; first nonempty content waits for eight per-unit decode sleeps. Default 8ms × 8 steps plus timer/loop overhead explains roughly 66ms after-prefill-to-content.",
          "metric_boundary": "For N>=8 the client first-to-last window omits the initial eight steps but its frozen denominator is N-1. Ideal constant-step window TPOT = step_ms*(N-8)/(N-1); backend decode wall/N is separate. No metric or chunk change proposed.",
          "old_effective_rng_seed": None, "rng_boundary": "Old Engine used time.Now().UnixNano and did not record effective seed. Current new rng-seed asset does not retroactively label pdc1/pdc2.",
          "old_mock_source": source_proof, "A_new_HTTP_services_or_Go_tests": 0}
write("pdc1-phase-ledger.json", ledger)
table = ["# pdc1 八条预热拆账", "", "原组保持 failed：统计门错误要求字面 NONE；8 条完整预热、24 正式未派发。这里只复核预热，不升级整组资格。", "",
         "同一客户端采样原点，单位 ms；精确整数 ns 与原始哈希见 pdc1-phase-ledger.json。", "",
         "| I | N | 连接等待 | 写出 | 首byte | 首frame | 首正文 | frame→正文 | 窗口TPOT |",
         "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
for r in rows:
    c, d = r["client_sample_origin_ns"], r["same_request_client_deltas_ns"]
    values = [r["trace_index"], r["actual_output_work_units"], *[c[k]/1e6 for k in ("connection_wait_ns", "request_written_elapsed_ns", "first_response_byte_elapsed_ns", "first_frame_elapsed_ns", "first_content_elapsed_ns")], d["first_frame_to_first_content_ns"]/1e6, r["client_generation_window_tpot_ms"]]
    table.append("| " + " | ".join(str(x) if isinstance(x, int) else f"{x:.4f}" for x in values) + " |")
table += ["", "prep 均 observed=true 且记录0；不是物理零开销证明。连接等待与请求写出阶段重叠，不再另加。", "",
          "写出→首byte 为120.1889–121.0986ms；首frame→正文65.7932–67.3634ms。Mock日志内部 prefill120.188–120.509ms，随后8个decode步骤才发首正文，符合8×8ms及定时/循环开销。不是未知Gateway延迟，D没有Gateway。", "",
          "Mock实际N为21..77（平均54.5）；输出长度为随机抽取、请求max512没有压低该范围。首8单位聚合使客户端窗口TPOT随N变化；不能把配置8ms或SSE事件数当作该窗口真值，也不修改现有主分母。", "",
          "direct stage日志没有request_id，因此仅在各自进程内拆账；没有按完成顺序或唯一N强行配对，也没有相减不同总体P99。空cache状态原样保留，分类依据明确D角色、真实target及无cache头。", "",
          "实际开关为单数 -stage-timing-header，另有 -diagnostic-timings；pdc1均off。本组旧seed缺测保持null；新seeded工具及pdc2独立保留身份。"]
with (ROOT / "pdc1-phase-ledger.md").open("x", encoding="utf-8") as f:
    f.write("\n".join(table) + "\n")
print(json.dumps({"ledger": fingerprint(ROOT / "pdc1-phase-ledger.json"), "report": fingerprint(ROOT / "pdc1-phase-ledger.md"),
                  "script": fingerprint(Path(__file__)), "raw_complete": len(rows), "A_new_HTTP": 0}, ensure_ascii=False))
