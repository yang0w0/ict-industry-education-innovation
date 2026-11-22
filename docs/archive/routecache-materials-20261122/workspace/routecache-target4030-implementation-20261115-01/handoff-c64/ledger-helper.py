"""Append-only evidence ledger primitives. This module never starts a runtime/chat."""
import hashlib
import json
from pathlib import Path

NM = "NOT_MEASURED"
REQUIRED = {"record_id", "round_id", "kind", "campaign", "chat", "started_at", "ended_at", "elapsed_seconds",
    "starting_version", "candidate_version", "changes", "control", "hashes", "requests", "metrics", "hit_denominator",
    "new_reuse", "errors", "correctness", "repeated_windows", "confidence_intervals", "adoption", "evidence",
    "comparisons", "status"}


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def metric_template():
    return {k: NM for k in ["p99_ms", "p95_ms", "p55_ms", "tpot_all", "tpot_origin", "rps"]}


def comparisons():
    return {"increment_vs_previous_adopted": NM, "cumulative_vs_fixed_c64_initial_baseline": NM,
            "versus_historical_best": NM, "percentage_addition_allowed": False,
            "cross_batch_comparisons": "DESCRIPTIVE_ONLY_UNLESS_COMPARABILITY_AND_PAIRING_PROVEN"}


def event(record_id, campaign, kind="HISTORICAL_STAGE_IMPORT", **values):
    row = dict(record_id=record_id, round_id="PRE-C64", kind=kind, campaign=campaign,
        chat="HISTORICAL_CHAT_NOT_RECONSTRUCTED", started_at=NM, ended_at=NM, elapsed_seconds=NM,
        starting_version=NM, candidate_version=NM, changes=[], control=NM,
        hashes={"input": NM, "labels": NM, "primes": NM, "config": NM, "binary": NM, "source": NM},
        requests=NM, metrics=metric_template(), hit_denominator=NM, new_reuse=NM, errors=NM,
        correctness={"mock_performance": NM, "config_factual_answer": "UNKNOWN_AT_ORIGINAL_OBSERVATION",
                     "cache_match": "UNKNOWN", "real_generation_model": "NOT_RUN"},
        repeated_windows=NM, confidence_intervals=NM, adoption="HISTORICAL_ONLY_NO_C64_ADOPTION",
        evidence=[], comparisons=comparisons(), status=NM,
        c64_metrics=metric_template(), c64_cumulative_improvement=NM, c64_best=NM, c64_remaining_gap=NM)
    row.update(values)
    validate(row)
    return row


def validate(row):
    missing = REQUIRED - row.keys()
    if missing:
        raise ValueError("missing ledger fields: " + ", ".join(sorted(missing)))
    if row.get("kind") == "HISTORICAL_STAGE_IMPORT" and row.get("round_id") != "PRE-C64":
        raise ValueError("historical campaigns cannot become invented chat rounds")
    if row.get("kind") == "ROUND_PLAN" and row.get("status") != "NOT_STARTED":
        raise ValueError("a plan cannot claim a completed round")
    if row.get("kind") == "ROUND_PLAN" and any(v != NM for v in row.get("c64_metrics", {}).values()):
        raise ValueError("unstarted C64 metrics must remain NOT_MEASURED")
    if row.get("kind") == "ROUND_COMPLETE" and row.get("substantive_work") is not True:
        raise ValueError("a round requires substantive implementation, experiment or exclusion evidence")
    if row.get("task_complete") is True and row.get("c64_acceptance_status") != "PASS_SAME_VERSION_STABLE_AND_QUALITY":
        raise ValueError("task completion requires C64 same-version performance and quality acceptance")


def seal(rows):
    output, previous = [], None
    for sequence, value in enumerate(rows, 1):
        row = dict(value)
        validate(row)
        row.update(sequence=sequence, previous_record_sha256=previous)
        row["record_sha256"] = hashlib.sha256(canonical(row).encode("utf-8")).hexdigest()
        previous = row["record_sha256"]
        output.append(row)
    return output


def read_history(path):
    rows = [json.loads(line) for line in Path(path).read_text("utf-8").splitlines() if line.strip()]
    previous = None
    for sequence, row in enumerate(rows, 1):
        validate(row)
        claimed = row["record_sha256"]
        plain = {k: v for k, v in row.items() if k != "record_sha256"}
        if row["sequence"] != sequence or row["previous_record_sha256"] != previous or hashlib.sha256(canonical(plain).encode()).hexdigest() != claimed:
            raise ValueError("history hash-chain mismatch; do not rewrite old records")
        previous = claimed
    return rows


def append_event(directory, row, owner_thread_id):
    """Root/active owner supplies evidence; this does not transfer ownership."""
    directory = Path(directory)
    state = json.loads((directory / "STATE.json").read_text("utf-8"))
    if state["owner_chat"]["thread_id"] != owner_thread_id:
        raise PermissionError("only the recorded sole owner may append")
    path = directory / "HISTORY.jsonl"
    old = read_history(path)
    validate(row)
    if any(r["record_id"] == row["record_id"] for r in old):
        raise ValueError("record ID already exists; append a new correction/event")
    prepared = dict(row, sequence=len(old)+1, previous_record_sha256=old[-1]["record_sha256"] if old else None)
    prepared["record_sha256"] = hashlib.sha256(canonical(prepared).encode()).hexdigest()
    with path.open("a", encoding="utf-8") as stream:
        stream.write(canonical(prepared) + "\n")
    # HISTORY.md is a complete rendering, not a shortened replacement history.
    (directory / "HISTORY.md").write_text(render_history(old + [prepared]), encoding="utf-8")
    return prepared


def render_history(rows):
    text = ["# 全部累计历史", "", "旧campaign按原名导入，均属于PRE-C64历史阶段，不伪称独立聊天轮次。更正只追加，旧不利记录保留；C64比较未实测均为NOT_MEASURED。", "",
        "| 序号 | 记录/原campaign | 轮次/类型 | 状态 | 请求 | 耗时秒 | 采用结论 |",
        "| --- | --- | --- | --- | --- | --- | --- |"]
    for row in rows:
        text.append(f"| {row['sequence']} | {row['record_id']} / {row['campaign']} | {row['round_id']} / {row['kind']} | {row['status']} | {row['requests']} | {row['elapsed_seconds']} | {row['adoption']} |")
    for row in rows:
        text += ["", f"## {row['sequence']}. {row['record_id']}", "", "以下保留该记录全部字段、窗口摘要、hash、CI和证据；不截断历史。", "", "```json", json.dumps(row, ensure_ascii=False, indent=2), "```"]
    return "\n".join(text) + "\n"


def selftest():
    a = event("A", "failed-campaign", status="FAILED")
    b = event("B", "correction", kind="CORRECTION", status="CORRECTED", corrects_record_ids=["A"])
    rows = seal([a, b])
    assert rows[1]["previous_record_sha256"] == rows[0]["record_sha256"]
    assert "failed-campaign" in render_history(rows) and "CORRECTION" in render_history(rows)
    assert rows[0]["c64_cumulative_improvement"] == NM
    try:
        event("bad", "legacy", round_id="C64-R001")
        raise AssertionError("invented legacy round accepted")
    except ValueError:
        pass
    return "PASS_PURE_NO_LEDGER_WRITTEN"


if __name__ == "__main__":
    print(selftest())
