"""旧 A1（2026-10-30）连接拒绝与长等待的只读时间线归因复核（**v2：方法修正**）。

本工具**只读**既有证据：读取旧实验的客户端 CSV、精简网关日志、运行时采样、
节点采样与已冻结的分析结果，输出一份机器可读的统一时间轴。
它不启动任何服务、不跑负载、不改生产代码、不修改旧证据。

**v2 与 v1 的关系**：v2 使用**与 v1 完全相同的旧输入**，是一次**方法修正后的重新分析**，
**不是新实验**。v1 的结果文件保留原样，不被覆盖；v2 另存为新文件。

v2 修正了 v1 的以下方法缺陷（逐条对应可复核的测试）：

1. **逐秒统计拆成两条互不混淆的时间轴**
   - ``request_start_group``：按 ``started_at`` 分桶，给出**该秒发起请求的最终结果**；
   - ``event_time_group``：按事件**实际发生时刻**分桶（首字节、终态、写完）。
   v1 把两者混在同一张表里（把「该秒发起的请求」和「该秒发生的完成事件」并列）。
2. **完整成功的判定收紧**：v1 只看 ``status_code != 0``。v2 明确区分
   **HTTP 错误**、**200 但流不完整**、**完整成功**、**传输失败**、**未知**，
   成功口径不放宽（``status_code=200`` 且 ``response_complete=true`` 才算完整成功）。
3. **缺失 / 零 / 非零分离**：所有 ``or 0`` 写法改为显式缺测登记；
   Accept 调用历时、间隙、Accept→Active、Active→Handler、请求终态耗时、
   残差分解分别给出**覆盖数 / 零值数 / 非零值数 / 最大值**。
4. **Accept 观测的覆盖范围被显式限定**为「可与正式业务请求配对的连接首请求
   Accept 返回记录」；零计数不再被读成「监听器停止 / accept 停顿 / 内核没有接受连接」。
5. **两个 Accept 代理量分开命名**：Accept 返回墙钟 − 客户端请求起始（更宽窗口）、
   Accept 返回墙钟 − 客户端 Dial 成功取样时刻（连接级跨进程墙钟代理）。
6. **残差改名**为「按当前端点定义计算的同请求分解残差」，并登记边界限制。
7. **机制判断改用四档措辞**：直接观察到 / 与数据相容但未确认 /
   现有证据反驳到某个明确范围 / 无法区分。

冻结方法（先登记再计算，避免看图挑窗口）：

- 相对零点 = 正式轮 CSV 中最早的 ``started_at``（墙钟）。
- 主观察窗口 = 相对零点后 **20–35 秒**；上下文窗口 = **15–45 秒**；
  同时保留整轮概要，避免只看局部。
- 时间换算：
  - 请求起始 = CSV ``started_at``；
  - 拒绝终态 = ``started_at + total_elapsed_ns``；
  - 写完 / 首字节 = ``started_at + 各自 elapsed_ns``；
  - 网关 Accept 返回 = 网关记录 ``gateway_accept_return_unix_ns``（跨进程墙钟）；
  - 网关 handler 进入 ≈ 网关日志行 ``ts`` − ``duration_ms``（**近似值**：
    ``ts`` 是访问日志**写出**时刻，不是请求进入时刻；``duration_ms`` 截断到毫秒）。
- 同进程耗时一律保留单调时钟语义；跨进程墙钟只作代理量，登记精度与校准缺失。
- 长等待判据沿用旧实验已冻结的口径：写完→首字节 ≥ 10000ms **且**
  客户端 TTFT − handler TTFT ≥ 1000ms；两者都满足才算已确认长等待。
- 时间缺失、零值、负差、重复事件分别统计，不自动修补。

输出必须是**新文件**，且不得写进任何旧证据目录。
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

METHOD_VERSION = "a1-timeline-attribution/2026-10-30.v2"
SUPERSEDED_METHOD_VERSION = "a1-timeline-attribution/2026-10-30.v1"
PRIMARY_WINDOW = (20.0, 35.0)
CONTEXT_WINDOW = (15.0, 45.0)
LONG_WAIT_MIN_WRITE_TO_FIRST_BYTE_NS = 10_000_000_000
LONG_WAIT_MIN_CLIENT_MINUS_HANDLER_MS = 1000.0

# 请求结果分类（互斥且穷尽；未归类的一律进 unknown）
OUTCOME_COMPLETE_SUCCESS = "complete_success"
OUTCOME_TRANSPORT_FAILURE = "transport_failure"
OUTCOME_HTTP_ERROR = "http_error"
OUTCOME_INCOMPLETE_STREAM = "incomplete_stream"
OUTCOME_UNKNOWN = "unknown"
OUTCOMES = (
    OUTCOME_COMPLETE_SUCCESS,
    OUTCOME_TRANSPORT_FAILURE,
    OUTCOME_HTTP_ERROR,
    OUTCOME_INCOMPLETE_STREAM,
    OUTCOME_UNKNOWN,
)

# 客户端事件状态
EVENT_OK = "ok"
EVENT_NOT_OBSERVED = "not_observed"
EVENT_AMBIGUOUS = "ambiguous"
EVENT_UNPARSABLE = "unparsable"
EVENT_INVALID_TIME = "invalid_time"


# --------------------------------------------------------------------------
# 基础工具
# --------------------------------------------------------------------------
def parse_rfc3339_ns(text: str) -> int:
    """把 RFC3339（含小数）解析成整数纳秒，避免浮点转换损失。"""
    match = re.fullmatch(r"(.*T\d{2}:\d{2}:\d{2})(?:\.(\d+))?(Z|[+-]\d{2}:\d{2})", text)
    if not match:
        raise ValueError(f"unsupported timestamp: {text!r}")
    second, fraction, offset = match.groups()
    stamp = datetime.fromisoformat(second + offset.replace("Z", "+00:00"))
    delta = stamp.astimezone(timezone.utc) - datetime(1970, 1, 1, tzinfo=timezone.utc)
    return (delta.days * 86400 + delta.seconds) * 10**9 + int((fraction or "").ljust(9, "0"))


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def quantile_summary(values) -> dict:
    """分位数摘要。缺测不参与；零值是实测值，负值保留。"""
    data = sorted(float(v) for v in values)
    if not data:
        return {"n": 0}
    def pick(p: float) -> float:
        index = min(len(data) - 1, max(0, int(round(p * (len(data) - 1)))))
        return round(data[index], 6)
    return {
        "n": len(data),
        "min": round(data[0], 6),
        "p10": pick(0.10),
        "p50": pick(0.50),
        "p90": pick(0.90),
        "max": round(data[-1], 6),
    }


def signed_summary(values) -> dict:
    """有符号量的摘要：正/零/负分别计数，负差不截断、不删除。"""
    data = [float(v) for v in values]
    summary = quantile_summary(data)
    summary["negative"] = sum(1 for v in data if v < 0)
    summary["zero"] = sum(1 for v in data if v == 0)
    summary["positive"] = sum(1 for v in data if v > 0)
    return summary


def window_label(rel: float) -> str:
    if PRIMARY_WINDOW[0] <= rel <= PRIMARY_WINDOW[1]:
        return "primary"
    if CONTEXT_WINDOW[0] <= rel <= CONTEXT_WINDOW[1]:
        return "context"
    return "outside"


def classify_transport_error(error: str) -> str:
    """按错误文本分类传输失败；没有明确拒绝文本的一律标 unknown。"""
    text = (error or "").lower()
    if "refused" in text:
        return "connection_refused"
    if "reset" in text:
        return "connection_reset"
    if "eof" in text:
        return "unexpected_eof"
    if "timeout" in text or "deadline" in text:
        return "timeout"
    return "unknown"


def _to_int(value):
    """缺失 / 空串 / 不可解析一律返回 None；**真实零值保留为 0**。"""
    if value is None:
        return None
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value) if value.is_integer() else None
    text = str(value).strip()
    if not text:
        return None
    try:
        return int(text)
    except ValueError:
        return None


def _to_float(value):
    """缺失 / 空串 / 不可解析一律返回 None；**真实零值保留为 0.0**。"""
    if value is None:
        return None
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _text(value) -> str:
    if value is None:
        return ""
    return str(value).strip()


def second_bucket(absolute_ns: int, origin_ns: int) -> int:
    """半开区间 [k, k+1) 的秒桶号；用整数纳秒避免浮点边界漂移。"""
    return int((absolute_ns - origin_ns) // 10**9)


# --------------------------------------------------------------------------
# 读取既有证据
# --------------------------------------------------------------------------
CLIENT_FIELDS = (
    "request_id", "trace_index", "status_code", "error", "cache_status", "cache_outcome",
    "started_at", "total_elapsed_ns", "request_written_elapsed_ns", "first_response_byte_elapsed_ns",
    "first_content_elapsed_ns", "first_visible_content_ttft_ms", "dispatch_lag_ms", "warmup",
    "connection_established_observed", "connection_established_unix_ns",
    "request_written_observed", "first_response_byte_observed",
    "request_write_events", "first_response_byte_events",
    "response_complete", "request_state", "output_units_valid", "first_content_observed",
    "connection_wait_observed", "connection_wait_ns",
)


def read_client_rows(csv_path: Path) -> list:
    """流式读取正式 CSV，只保留需要的列。"""
    rows = []
    with csv_path.open(encoding="utf-8-sig", newline="") as handle:
        for raw in csv.DictReader(handle):
            rows.append({key: raw.get(key, "") for key in CLIENT_FIELDS})
    return rows


GATEWAY_FIELDS = (
    "request_id", "trace_index", "status", "duration_ms", "ingress_ms", "ts",
    "gateway_accept_return_unix_ns", "gateway_accept_wait_ns", "gateway_accept_gap_ns",
    "gateway_accept_to_connctx_ns", "gateway_accept_to_active_ns",
    "gateway_accept_return_to_active_ns", "gateway_active_to_handler_ns",
    "first_visible_ttft_ms", "ttft_ms", "stage_queue_wait_ms", "cache_status", "backend_id",
    "queue_wait_ms", "stage_prefill_ms",
)


def read_gateway_records(log_path: Path, wanted: set) -> dict:
    """流式扫描精简网关日志，只保留属于本轮客户端身份的请求记录。"""
    records = {}
    duplicates = 0
    with log_path.open(encoding="utf-8-sig") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                raw = json.loads(line)
            except json.JSONDecodeError:
                continue
            identity = raw.get("request_id")
            if identity is None or identity not in wanted:
                continue
            if identity in records:
                duplicates += 1
                continue
            records[identity] = {key: raw.get(key) for key in GATEWAY_FIELDS}
    records["__duplicates__"] = duplicates
    return records


def read_jsonl(path: Path) -> list:
    rows = []
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


# --------------------------------------------------------------------------
# 结果分类与事件有效性
# --------------------------------------------------------------------------
def classify_outcome(row: dict) -> dict:
    """把一行请求归入唯一的**最终结果**类别。

    - ``status_code == "0"`` → 传输失败（没有拿到 HTTP 响应）。
    - ``status_code == "200"`` 且 ``response_complete == "true"`` → 完整成功。
    - ``status_code == "200"`` 且 ``response_complete == "false"`` → 200 但流不完整。
    - 其它非空 ``status_code`` → HTTP 错误。
    - 状态码缺失或完整性缺失 → unknown（**不**当成成功，也不当成失败）。

    成功口径不比旧口径更松：旧口径只要求 ``status_code != 0``，本口径在此之上
    额外要求 ``response_complete == "true"``。
    """
    status = _text(row.get("status_code"))
    complete = _text(row.get("response_complete"))
    if not status:
        return {"outcome": OUTCOME_UNKNOWN, "status_code": None, "response_complete": complete or None}
    if status == "0":
        return {"outcome": OUTCOME_TRANSPORT_FAILURE, "status_code": status,
                "response_complete": complete or None}
    if status == "200":
        if complete == "true":
            return {"outcome": OUTCOME_COMPLETE_SUCCESS, "status_code": status,
                    "response_complete": complete}
        if complete == "false":
            return {"outcome": OUTCOME_INCOMPLETE_STREAM, "status_code": status,
                    "response_complete": complete}
        return {"outcome": OUTCOME_UNKNOWN, "status_code": status, "response_complete": None}
    return {"outcome": OUTCOME_HTTP_ERROR, "status_code": status, "response_complete": complete or None}


def read_first_byte_event(row: dict) -> dict:
    """判定客户端首字节事件是否可用于分桶。

    返回 ``{"state": ..., "elapsed_ns": ..., "events": ...}``：

    - ``ok``：observed=true、事件计数为 1、耗时可解析且非负、不超过总耗时；
    - ``not_observed``：没有观察到该事件（**不是 0**）；
    - ``ambiguous``：事件计数不是 1（多次事件或计数缺失）——单独登记，
      **不取其中一个冒充唯一事件**；
    - ``unparsable``：耗时字段缺失或不可解析；
    - ``invalid_time``：耗时为负或超过本请求总耗时。
    """
    observed = _text(row.get("first_response_byte_observed"))
    events = _text(row.get("first_response_byte_events"))
    elapsed = _to_int(row.get("first_response_byte_elapsed_ns"))
    if observed != "true":
        return {"state": EVENT_NOT_OBSERVED, "elapsed_ns": None, "events": events or None}
    if events != "1":
        return {"state": EVENT_AMBIGUOUS, "elapsed_ns": None, "events": events or None}
    if elapsed is None:
        return {"state": EVENT_UNPARSABLE, "elapsed_ns": None, "events": events}
    if elapsed < 0:
        return {"state": EVENT_INVALID_TIME, "elapsed_ns": None, "events": events}
    total = _to_int(row.get("total_elapsed_ns"))
    if total is not None and elapsed > total:
        return {"state": EVENT_INVALID_TIME, "elapsed_ns": None, "events": events}
    return {"state": EVENT_OK, "elapsed_ns": elapsed, "events": events}


def read_write_event(row: dict) -> dict:
    """同 ``read_first_byte_event``，用于「请求写完」事件。"""
    observed = _text(row.get("request_written_observed"))
    events = _text(row.get("request_write_events"))
    elapsed = _to_int(row.get("request_written_elapsed_ns"))
    if observed != "true":
        return {"state": EVENT_NOT_OBSERVED, "elapsed_ns": None, "events": events or None}
    if events != "1":
        return {"state": EVENT_AMBIGUOUS, "elapsed_ns": None, "events": events or None}
    if elapsed is None:
        return {"state": EVENT_UNPARSABLE, "elapsed_ns": None, "events": events}
    if elapsed < 0:
        return {"state": EVENT_INVALID_TIME, "elapsed_ns": None, "events": events}
    return {"state": EVENT_OK, "elapsed_ns": elapsed, "events": events}


def stage_field_coverage(name: str, values: list, missing: int, note: str = None) -> dict:
    """阶段字段的覆盖账：存在数 / 缺失数 / 零值数 / 非零值数 / 分布。

    **零值是实测值**，**缺失不补零**；两者必须分开呈现。
    """
    present = [float(v) for v in values]
    zeros = sum(1 for v in present if v == 0)
    nonzero = sum(1 for v in present if v != 0)
    summary = {
        "field": name,
        "present": len(present),
        "missing": missing,
        "zero": zeros,
        "nonzero": nonzero,
        "distribution": quantile_summary(present) if present else {"n": 0},
    }
    if note:
        summary["note"] = note
    return summary


# --------------------------------------------------------------------------
# 客户端事件与长等待判据
# --------------------------------------------------------------------------
def classify_client_rows(rows: list, gateway: dict) -> dict:
    """把客户端行分成失败、长等待与普通成功，并算出各自相对时刻。"""
    origin = None
    for row in rows:
        stamp = parse_rfc3339_ns(row["started_at"])
        if origin is None or stamp < origin:
            origin = stamp

    failures, long_waits, successes = [], [], []
    for row in rows:
        start = parse_rfc3339_ns(row["started_at"])
        record = gateway.get(row["request_id"]) or {}
        elapsed_total = _to_int(row["total_elapsed_ns"])
        outcome = classify_outcome(row)["outcome"]
        if outcome == OUTCOME_TRANSPORT_FAILURE:
            failures.append({
                "trace_index": _to_int(row["trace_index"]),
                "request_id": row["request_id"] or None,
                "start_rel": round((start - origin) / 1e9, 9),
                "terminal_rel": round((start + elapsed_total - origin) / 1e9, 9) if elapsed_total is not None else None,
                "duration_ms": round(elapsed_total / 1e6, 6) if elapsed_total is not None else None,
                "total_elapsed_missing": elapsed_total is None,
                "error_class": classify_transport_error(row["error"]),
                "error_text": row["error"],
            })
            continue
        if outcome != OUTCOME_COMPLETE_SUCCESS:
            # HTTP 错误 / 200 但流不完整 / 未知：都不是完整成功，
            # 也不进入长等待判据（判据要求完整成功语义）。
            continue
        successes.append(row)

        written = _to_int(row["request_written_elapsed_ns"])
        first_byte = _to_int(row["first_response_byte_elapsed_ns"])
        if written is None or first_byte is None:
            continue
        if row["request_written_observed"] != "true" or row["first_response_byte_observed"] != "true":
            continue
        if row["request_write_events"] != "1" or row["first_response_byte_events"] != "1":
            continue
        if first_byte - written < LONG_WAIT_MIN_WRITE_TO_FIRST_BYTE_NS:
            continue
        client_ttft_raw = _to_int(row["first_content_elapsed_ns"])
        client_ttft = (client_ttft_raw / 1e6) if client_ttft_raw is not None else _to_float(row["first_visible_content_ttft_ms"])
        handler_ttft = record.get("first_visible_ttft_ms")
        if client_ttft is None or handler_ttft is None:
            continue
        if client_ttft - float(handler_ttft) < LONG_WAIT_MIN_CLIENT_MINUS_HANDLER_MS:
            continue
        long_waits.append({
            "request_id": row["request_id"],
            "trace_index": _to_int(row["trace_index"]),
            "start_abs": start,
            "start_rel": round((start - origin) / 1e9, 9),
            "write_abs": start + written,
            "write_rel": round((start + written - origin) / 1e9, 9),
            "first_byte_abs": start + first_byte,
            "first_byte_rel": round((start + first_byte - origin) / 1e9, 9),
            "write_to_first_byte_ms": round((first_byte - written) / 1e6, 6),
            "cache_status": row["cache_status"],
            "cache_outcome": row["cache_outcome"],
            "client_ttft_ms": round(client_ttft, 6),
            "handler_ttft_ms": float(handler_ttft),
            "gateway_record": record,
            "client_dial_ns": _to_int(row["connection_established_unix_ns"]) if row["connection_established_observed"] == "true" else None,
            "client_conn_wait_ns": _to_int(row["connection_wait_ns"]) if row["connection_wait_observed"] == "true" else None,
            "client_total_ns": elapsed_total,
        })
    return {"origin": origin, "failures": failures, "long_waits": long_waits, "successes": successes}


# --------------------------------------------------------------------------
# 两条时间轴：按请求起始分组 / 按事件实际发生时间分组
# --------------------------------------------------------------------------
def build_request_start_group(rows: list, origin: int) -> dict:
    """**时间轴 A**：按 ``started_at`` 分桶，给出「该秒发起请求的最终结果」。

    这不是「该秒发生了多少完成事件」——完成事件可能落在别的秒桶里。
    """
    buckets = defaultdict(lambda: Counter())
    lags = defaultdict(list)
    for row in rows:
        start = parse_rfc3339_ns(row["started_at"])
        second = second_bucket(start, origin)
        bucket = buckets[second]
        bucket["dispatched"] += 1
        outcome = classify_outcome(row)["outcome"]
        bucket["final_" + outcome] += 1
        lag = _to_float(row["dispatch_lag_ms"])
        if lag is not None:
            lags[second].append(lag)
        else:
            bucket["dispatch_lag_missing"] += 1

    seconds = []
    totals = Counter()
    for second in sorted(buckets):
        bucket = buckets[second]
        for key, value in bucket.items():
            totals[key] += value
        seconds.append({
            "second": second,
            "rel_start": float(second),
            "window": window_label(float(second)),
            "dispatched": bucket["dispatched"],
            "final_complete_success": bucket["final_complete_success"],
            "final_transport_failure": bucket["final_transport_failure"],
            "final_http_error": bucket["final_http_error"],
            "final_incomplete_stream": bucket["final_incomplete_stream"],
            "final_unknown": bucket["final_unknown"],
            "dispatch_lag_ms": quantile_summary(lags.get(second, [])) if lags.get(second) else {"n": 0},
            "dispatch_lag_missing": bucket["dispatch_lag_missing"],
        })
    final_total = sum(totals["final_" + outcome] for outcome in OUTCOMES)
    return {
        "semantics": "按请求发起时间（started_at）分桶；本表的每一列都是**该秒发起请求的最终结果**，"
                     "不是该秒发生的完成事件。终态事件落在哪一秒请看 event_time_group。",
        "axis": "request_start_time",
        "totals": {
            "dispatched": totals["dispatched"],
            "final_outcome_total": final_total,
            "final_complete_success": totals["final_complete_success"],
            "final_transport_failure": totals["final_transport_failure"],
            "final_http_error": totals["final_http_error"],
            "final_incomplete_stream": totals["final_incomplete_stream"],
            "final_unknown": totals["final_unknown"],
        },
        "seconds": seconds,
    }


def build_event_time_group(rows: list, long_waits: list, origin: int) -> dict:
    """**时间轴 B**：按事件**实际发生时刻**分桶。

    - 首字节：``started_at + first_response_byte_elapsed_ns``（要求 observed、
      事件唯一、耗时有效）；
    - 完整成功终态 / 失败终态：``started_at + total_elapsed_ns``；
    - 长等待写完：``started_at + request_written_elapsed_ns``；
    - 长等待首字节：同首字节换算式。

    缺失、多次事件与矛盾标记单独登记，**不补零、不取一个冒充唯一事件**。
    """
    buckets = defaultdict(lambda: Counter())
    first_byte_states = Counter()
    outcome_counts = Counter()
    terminal_missing = Counter()
    start_seconds = set()
    for row in rows:
        start = parse_rfc3339_ns(row["started_at"])
        start_seconds.add(second_bucket(start, origin))
        outcome = classify_outcome(row)["outcome"]
        outcome_counts[outcome] += 1
        event = read_first_byte_event(row)
        first_byte_states[event["state"]] += 1
        if event["state"] == EVENT_OK:
            buckets[second_bucket(start + event["elapsed_ns"], origin)]["first_byte_events"] += 1
        total = _to_int(row["total_elapsed_ns"])
        if total is None:
            terminal_missing[outcome] += 1
            continue
        second = second_bucket(start + total, origin)
        buckets[second]["terminal_" + outcome] += 1

    # 长等待事件（写完 / 首字节）按**真实发生时刻**入桶
    for wait in long_waits:
        buckets[second_bucket(wait["write_abs"], origin)]["long_wait_write"] += 1
        buckets[second_bucket(wait["first_byte_abs"], origin)]["long_wait_first_byte"] += 1

    seconds = []
    totals = Counter()
    # 输出所有「有派发或有事件」的秒桶；没有事件的秒桶显式给出 0，
    # 避免读者把「桶不存在」误读成「数据缺失」。
    for second in sorted(set(buckets) | start_seconds):
        bucket = buckets[second]
        for key, value in bucket.items():
            totals[key] += value
        seconds.append({
            "second": second,
            "rel_start": float(second),
            "window": window_label(float(second)),
            "first_byte_events": bucket["first_byte_events"],
            "terminal_complete_success": bucket["terminal_complete_success"],
            "terminal_transport_failure": bucket["terminal_transport_failure"],
            "terminal_http_error": bucket["terminal_http_error"],
            "terminal_incomplete_stream": bucket["terminal_incomplete_stream"],
            "terminal_unknown": bucket["terminal_unknown"],
            "long_wait_write": bucket["long_wait_write"],
            "long_wait_first_byte": bucket["long_wait_first_byte"],
        })
    return {
        "semantics": "按事件**实际发生时刻**分桶；同一秒里的事件可能来自更早发起的请求。"
                     "首字节要求 observed 且事件唯一；终态用 started_at + total_elapsed_ns。",
        "axis": "event_time",
        "totals": {
            "first_byte_events": totals["first_byte_events"],
            "terminal_complete_success": totals["terminal_complete_success"],
            "terminal_transport_failure": totals["terminal_transport_failure"],
            "terminal_http_error": totals["terminal_http_error"],
            "terminal_incomplete_stream": totals["terminal_incomplete_stream"],
            "terminal_unknown": totals["terminal_unknown"],
            "long_wait_write": totals["long_wait_write"],
            "long_wait_first_byte": totals["long_wait_first_byte"],
        },
        "first_byte_event_states": dict(first_byte_states),
        "outcome_counts": dict(outcome_counts),
        "terminal_missing_by_outcome": dict(terminal_missing),
        "seconds": seconds,
    }


def build_conservation_checks(start_group: dict, event_group: dict, rows: list) -> dict:
    """两条时间轴**各自**的总数守恒核验。

    两条时间轴**不要求**每秒的派发数等于终态数——那会把不同轴混起来。
    """
    start_totals = start_group["totals"]
    event_totals = event_group["totals"]
    states = event_group["first_byte_event_states"]
    total_rows = len(rows)
    fb_accounted = sum(states.get(state, 0) for state in
                        (EVENT_OK, EVENT_NOT_OBSERVED, EVENT_AMBIGUOUS, EVENT_UNPARSABLE, EVENT_INVALID_TIME))
    outcome_total = sum(event_group["outcome_counts"].values())
    return {
        "request_start_group": {
            "dispatched_total": start_totals["dispatched"],
            "final_outcome_total": start_totals["final_outcome_total"],
            "balanced": start_totals["dispatched"] == start_totals["final_outcome_total"] == total_rows,
            "rule": "该秒发起请求数 = 该秒发起请求的最终结果数之和 = 正式请求总数",
        },
        "event_time_group": {
            "first_byte": {
                "counted": event_totals["first_byte_events"],
                "not_observed": states.get(EVENT_NOT_OBSERVED, 0),
                "ambiguous": states.get(EVENT_AMBIGUOUS, 0),
                "unparsable": states.get(EVENT_UNPARSABLE, 0),
                "invalid_time": states.get(EVENT_INVALID_TIME, 0),
                "accounted_rows": fb_accounted,
                "total_rows": total_rows,
                "balanced": fb_accounted == total_rows,
            },
            "complete_success_terminal": {
                "counted": event_totals["terminal_complete_success"],
                "expected": event_group["outcome_counts"].get(OUTCOME_COMPLETE_SUCCESS, 0),
                "balanced": event_totals["terminal_complete_success"] ==
                            event_group["outcome_counts"].get(OUTCOME_COMPLETE_SUCCESS, 0),
            },
            "transport_failure_terminal": {
                "counted": event_totals["terminal_transport_failure"],
                "expected": event_group["outcome_counts"].get(OUTCOME_TRANSPORT_FAILURE, 0),
                "balanced": event_totals["terminal_transport_failure"] ==
                            event_group["outcome_counts"].get(OUTCOME_TRANSPORT_FAILURE, 0),
            },
            "rule": "每个统计量单独守恒；不同时间轴之间不做「每秒派发数 = 每秒终态数」的比较",
        },
        "outcome_accounting": {
            "total_rows": total_rows,
            "outcome_total": outcome_total,
            "balanced": outcome_total == total_rows,
        },
    }


# --------------------------------------------------------------------------
# 网关侧连接观测
# --------------------------------------------------------------------------
ACCEPT_COVERAGE_SCOPE = "可与正式业务请求配对的连接首请求 Accept 返回记录"
ACCEPT_NOT_COVERED = (
    "全部业务连接（非连接首请求的复用连接没有 Accept 字段）",
    "管理 / 监控 / 其它类型的连接",
    "监听器上的**全部** Accept 调用",
    "完整的内核事件流（无内核 accept 队列深度、无 SYN/RST 抓包）",
)


def build_accept_timeline(client_rows: list, gateway: dict, origin: int) -> dict:
    """逐秒 Accept 观测：可配对的连接首请求 Accept 返回记录、两个代理量、Accept 调用历时。

    配对规则：网关记录里的 ``gateway_accept_return_unix_ns`` 只出现在**连接的首个
    请求**上；按 ``request_id`` 与客户端行配对，取该连接自己的建连时刻。

    **覆盖范围限定**：这里统计的是「可与正式业务请求配对的连接首请求 Accept 返回记录」，
    **不是**全部 Accept 调用。某个秒桶计数为 0 只说明**该秒桶内没有可配对的记录**，
    不能推出监听器停止、accept goroutine 停顿或内核没有接受连接。
    """
    per_second = defaultdict(lambda: {
        "accepts": 0, "paired": 0, "dial_to_accept_s": [], "accept_to_request_start_s": [],
        "accept_wait_ms": [], "accept_gap_ms": [],
    })
    all_gaps, all_wait, all_gap = [], [], []
    all_accept_to_start = []
    wait_present, wait_missing, wait_zero, wait_nonzero = 0, 0, 0, 0
    gap_present, gap_missing, gap_zero, gap_nonzero = 0, 0, 0, 0
    unpaired_accepts = 0
    for row in client_rows:
        identity = row["request_id"]
        if not identity:
            continue
        record = gateway.get(identity)
        if not record:
            continue
        accept = record.get("gateway_accept_return_unix_ns")
        if accept is None:
            continue
        second = second_bucket(accept, origin)
        bucket = per_second[second]
        bucket["accepts"] += 1
        start_abs = parse_rfc3339_ns(row["started_at"])
        bucket["accept_to_request_start_s"].append((accept - start_abs) / 1e9)
        all_accept_to_start.append((accept - start_abs) / 1e9)

        wait_raw = record.get("gateway_accept_wait_ns")
        if wait_raw is None:
            wait_missing += 1
        else:
            wait_present += 1
            wait_ms = float(wait_raw) / 1e6
            bucket["accept_wait_ms"].append(wait_ms)
            all_wait.append(wait_ms)
            if wait_ms == 0:
                wait_zero += 1
            else:
                wait_nonzero += 1
        gap_raw = record.get("gateway_accept_gap_ns")
        if gap_raw is None:
            gap_missing += 1
        else:
            gap_present += 1
            gap_ms = float(gap_raw) / 1e6
            bucket["accept_gap_ms"].append(gap_ms)
            all_gap.append(gap_ms)
            if gap_ms == 0:
                gap_zero += 1
            else:
                gap_nonzero += 1

        if row["connection_established_observed"] == "true":
            dial = _to_int(row["connection_established_unix_ns"])
            if dial is not None:
                delta = (accept - dial) / 1e9
                bucket["dial_to_accept_s"].append(delta)
                bucket["paired"] += 1
                all_gaps.append(delta)
            else:
                unpaired_accepts += 1
        else:
            unpaired_accepts += 1

    timeline = []
    for second in sorted(per_second):
        bucket = per_second[second]
        timeline.append({
            "second": second,
            "rel_start": float(second),
            "window": window_label(float(second)),
            "paired_connection_accept_records": bucket["accepts"],
            "paired_with_client_dial_sample": bucket["paired"],
            "accept_minus_dial_sample_s": quantile_summary(bucket["dial_to_accept_s"]) if bucket["dial_to_accept_s"] else {"n": 0},
            "accept_minus_request_start_s": quantile_summary(bucket["accept_to_request_start_s"]) if bucket["accept_to_request_start_s"] else {"n": 0},
            "accept_call_duration_ms": quantile_summary(bucket["accept_wait_ms"]) if bucket["accept_wait_ms"] else {"n": 0},
            "accept_gap_ms_max": round(max(bucket["accept_gap_ms"]), 6) if bucket["accept_gap_ms"] else None,
        })
    return {
        "coverage_scope": ACCEPT_COVERAGE_SCOPE,
        "coverage_note": "网关只在**连接的首个请求**上写 Accept 侧字段，因此配对是连接级的；"
                         "计数为 0 只表示该秒桶内没有可配对的记录。",
        "not_covered": list(ACCEPT_NOT_COVERED),
        "per_second": timeline,
        "proxies": {
            "accept_minus_client_dial_sample_s": {
                "name": "客户端 Dial 成功返回后取样时刻 → 服务端 Accept 返回取样时刻的跨进程墙钟差",
                "source": "网关 gateway_accept_return_unix_ns − 客户端 connection_established_unix_ns",
                "clock": "跨进程墙钟（两侧独立取样，无时钟校准）",
                "coverage": {"paired_records": len(all_gaps),
                             "accepts_without_usable_client_dial": unpaired_accepts},
                "signed_distribution_s": signed_summary(all_gaps),
                "limits": [
                    "只作辅助代理量：不是内核 accept 队列驻留时间的直接测量（M14/M11 契约如此登记）。",
                    "负差不截断、不删除。",
                    "连接被复用时取的是该连接自己的建连时刻，不是本次请求的时刻。",
                    "无时钟校准，跨进程墙钟差可能含时钟偏移。",
                ],
            },
            "accept_minus_client_request_start_s": {
                "name": "服务端 Accept 返回取样时刻 − 客户端请求 started_at 的跨进程墙钟差",
                "source": "网关 gateway_accept_return_unix_ns − 客户端 started_at",
                "clock": "跨进程墙钟（两侧独立取样，无时钟校准）",
                "coverage": {"paired_records": len(all_accept_to_start)},
                "signed_distribution_s": signed_summary(all_accept_to_start),
                "limits": [
                    "这是一个**更宽的窗口**：客户端请求开始后到 Accept 返回之间还包含建连等全部等待。",
                    "**不得**把它当成「Dial→Accept 代理量」的同义词，也不得用它替代后者。",
                    "同属跨进程墙钟代理，没有时钟校准。",
                ],
            },
        },
        "accept_call_duration_ms": {
            "field": "gateway_accept_wait_ns",
            "semantics": "包装层测得的 Accept() 调用历时（可能含等待连接到达、系统调用返回与调度因素）",
            "present": wait_present, "missing": wait_missing, "zero": wait_zero, "nonzero": wait_nonzero,
            "distribution_ms": quantile_summary(all_wait),
        },
        "accept_gap_ms": {
            "field": "gateway_accept_gap_ns",
            "semantics": "相邻两次 Accept 返回取样时刻之间的间隔；单凭它无法区分应用繁忙与内核积压",
            "present": gap_present, "missing": gap_missing, "zero": gap_zero, "nonzero": gap_nonzero,
            "distribution_ms": quantile_summary(all_gap),
        },
        "dial_to_accept_signed_s": signed_summary(all_gaps),
        "accept_wait_ms": quantile_summary(all_wait),
        "accept_gap_ms": quantile_summary(all_gap),
        "accepts_without_usable_client_dial": unpaired_accepts,
    }


def decompose_long_waits(long_waits: list, rows_by_id: dict) -> dict:
    """把长等待按**当前端点定义**做同请求分解。

    两个不同的量，分别命名：

    1. ``accept_minus_request_start_s``：Accept 返回墙钟 − 客户端请求 started_at
       （更宽的窗口，含建连等全部等待）；
    2. ``accept_minus_dial_sample_s``：Accept 返回墙钟 − 客户端 Dial 成功取样时刻
       （连接级跨进程墙钟代理）。

    残差 = 客户端总耗时 − (Accept 相对请求起始时间 + gateway duration)，
    命名为**按当前端点定义计算的同请求分解残差**；起止边界不完全一致、
    gateway duration 有精度限制、含跨进程墙钟假设、日志写出时刻不等于最后字节交付时刻，
    因此**不能**无条件解释为精确的客户端读响应耗时。
    """
    pieces = []
    for wait in long_waits:
        record = wait["gateway_record"]
        accept = record.get("gateway_accept_return_unix_ns")
        duration_ms = record.get("duration_ms")
        log_ts = record.get("ts")
        start_abs = wait["start_abs"]
        dial = wait.get("client_dial_ns")
        accept_minus_start = (accept - start_abs) / 1e9 if accept is not None else None
        accept_minus_dial = (accept - dial) / 1e9 if (accept is not None and dial is not None) else None
        log_rel = round((parse_rfc3339_ns(log_ts) - start_abs) / 1e9, 9) if log_ts else None
        client_total_ms = round(wait["client_total_ns"] / 1e6, 6) if wait.get("client_total_ns") is not None else None
        pieces.append({
            "accept_minus_request_start_s": accept_minus_start,
            "accept_minus_dial_sample_s": accept_minus_dial,
            "accept_to_log_ts_rel": log_rel,
            "gateway_duration_ms": duration_ms,
            "client_total_ms": client_total_ms,
            "handler_ttft_ms": wait["handler_ttft_ms"],
            "client_ttft_ms": wait["client_ttft_ms"],
            "stage_queue_wait_ms": record.get("stage_queue_wait_ms"),
            "gateway_queue_wait_ms": record.get("queue_wait_ms"),
            "ingress_ms": record.get("ingress_ms"),
            "client_conn_wait_ms": (wait["client_conn_wait_ns"] / 1e6)
                                  if wait.get("client_conn_wait_ns") is not None else None,
            "accept_to_active_ns": record.get("gateway_accept_to_active_ns"),
            "accept_return_to_active_ns": record.get("gateway_accept_return_to_active_ns"),
            "active_to_handler_ns": record.get("gateway_active_to_handler_ns"),
            "accept_wait_ns": record.get("gateway_accept_wait_ns"),
            "accept_gap_ns": record.get("gateway_accept_gap_ns"),
        })

    def collect(key):
        return [p[key] for p in pieces if p[key] is not None]

    def coverage(field, key, note=None):
        values = collect(key)
        return stage_field_coverage(field, values, len(pieces) - len(values), note)

    residuals, residual_inputs = [], []
    residuals_dial = []
    for piece in pieces:
        if piece["accept_minus_request_start_s"] is None:
            continue
        if piece["client_total_ms"] is None or piece["gateway_duration_ms"] is None:
            continue
        expected_ms = piece["accept_minus_request_start_s"] * 1000.0 + float(piece["gateway_duration_ms"])
        residuals.append(piece["client_total_ms"] - expected_ms)
        residual_inputs.append(piece["client_total_ms"])
        if piece["accept_minus_dial_sample_s"] is not None:
            residuals_dial.append(piece["client_total_ms"] -
                                  (piece["accept_minus_dial_sample_s"] * 1000.0 + float(piece["gateway_duration_ms"])))
    return {
        "n": len(pieces),
        "accept_minus_request_start_s": {
            "name": "Accept 返回墙钟 − 客户端请求 started_at",
            "source": "网关 gateway_accept_return_unix_ns − 客户端 started_at",
            "clock": "跨进程墙钟",
            "coverage": len(collect("accept_minus_request_start_s")),
            "signed_distribution_s": signed_summary(collect("accept_minus_request_start_s")),
            "limits": [
                "这是**更宽的窗口**：客户端请求开始后到 Accept 返回之间含建连等全部等待。",
                "**不是**「Dial→Accept 连接级代理量」；两者必须分开引用。",
                "跨进程墙钟，无时钟校准，负差保留。",
            ],
        },
        "accept_minus_dial_sample_s": {
            "name": "Accept 返回墙钟 − 客户端 Dial 成功取样时刻",
            "source": "网关 gateway_accept_return_unix_ns − 客户端 connection_established_unix_ns",
            "clock": "跨进程墙钟",
            "coverage": len(collect("accept_minus_dial_sample_s")),
            "signed_distribution_s": signed_summary(collect("accept_minus_dial_sample_s")),
            "limits": [
                "连接级跨进程墙钟代理量；不是内核 accept 队列驻留时间的直接测量。",
                "与上一项共用同一个 Accept 返回墙钟样本点，**不是**独立测量。",
                "负差保留，缺测不补零。",
            ],
        },
        "handler_ttft_ms": quantile_summary(collect("handler_ttft_ms")),
        "client_ttft_ms": quantile_summary(collect("client_ttft_ms")),
        "client_conn_wait_ms": quantile_summary(collect("client_conn_wait_ms")),
        "stage_queue_wait_ms": coverage(
            "stage_queue_wait_ms", "stage_queue_wait_ms",
            note="按 M11 契约，阶段信息来自上游响应头 X-Mock-Stage-Timing（Mock 后端回传），"
                 "**是后端侧排队**，不是网关排队；真实上游无此字段。"),
        "gateway_queue_wait_ms": coverage(
            "queue_wait_ms", "gateway_queue_wait_ms",
            note="网关自身排队字段；本轮访问日志中该字段不存在 ⇒ 网关排队时长**无直接观测**。"),
        "ingress_ms": coverage(
            "ingress_ms", "ingress_ms",
            note="客户端 ready 时刻（X-Client-Ready-Unix-Nano）→ 网关 handler 开始的跨进程墙钟差；"
                 "含客户端侧全部等待，且**依赖客户端墙钟时间戳**，与上面的墙钟代理量不构成独立证明。"),
        "gateway_duration_ms": coverage("duration_ms", "gateway_duration_ms"),
        "accept_to_active_ns": coverage(
            "gateway_accept_to_active_ns", "accept_to_active_ns",
            note="Accept 返回→连接首次 StateActive，仅连接首个请求记录；真实零值按实测登记，缺失不补零。"),
        "accept_return_to_active_ns": coverage(
            "gateway_accept_return_to_active_ns", "accept_return_to_active_ns",
            note="Accept 返回→连接首次 StateActive（起点为 Accept 返回取样时刻）。"),
        "active_to_handler_ns": coverage(
            "gateway_active_to_handler_ns", "active_to_handler_ns",
            note="StateActive→chat handler 开始的本地单调耗时。"),
        "accept_call_duration_ns": coverage(
            "gateway_accept_wait_ns", "accept_wait_ns",
            note="Accept() 调用历时；不能仅凭它大就断言连接尚未到达，也不能凭它小就断言连接早就在内核队列里。"),
        "accept_gap_ns": coverage(
            "gateway_accept_gap_ns", "accept_gap_ns",
            note="相邻两次 Accept 返回取样时刻之间的间隔。"),
        "client_total_ms": quantile_summary(residual_inputs),
        "same_request_decomposition_residual_ms": {
            "definition": "客户端总耗时 − (Accept 相对请求起始时间 + gateway duration)",
            "name": "按当前端点定义计算的同请求分解残差",
            "coverage": len(residuals),
            "distribution_ms": quantile_summary(residuals),
            "negative": sum(1 for v in residuals if v < 0),
            "limits": [
                "起止边界不完全一致：Accept 返回取样点与客户端 started_at / total_elapsed_ns 的端点定义不同。",
                "gateway duration（duration_ms）截断到毫秒，且是访问日志写出口径。",
                "含跨进程墙钟假设（Accept 侧是墙钟样本）。",
                "网关日志写出时刻不等于最后字节交付时刻。",
                "因此**不能**无条件解释为精确的客户端读响应耗时。",
            ],
            "allowed_reading": "现有分解与较大的额外延迟位于 handler 之前相容，残差较小。",
            "forbidden_reading": "不能据此宣称全部额外延迟已精确归因到某一层，也不能宣称已排除客户端因素。",
        },
        "same_request_decomposition_residual_dial_basis_ms": {
            "definition": "客户端总耗时 − (Accept 相对客户端 Dial 取样时刻 + gateway duration)",
            "note": "换用连接级代理量作参照的残差；与上一项共用同一个 Accept 返回样本点，不是独立测量。",
            "coverage": len(residuals_dial),
            "distribution_ms": quantile_summary(residuals_dial),
        },
    }


# --------------------------------------------------------------------------
# 运行时采样（CPU / TCP）与节点采样
# --------------------------------------------------------------------------
def summarize_runtime(samples: list, origin_ns: int) -> dict:
    """origin_ns 是纳秒；采样文件里的 unix 是**秒**，这里统一换算到相对秒。"""
    origin = origin_ns / 1e9
    rows = []
    previous_sample = None      # 上一个采样点（用于采样间隔与空洞）
    previous_cpu = None         # 上一个**有 CPU 值**的采样点（用于真实时间差上的 CPU 差分）
    for sample in samples:
        unix = sample.get("unix")
        if unix is None:
            continue
        rel = unix - origin
        cpu = sample.get("process_cpu_seconds_total")
        rate = None
        cpu_span = None
        if previous_cpu and previous_cpu["cpu"] is not None and cpu is not None and unix > previous_cpu["unix"]:
            cpu_span = unix - previous_cpu["unix"]
            rate = round((cpu - previous_cpu["cpu"]) / cpu_span, 6)
        sample_interval = None
        if previous_sample is not None and unix > previous_sample["unix"]:
            sample_interval = unix - previous_sample["unix"]
        rows.append({
            "rel": round(rel, 6),
            "unix": unix,
            "sample_interval_seconds": round(sample_interval, 6) if sample_interval is not None else None,
            "cpu_span_seconds": round(cpu_span, 6) if cpu_span is not None else None,
            "gateway_cpu_cores": rate,
            "gateway_cpu_total_s": cpu,
            "cpu_missing": cpu is None,
            "metrics_error": sample.get("metrics_error"),
            "receiver_thread_cpu_s": sample.get("gateway_receiver_cpu_seconds"),
            "runner_cpu_s": sample.get("runner_process_cpu_seconds"),
            "tcp": sample.get("tcp"),
            "window": window_label(rel),
        })
        previous_sample = {"unix": unix}
        if cpu is not None:
            previous_cpu = {"unix": unix, "cpu": cpu}

    intervals = [row["sample_interval_seconds"] for row in rows if row["sample_interval_seconds"] is not None]
    ordered = sorted(intervals)
    median_interval = ordered[len(ordered) // 2] if ordered else None
    gaps = []
    for row in rows:
        interval = row["sample_interval_seconds"]
        if interval is not None and median_interval and interval > 1.5 * median_interval:
            gaps.append({"rel": row["rel"], "sample_interval_seconds": interval})

    tcp_rows = []
    for row in rows:
        tcp = row.get("tcp")
        if not tcp:
            continue
        tcp_rows.append({
            "rel": row["rel"],
            "utc": tcp.get("utc"),
            "system_states": tcp.get("system_states"),
            "gateway_local_states": tcp.get("gateway_local_states"),
            "window": row["window"],
        })

    primary_tcp = [r for r in tcp_rows if r["window"] == "primary"]
    context_tcp = [r for r in tcp_rows if r["window"] == "context"]
    return {
        "samples": rows,
        "sample_count": len(rows),
        "sample_interval_s": quantile_summary(intervals),
        "median_sample_interval_s": median_interval,
        "sampling_gaps_over_1_5x_median": gaps,
        "cpu_missing_samples": [
            {"rel": r["rel"], "metrics_error": r["metrics_error"], "window": r["window"]}
            for r in rows if r["cpu_missing"]
        ],
        "cpu_rate_cores": quantile_summary([r["gateway_cpu_cores"] for r in rows if r["gateway_cpu_cores"] is not None]),
        "tcp_snapshots": tcp_rows,
        "tcp_snapshot_count": len(tcp_rows),
        "tcp_snapshots_in_primary_window": len(primary_tcp),
        "tcp_snapshots_in_context_window": len(context_tcp),
        "field_semantics": {
            "unix": "采样时刻（墙钟）",
            "gateway_cpu_total_s": "网关进程累计 CPU 秒，取自 /metrics 的 process_cpu_seconds_total；抓取失败即缺测",
            "gateway_cpu_cores": "相邻两次**有效** CPU 读数在真实时间差上的差分；中间缺测时跨距更长",
            "receiver_thread_cpu_s": "压测端日志接收线程 CPU，不是网关进程 CPU",
            "runner_cpu_s": "压测端 runner 自身进程 CPU，不是网关进程 CPU",
            "tcp.system_states": "系统总量 TCP 状态计数（所有进程/端口）",
            "tcp.gateway_local_states": "本地端口等于网关端口的连接状态计数",
        },
        "evidence_independence_note": {
            "cpu_and_metrics_reachability": "网关 CPU 与 /metrics 可达性来自**同一次抓取**（同一业务端口的 /metrics），"
                                            "因此二者**不是两份独立证据**；抓取失败同时造成 CPU 缺测与可达性不明。",
            "missing_not_zero": "抓取失败导致 CPU **缺测**；缺测既不等于 CPU 为 0，也不等于网关 CPU 已耗尽。",
            "scraper_wait_is_not_gateway_stall": "采样器自身的抓取等待/超时不能直接推成网关整体停顿；"
                                                 "它是采样侧观测行为，底层的网关侧原因未记录。",
        },
    }


def summarize_nodes(samples: list, origin_ns: int) -> dict:
    """origin_ns 是纳秒；采样文件里的 t 是**秒**，这里统一换算到相对秒。"""
    origin = origin_ns / 1e9
    rows = []
    for sample in samples:
        stamp = sample.get("t")
        if stamp is None:
            continue
        rel = stamp - origin
        nodes = sample.get("nodes") or []
        pressure = sample.get("pressure") or {}
        rows.append({
            "rel": round(rel, 6),
            "window": window_label(rel),
            "nodes": [{
                "node_id": node.get("node_id"),
                "inflight": node.get("inflight"),
                "waiting": node.get("waiting"),
                "failed": node.get("failed"),
                "rejected": node.get("rejected"),
                "down": node.get("down"),
                "max_inflight": node.get("max_inflight"),
            } for node in nodes],
            "pressure": {key: pressure.get(key) for key in
                         ("in_flight", "offered", "success", "other_fail", "reject_429", "timeout_503", "client_499")}
            if pressure else None,
        })
    peaks = defaultdict(lambda: {"peak_inflight": None, "peak_waiting": None})
    for row in rows:
        for node in row["nodes"]:
            ident = node.get("node_id")
            inflight = node.get("inflight")
            waiting = node.get("waiting")
            if isinstance(inflight, int) and (peaks[ident]["peak_inflight"] is None or inflight > peaks[ident]["peak_inflight"]):
                peaks[ident]["peak_inflight"] = inflight
            if isinstance(waiting, int) and (peaks[ident]["peak_waiting"] is None or waiting > peaks[ident]["peak_waiting"]):
                peaks[ident]["peak_waiting"] = waiting
    deltas = []
    for previous, current in zip(rows, rows[1:]):
        deltas.append(current["rel"] - previous["rel"])
    return {
        "samples": rows,
        "sample_count": len(rows),
        "sample_interval_s": quantile_summary(deltas),
        "node_peaks": {key: dict(value) for key, value in peaks.items()},
        "field_semantics": {
            "t": "采样时刻（墙钟）",
            "nodes[].inflight": "Mock 节点在途请求数",
            "nodes[].waiting": "Mock 节点排队等待数",
            "pressure": "网关路由压力计数（缺字段的采样原样保留为空，不补零）",
        },
    }


# --------------------------------------------------------------------------
# 环境前置状态比较
# --------------------------------------------------------------------------
def find_protocol(arm_dir: Path) -> Path | None:
    for candidate in (arm_dir / "protocol.json", arm_dir.parent / "protocol.json",
                      arm_dir.parent.parent / "protocol.json"):
        if candidate.is_file():
            return candidate
    return None


def describe_arm(label: str, arm_dir: Path) -> dict:
    run_path = arm_dir / "run.json"
    run = {}
    if run_path.is_file():
        run = json.loads(run_path.read_text(encoding="utf-8-sig"))
    warm_csv = arm_dir / "warm" / "load_warm.csv"
    warm_last = None
    if warm_csv.is_file():
        with warm_csv.open(encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                if row.get("started_at"):
                    warm_last = row["started_at"]
    measured_csv = arm_dir / "measured" / "requests.csv"
    formal_first = None
    if measured_csv.is_file():
        with measured_csv.open(encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                if row.get("warmup") == "false" and row.get("started_at"):
                    formal_first = row["started_at"]
                    break
    protocol_path = find_protocol(arm_dir)
    protocol = {}
    if protocol_path is not None:
        protocol = json.loads(protocol_path.read_text(encoding="utf-8-sig"))
    binaries = protocol.get("binaries", {}) if isinstance(protocol.get("binaries"), dict) else {}
    host_before = (run.get("host_before") or {}).get("tcp", {})
    host_after = (run.get("host_after") or {}).get("tcp", {})
    warm_gap = None
    if warm_last and formal_first:
        warm_gap = round((parse_rfc3339_ns(formal_first) - parse_rfc3339_ns(warm_last)) / 1e9, 6)
    return {
        "label": label,
        "arm_dir": str(arm_dir),
        "protocol_path": str(protocol_path) if protocol_path else None,
        "gateway_output_mode": run.get("gateway_output"),
        "gateway_gomaxprocs": run.get("gateway_gomaxprocs"),
        "client_gomaxprocs": run.get("client_gomaxprocs"),
        "admin_key_configured": run.get("admin_key_configured"),
        "accept_timing": run.get("accept_timing"),
        "gateway_port": run.get("gateway_port"),
        "mock_ports": run.get("ports"),
        "wall_seconds": run.get("wall_seconds"),
        "gateway_binary_sha256": (binaries.get("gateway") or {}).get("sha256") if isinstance(binaries.get("gateway"), dict) else None,
        "mock_binary_sha256": (binaries.get("mock") or {}).get("sha256") if isinstance(binaries.get("mock"), dict) else None,
        "loadgen_binary_sha256": (binaries.get("loadgen") or {}).get("sha256") if isinstance(binaries.get("loadgen"), dict) else None,
        "process_env": protocol.get("process_env"),
        "runtime_env": protocol.get("runtime_env"),
        "warm_last_started_at": warm_last,
        "formal_first_started_at": formal_first,
        "warm_to_formal_gap_s": warm_gap,
        "host_before_tcp_utc": host_before.get("utc"),
        "host_before_tcp_system_states": host_before.get("system_states"),
        "host_after_tcp_utc": host_after.get("utc"),
        "host_after_tcp_system_states": host_after.get("system_states"),
        "host_before_service_processes": (run.get("host_before") or {}).get("os_and_resources", {}).get("stdout"),
    }


def classify_preconditions(reference: dict, other: dict) -> list:
    """把前置状态比较分成 A（确认相同）/ B（确认不同）/ C（没有记录，无法比较）。"""
    items = []

    def compare(name, key, note=None):
        left, right = reference.get(key), other.get(key)
        if left is None or right is None:
            items.append({
                "item": name,
                "verdict": "C",
                "reference": left,
                "comparison": right,
                "note": note or "该项在两侧都没有记录，无法比较。",
            })
            return
        items.append({
            "item": name,
            "verdict": "A" if left == right else "B",
            "reference": left,
            "comparison": right,
            "note": note,
        })

    compare("网关二进制 SHA-256", "gateway_binary_sha256")
    compare("Mock 二进制 SHA-256", "mock_binary_sha256")
    compare("客户端(loadgen)二进制 SHA-256", "loadgen_binary_sha256",
            "客户端二进制不同即不能声称与旧客户端逐位相同。")
    compare("网关 stdout 输出模式", "gateway_output_mode")
    compare("网关 GOMAXPROCS", "gateway_gomaxprocs")
    compare("客户端 GOMAXPROCS", "client_gomaxprocs")
    compare("管理密钥已配置", "admin_key_configured")
    compare("accept_timing 配置", "accept_timing")
    compare("进程环境变量", "process_env")
    compare("运行时环境变量(GOGC/GOMEMLIMIT/GODEBUG)", "runtime_env")
    compare("预热结束→正式轮开始的间隔(s)", "warm_to_formal_gap_s")
    items.append({
        "item": "运行前主机 TCP 状态(TIME_WAIT/ESTABLISHED)",
        "verdict": "A" if reference.get("host_before_tcp_system_states") == other.get("host_before_tcp_system_states") else "B",
        "reference": reference.get("host_before_tcp_system_states"),
        "comparison": other.get("host_before_tcp_system_states"),
        "note": "两侧都是**运行前**的一次系统总量快照，只是单点，不能还原旧 A1 当时的完整主机状态。",
    })
    items.append({
        "item": "是否记录了当时的其它并发任务/进程",
        "verdict": "C",
        "reference": None,
        "comparison": None,
        "note": "两侧都没有记录并发任务清单；host_before 只记了系统服务列表（service_processes），不能据此推断没有并发负载。",
    })
    items.append({
        "item": "旧 A1 当时主机的完整状态（端口占用/其它负载）",
        "verdict": "C",
        "reference": None,
        "comparison": None,
        "note": "没有记录；当前主机状态不能还原旧 A1 当时的主机状态。",
    })
    return items


# --------------------------------------------------------------------------
# 机制证据表（四档措辞）
# --------------------------------------------------------------------------
JUDGMENT_OBSERVED = "直接观察到"
JUDGMENT_COMPATIBLE = "与数据相容但未确认"
JUDGMENT_REFUTED_SCOPE = "现有证据反驳到某个明确范围"
JUDGMENT_UNDISTINGUISHABLE = "无法区分"


def build_mechanism_assessment(context: dict) -> list:
    """按四档措辞登记机制判断。

    允许的措辞：直接观察到 / 与数据相容但未确认 / 现有证据反驳到某个明确范围 / 无法区分。
    「没有测到」不写成「已排除」。
    """
    listening = context["listening_snapshot"]
    same_port = context["same_port_success_counts"]
    stage = context["stage_coverage"]
    residual = context["residual"]
    accept_proxy = context["accept_proxy"]
    cpu = context["cpu"]
    overlap = context["overlap"]
    return [
        {
            "id": "H1",
            "hypothesis": "拒绝窗口内网关监听器消失 / 进程未监听该端口",
            "judgment": JUDGMENT_REFUTED_SCOPE,
            "scope": f"只反驳到「{listening['note']}」这一层；同端口在拒绝窗口所在秒仍有完整成功请求"
                     f"（第 {same_port['seconds']} 秒：{same_port['counts']}）。",
            "basis": [
                f"{listening['rel']} 秒的 TCP 快照显示网关端口 LISTENING={listening['listening']}。",
                "拒绝窗口所在秒内同端口仍有完整成功请求（事件轴上的完整成功终态）。",
            ],
            "limitations": [
                "25.462 秒这一份快照只证明**该次取样**看见了监听状态，不能排除相邻时刻的短暂变化。",
                "快照是 5 秒级密度，不能覆盖 1.735 秒拒绝窗口内的瞬时变化。",
                "因此不能写成「监听器消失已被反驳」，只能写成「在可观测范围内未出现监听器消失」。",
            ],
        },
        {
            "id": "H2",
            "hypothesis": "长等待由网关内部排队或后端（Mock）压力造成",
            "judgment": JUDGMENT_REFUTED_SCOPE,
            "scope": "「后端排队本身足以解释 10–14 秒的写完→首字节空窗」被反驳到明确范围："
                     f"Mock 回传的 stage_queue_wait_ms 仅 {stage['stage_queue_wait_ms']['distribution'].get('min')}–"
                     f"{stage['stage_queue_wait_ms']['distribution'].get('max')} ms（这是**后端**排队，不是网关排队）。"
                     "「网关内部排队」这一支**无法区分**——本轮访问日志没有网关侧 queue_wait_ms 字段，网关排队时长无直接观测。",
            "basis": [
                f"stage_queue_wait_ms 覆盖 {stage['stage_queue_wait_ms']['present']}/{stage['stage_queue_wait_ms']['present'] + stage['stage_queue_wait_ms']['missing']}，"
                f"范围 {stage['stage_queue_wait_ms']['distribution'].get('min')}–{stage['stage_queue_wait_ms']['distribution'].get('max')} ms。",
                f"网关侧 queue_wait_ms 字段 present={stage['gateway_queue_wait_ms']['present']}、"
                f"missing={stage['gateway_queue_wait_ms']['missing']} ⇒ 该轮未记录网关排队。",
                f"Accept→Active 零值 {stage['accept_to_active_ns']['zero']}、非零 {stage['accept_to_active_ns']['nonzero']}"
                f"（最大 {stage['accept_to_active_ns']['distribution'].get('max')} ns）；"
                f"Active→Handler 零值 {stage['active_to_handler_ns']['zero']}、非零 {stage['active_to_handler_ns']['nonzero']}"
                f"（最大 {stage['active_to_handler_ns']['distribution'].get('max')} ns）——**不是**「全为零」。",
            ],
            "limitations": [
                "阶段字段必须按契约区分：stage_queue_wait_ms 来自上游 X-Mock-Stage-Timing（Mock 后端回传）；"
                "网关自身排队是另一个字段 queue_wait_ms，本轮缺失。",
                "「Accept 调用短」只能说明该次系统调用本身不慢，**不能**据此排除系统调用或调度机制。",
            ],
        },
        {
            "id": "H3",
            "hypothesis": "长等待是压测客户端自身停顿造成的",
            "judgment": JUDGMENT_COMPATIBLE,
            "scope": f"客户端派发稳定、连接获取等待很小（GetConn→GotConn 最大 "
                     f"{context['client_conn_wait_max_ms']} ms），且同请求分解残差较小"
                     f"（p50 {residual['distribution_ms'].get('p50')} ms、max {residual['distribution_ms'].get('max')} ms）；"
                     "这些与「客户端读路径停顿」相容，但残差的端点边界不一致，**不构成精确排除**。",
            "basis": [
                f"客户端连接获取等待（GetConn→GotConn）覆盖 {context['client_conn_wait_coverage']} 条长等待，"
                f"最大 {context['client_conn_wait_max_ms']} ms。",
                f"按当前端点定义计算的同请求分解残差 p50={residual['distribution_ms'].get('p50')} ms、"
                f"max={residual['distribution_ms'].get('max')} ms、负值 {residual['negative']} 条（保留）。",
            ],
            "limitations": [
                "残差起止边界不完全一致，且含跨进程墙钟假设；不能写成「已排除客户端因素」。",
                "没有客户端同期 trace / goroutine 栈，无法判定客户端内部停顿机制。",
            ],
        },
        {
            "id": "H4",
            "hypothesis": "新连接在网关 Accept **之前**就等了数秒（连接级 pre-accept 等待）",
            "judgment": JUDGMENT_OBSERVED,
            "scope": f"现象本身被直接测到：连接级跨进程墙钟代理最大 {accept_proxy['max']} s"
                     f"（配对 {accept_proxy['coverage']} 条，负值 {accept_proxy['negative']} 条保留）；"
                     "但这只是**代理量**，不是内核 accept 队列驻留时间的直接测量。",
            "basis": [
                f"Accept 返回墙钟 − 客户端 Dial 取样时刻：max {accept_proxy['max']} s、p50 {accept_proxy['p50']} s。",
                f"Accept 调用历时本身最大 {stage['accept_call_duration_ns']['distribution'].get('max')} ns。",
            ],
            "limitations": [
                "跨进程墙钟无校准；负差保留。",
                "内核 accept 队列深度未采（Windows 平台不支持），无法分解成因。",
                "「连续若干秒没有可配对的 Accept 记录」只说明**可配对样本**在这些秒桶为空，"
                "不能说明监听器停止或内核没有接受连接。",
            ],
        },
        {
            "id": "H5",
            "hypothesis": "37 次主动拒绝由**内核 accept 队列 / 监听 backlog 溢出**造成",
            "judgment": JUDGMENT_COMPATIBLE,
            "scope": "时间关系与「堆积上升段」相容，但没有内核队列深度、没有拒绝原因、没有抓包，"
                     "因此不能确认，也不能排除。",
            "basis": [
                f"拒绝终态集中在相对 {overlap['refusal_window'][0]}–{overlap['refusal_window'][1]} 秒，"
                "与连接级代理等待的上升段同处一时段。",
                f"{listening['rel']} 秒快照显示监听状态存在（LISTENING={listening['listening']}）。",
            ],
            "limitations": [
                "内核 accept 队列深度未记录（平台限制）。",
                "没有内核给出主动拒绝的原因、没有 SYN/RST 抓包。",
                "不能用 connection_refused 直接推出 backlog 溢出。",
            ],
        },
        {
            "id": "H6",
            "hypothesis": "网关进程整体被阻塞（调度 / 日志 I/O 阻塞），同时造成拒绝与长等待",
            "judgment": JUDGMENT_COMPATIBLE,
            "scope": f"窗口内 /metrics 抓取失败 {cpu['missing_count']} 处（CPU 相应缺测），"
                     "说明同一次抓取没有拿到网关侧读数；这既可能是网关侧无响应，也可能是抓取侧自身等待，"
                     "现有证据无法区分。",
            "basis": [
                f"CPU 缺测采样点：{cpu['missing_rels']}。",
                f"有效 CPU 速率 p50 {cpu['p50']} 核、max {cpu['max']} 核（GOMAXPROCS=1）。",
            ],
            "limitations": [
                "网关 CPU 与 /metrics 可达性来自同一次抓取，不是两份独立证据。",
                "缺测不等于 CPU 为 0，也不等于网关 CPU 已耗尽。",
                "采样器自身的抓取等待不能直接推成网关整体停顿。",
                "没有异常同期 trace / goroutine 栈，无法断言调度机制。",
            ],
        },
        {
            "id": "H7",
            "hypothesis": "「拒绝」与「长等待」是同一个机制的两个面",
            "judgment": JUDGMENT_UNDISTINGUISHABLE,
            "scope": f"37 次拒绝与 141 条长等待存在时间重合（{overlap['note']}）；"
                     "但没有异常同期 trace、没有连续内核队列记录、没有拒绝原因记录，"
                     "因此**不能确认共同根因**；反过来，即使不重合也不能证明两者独立。",
            "basis": [
                f"拒绝终态区间 {overlap['refusal_window']} 秒；长等待写完区间 {overlap['long_write_window']} 秒、"
                f"首字节区间 {overlap['long_first_byte_window']} 秒。",
                f"长等待的额外延迟集中在 Accept 之前（{accept_proxy['p50']} s 量级，代理量）。",
            ],
            "limitations": [
                "时间重合只是关联，不构成因果证明。",
                "内核层与栈层证据缺失。",
            ],
        },
        {
            "id": "H8",
            "hypothesis": "「管道日志输出模式」是异常的**必要条件**",
            "judgment": JUDGMENT_UNDISTINGUISHABLE,
            "scope": "管道模式下出现过异常 ⇒ 只能排除「直接写大日志是必要条件」；"
                     "管道模式下也出现过正常运行 ⇒ 管道模式本身不足以保证触发异常；"
                     "模式是否为必要条件、是否改变概率，**没有可判定的对照**。",
            "basis": [],
            "limitations": [
                "旧实验与本轮都没有可判定的模式对照。",
            ],
        },
    ]


# --------------------------------------------------------------------------
# 主流程
# --------------------------------------------------------------------------
def build_result(arm_dir: Path, artifact_root: Path | None, comparisons: list,
                 previous_result: Path | None = None) -> dict:
    arm_dir = arm_dir.resolve(strict=True)
    paths = {
        "csv": arm_dir / "measured" / "requests.csv",
        "gateway": arm_dir / "gateway.log",
        "arm_analysis": arm_dir / "arm-analysis.json",
        "audit": arm_dir / "request-audit.json",
        "runtime": arm_dir / "runtime-samples.jsonl",
        "load": arm_dir / "load-samples.jsonl",
        "accept_timing": arm_dir / "accept-timing.json",
        "run": arm_dir / "run.json",
    }
    before = {name: sha256_file(path) for name, path in paths.items() if path.is_file()}

    rows = read_client_rows(paths["csv"])
    formal = [row for row in rows if row.get("warmup") == "false"]
    wanted = {row["request_id"] for row in formal if row["request_id"]}
    gateway = read_gateway_records(paths["gateway"], wanted)
    duplicates = gateway.pop("__duplicates__")

    classified = classify_client_rows(formal, gateway)
    origin = classified["origin"]
    failures = classified["failures"]
    long_waits = classified["long_waits"]
    rows_by_id = {row["request_id"]: row for row in formal if row["request_id"]}

    # 时间轴 A：按请求发起时间分组
    start_group = build_request_start_group(formal, origin)
    # 时间轴 B：按事件实际发生时间分组
    event_group = build_event_time_group(formal, long_waits, origin)
    conservation = build_conservation_checks(start_group, event_group, formal)

    accept_timeline = build_accept_timeline(formal, gateway, origin)
    decomposition = decompose_long_waits(long_waits, rows_by_id)

    runtime_samples = read_jsonl(paths["runtime"]) if paths["runtime"].is_file() else []
    load_samples = read_jsonl(paths["load"]) if paths["load"].is_file() else []
    runtime = summarize_runtime(runtime_samples, origin)
    nodes = summarize_nodes(load_samples, origin)

    # 交叉核验
    saved = json.loads(paths["arm_analysis"].read_text(encoding="utf-8-sig"))
    saved_ids = {row["request_id"] for row in saved.get("confirmed_long_waits", [])}
    computed_ids = {wait["request_id"] for wait in long_waits}
    independent = None
    if artifact_root is not None:
        candidate = artifact_root / "gateway-a1-timeline-review-20261030.json"
        if candidate.is_file():
            independent = json.loads(candidate.read_text(encoding="utf-8-sig"))

    cross_check = {
        "formal_requests": len(formal),
        "connection_refusals_computed": len(failures),
        "refusal_classes": dict(Counter(item["error_class"] for item in failures)),
        "confirmed_long_waits_computed": len(long_waits),
        "long_wait_cache_status": dict(Counter(wait["cache_status"] for wait in long_waits)),
        "long_wait_cache_outcome": dict(Counter(wait["cache_outcome"] for wait in long_waits)),
        "id_set_matches_saved_arm_analysis": computed_ids == saved_ids,
        "saved_arm_analysis_long_waits": len(saved_ids),
        "gateway_records_matched_by_request_id": len(gateway),
        "gateway_record_duplicate_ids": duplicates,
        "independent_review": None,
    }
    if independent is not None:
        independent_ids = {item["trace_index"] for item in independent.get("failure_events_seconds", [])}
        computed_trace = {item["trace_index"] for item in failures}
        cross_check["independent_review"] = {
            "path": str(artifact_root / "gateway-a1-timeline-review-20261030.json"),
            "connection_refusals": independent.get("connection_refusals"),
            "confirmed_long_waits": independent.get("confirmed_long_waits"),
            "refusal_count_matches": independent.get("connection_refusals") == len(failures),
            "long_wait_count_matches": independent.get("confirmed_long_waits") == len(long_waits),
            "refusal_trace_index_set_matches": independent_ids == computed_trace,
            "independent_failure_terminal_range_seconds": independent.get("failure_terminal_range_seconds"),
            "computed_failure_terminal_range_seconds": [
                round(min(item["terminal_rel"] for item in failures), 9),
                round(max(item["terminal_rel"] for item in failures), 9),
            ],
        }

    # 缺测清单
    accept_timing = json.loads(paths["accept_timing"].read_text(encoding="utf-8-sig")) if paths["accept_timing"].is_file() else {}
    kernel_queue = accept_timing.get("kernel_accept_queue", {}) if isinstance(accept_timing, dict) else {}
    primary_tcp = runtime["tcp_snapshots_in_primary_window"]
    refusal_terminals = [item["terminal_rel"] for item in failures if item["terminal_rel"] is not None]
    refusal_window = [round(min(refusal_terminals), 9), round(max(refusal_terminals), 9)] if refusal_terminals else None
    tcp_in_refusal_window = [
        {"rel": snapshot["rel"], "utc": snapshot["utc"], "gateway_local_states": snapshot["gateway_local_states"]}
        for snapshot in runtime["tcp_snapshots"]
        if refusal_window and refusal_window[0] <= snapshot["rel"] <= refusal_window[1]
    ]
    missing = [
        {
            "item": "内核 accept 队列深度",
            "status": "未记录",
            "detail": f"accept_timing.kernel_accept_queue.supported={kernel_queue.get('supported')}，"
                      f"samples={kernel_queue.get('samples')}（本机为 Windows，/proc/net/tcp 不可用）。"
                      "因此**不能**由 connection_refused 直接推出 backlog 溢出。",
        },
        {
            "item": "内核给出主动拒绝的原因",
            "status": "未记录",
            "detail": "客户端只拿到 'actively refused' 文本；没有内核侧的拒绝原因、SYN 队列状态或 RST 抓包。",
        },
        {
            "item": "拒绝窗口内的 TCP 状态快照密度",
            "status": "有记录但不充分",
            "detail": f"拒绝窗口 {refusal_window} 秒内只有 {len(tcp_in_refusal_window)} 个 TCP 快照"
                      f"（相对 {([s['rel'] for s in tcp_in_refusal_window]) or '无'} 秒）。"
                      f"整个主观察窗口 20–35 秒内共 {primary_tcp} 个。"
                      "5 秒级快照不能证明 1.735 秒的拒绝窗口内没有瞬时变化。",
        },
        {
            "item": "主观察窗口内的网关进程 CPU",
            "status": "部分缺测",
            "detail": "网关 CPU 来自 /metrics 的 process_cpu_seconds_total；"
                      f"采样序列中有 {len(runtime['cpu_missing_samples'])} 个采样点缺测（metrics 抓取失败）。"
                      "缺测**不等于** CPU 为 0，也不等于网关 CPU 已耗尽。",
        },
        {
            "item": "网关侧排队时长（queue_wait_ms）",
            "status": "未记录",
            "detail": "本轮访问日志没有网关自身的 queue_wait_ms 字段；"
                      "stage_queue_wait_ms 按 M11 契约来自上游 X-Mock-Stage-Timing，是**后端**排队。"
                      "因此网关内部排队时长**无直接观测**，不能声称已被排除。",
        },
        {
            "item": "异常同期 runtime trace / goroutine 栈",
            "status": "未记录",
            "detail": "旧 A1 没有任何异常同期 trace；没有栈证据就不能断言 goroutine 调度机制。",
        },
        {
            "item": "客户端与网关之间的时钟校准",
            "status": "未记录",
            "detail": "跨进程墙钟差没有做过偏移校准；两个 Accept 代理量都只是有符号代理量。",
        },
        {
            "item": "网关日志中 33 条 stream_timing 警告的字段",
            "status": "未保留",
            "detail": "精简后的 gateway.log 只保留了 ts/level/msg，周期采样内容不在留存里。",
        },
        {
            "item": "旧 A1 运行时的其它并发任务清单",
            "status": "未记录",
            "detail": "host_before 只记录了系统服务列表，没有并发负载/进程清单。",
        },
        {
            "item": "非正式业务连接（管理/监控等）的 Accept 记录",
            "status": "不可得",
            "detail": "本工具只统计可与正式业务请求配对的连接首请求 Accept 返回记录；"
                      "其余连接的 Accept 调用没有对应客户端身份，不在本轮覆盖范围内。",
        },
    ]

    # 环境前置状态比较
    reference = describe_arm("old_a1", arm_dir)
    comparisons_out = []
    for label, path in comparisons:
        other = describe_arm(label, Path(path))
        comparisons_out.append({
            "label": label,
            "summary": other,
            "classification": classify_preconditions(reference, other),
        })

    after = {name: sha256_file(path) for name, path in paths.items() if path.is_file()}

    refusal_events = [{
        "trace_index": item["trace_index"],
        "start_rel": item["start_rel"],
        "terminal_rel": item["terminal_rel"],
        "duration_ms": item["duration_ms"],
        "error_class": item["error_class"],
    } for item in failures]

    # 机制判断上下文
    listening_snapshot = None
    for snapshot in runtime["tcp_snapshots"]:
        if refusal_window and refusal_window[0] <= snapshot["rel"] <= refusal_window[1]:
            listening_snapshot = snapshot
            break
    if listening_snapshot is None:
        listening_snapshot = {"rel": None, "gateway_local_states": {}}
    listening_count = (listening_snapshot.get("gateway_local_states") or {}).get("LISTENING")
    same_port_counts = {}
    same_port_seconds = []
    if refusal_window:
        target_seconds = {int(refusal_window[0]), int(refusal_window[1])}
        for entry in event_group["seconds"]:
            if entry["second"] in target_seconds:
                same_port_counts[str(entry["second"])] = entry["terminal_complete_success"]
                same_port_seconds.append(entry["second"])
    accept_proxy = decomposition["accept_minus_dial_sample_s"]["signed_distribution_s"]
    cpu_summary = runtime["cpu_rate_cores"]
    mechanism_context = {
        "listening_snapshot": {
            "rel": listening_snapshot.get("rel"),
            "listening": listening_count,
            "note": f"{listening_snapshot.get('rel')} 秒这一次取样看见网关端口 LISTENING={listening_count}",
        },
        "same_port_success_counts": {
            "seconds": sorted(set(same_port_seconds)),
            "counts": same_port_counts,
        },
        "stage_coverage": {
            "stage_queue_wait_ms": decomposition["stage_queue_wait_ms"],
            "gateway_queue_wait_ms": decomposition["gateway_queue_wait_ms"],
            "accept_to_active_ns": decomposition["accept_to_active_ns"],
            "active_to_handler_ns": decomposition["active_to_handler_ns"],
            "accept_call_duration_ns": decomposition["accept_call_duration_ns"],
        },
        "residual": decomposition["same_request_decomposition_residual_ms"],
        "accept_proxy": {
            "max": accept_proxy.get("max"),
            "p50": accept_proxy.get("p50"),
            "coverage": decomposition["accept_minus_dial_sample_s"]["coverage"],
            "negative": accept_proxy.get("negative"),
        },
        "cpu": {
            "missing_count": len(runtime["cpu_missing_samples"]),
            "missing_rels": [round(item["rel"], 3) for item in runtime["cpu_missing_samples"]],
            "p50": cpu_summary.get("p50"),
            "max": cpu_summary.get("max"),
        },
        "overlap": {
            "refusal_window": refusal_window,
            "long_write_window": [round(min(w["write_rel"] for w in long_waits), 9),
                                  round(max(w["write_rel"] for w in long_waits), 9)],
            "long_first_byte_window": [round(min(w["first_byte_rel"] for w in long_waits), 9),
                                       round(max(w["first_byte_rel"] for w in long_waits), 9)],
            "note": "两类现象的时间区间存在重合",
        },
        "client_conn_wait_max_ms": decomposition["client_conn_wait_ms"].get("max"),
        "client_conn_wait_coverage": decomposition["client_conn_wait_ms"].get("n"),
    }
    mechanism_assessment = build_mechanism_assessment(mechanism_context)

    previous_result_block = None
    if previous_result is not None and previous_result.is_file():
        previous_result_block = {
            "path": str(previous_result),
            "sha256": sha256_file(previous_result),
            "bytes": previous_result.stat().st_size,
            "method": SUPERSEDED_METHOD_VERSION,
            "note": "上一版（v1）机器可读结果，**保留不改**；v2 是同一旧输入的新分析，不是新实验。",
        }

    result = {
        "method": {
            "name": METHOD_VERSION,
            "supersedes": SUPERSEDED_METHOD_VERSION,
            "change_kind": "相同旧输入的**新分析**（方法修正），**不是新实验**；不启动服务、不跑负载、不改旧证据",
            "kind": "只读既有证据的时间线归因复核；不启动服务、不跑负载、不改旧证据",
            "analyzer_sha256": sha256_file(Path(__file__).resolve()),
            "origin": "正式轮 CSV 最早的 started_at",
            "primary_window_seconds": list(PRIMARY_WINDOW),
            "context_window_seconds": list(CONTEXT_WINDOW),
            "long_wait_criterion": "写完→首字节≥10000ms 且 客户端TTFT−handlerTTFT≥1000ms（旧实验已冻结口径）",
            "timestamp_parsing": "RFC3339 小数按整数纳秒解析；秒桶为半开区间 [k, k+1)",
            "success_criterion": "完整成功 = status_code=200 且 response_complete=true；"
                                 "HTTP 错误、200 但流不完整、传输失败、未知分别登记",
            "v2_changes": [
                "逐秒统计拆成 request_start_group（按发起时间）与 event_time_group（按事件发生时间）。",
                "完整成功不再只看 status_code != 0，区分 HTTP 错误与 200 但流不完整。",
                "缺失 / 零 / 非零分离：不再有 or 0 的补零写法；阶段字段给出覆盖账。",
                "Accept 观测覆盖范围显式限定为『可配对的连接首请求 Accept 返回记录』。",
                "两个 Accept 代理量分开命名与说明；残差改名并登记限制。",
                "机制判断改用四档措辞。",
            ],
            "frozen_before_computation": True,
        },
        "origin": {
            "started_at": min((row["started_at"] for row in formal), key=parse_rfc3339_ns),
            "unix_ns": origin,
        },
        "time_field_contracts": [
            {"field": "CSV started_at", "source": "M14 loadgen 客户端", "semantics": "请求开始执行的墙钟时刻",
             "clock": "跨进程墙钟", "caveat": "与单调耗时相加得到终态，隐含窗口内墙钟未跳变。"},
            {"field": "CSV total_elapsed_ns", "source": "M14 loadgen 客户端", "semantics": "请求开始到终态的单调耗时",
             "clock": "同进程单调", "caveat": "与墙钟起点相加是派生的墙钟终态。"},
            {"field": "CSV request_written_elapsed_ns / first_response_byte_elapsed_ns",
             "source": "M14 loadgen 客户端", "semantics": "请求写完 / 收到首字节的单调耗时", "clock": "同进程单调",
             "caveat": "需要与 observed 标志和事件计数同时为真才算有效；多次事件或计数异常单独登记，不取一个冒充唯一事件。"},
            {"field": "CSV response_complete", "source": "M14 loadgen 客户端",
             "semantics": "响应读取/终止完整性（流式要求完整读取、恰好一个 DONE 等）", "clock": "判定量",
             "caveat": "不保证答案正确；用于区分『200 但流不完整』。"},
            {"field": "CSV connection_established_unix_ns", "source": "M14 loadgen 客户端",
             "semantics": "客户端 Dial 成功返回后的墙钟取样时刻，挂在**连接对象**上；连接被复用时取该连接自己的建连时刻",
             "clock": "跨进程墙钟", "caveat": "不能当作连接进入内核 accept 队列的时刻；网关侧只在连接首个请求上写 Accept 字段，配对是连接级的。"},
            {"field": "gateway_accept_return_unix_ns", "source": "M11 网关", "semantics": "Accept() 返回时的墙钟取样时刻",
             "clock": "跨进程墙钟", "caveat": "与客户端 Dial 时刻相减只是有符号的跨进程墙钟代理，不是内核队列驻留时间。"},
            {"field": "gateway_accept_wait_ns / gateway_accept_gap_ns", "source": "M11 网关",
             "semantics": "Accept 调用历时 / 相邻两次 Accept 返回取样时刻的间隔", "clock": "同进程单调",
             "caveat": "单凭它无法区分「应用繁忙」与「内核队列积压」；真实零值与缺失分开登记。"},
            {"field": "gateway_accept_to_active_ns / gateway_accept_return_to_active_ns / gateway_active_to_handler_ns",
             "source": "M11 网关",
             "semantics": "Accept 返回→连接 active / active→进入 handler 的间隔", "clock": "同进程单调",
             "caveat": "不含连接 goroutine 的启动或调度等待（该等待在当前打点下未测）。"},
            {"field": "gateway.log ingress_ms", "source": "M11 网关（客户端 ready 时间戳 + 网关 handler 起点）",
             "semantics": "客户端 ready 时刻 → 网关 handler 开始的跨进程墙钟差", "clock": "跨进程墙钟",
             "caveat": "依赖客户端墙钟时间戳；与墙钟代理量**不构成独立证明**；M11 契约明确它不作为拆账的因果证据。"},
            {"field": "gateway.log stage_queue_wait_ms / stage_prefill_ms", "source": "上游响应头 X-Mock-Stage-Timing（M13 Mock 回传）",
             "semantics": "**后端**阶段排队 / prefill 毫秒", "clock": "后端自报",
             "caveat": "不是网关排队；真实上游没有这个字段。"},
            {"field": "gateway.log queue_wait_ms", "source": "M11 网关",
             "semantics": "本次在网关队列里的总等待时长", "clock": "网关本地单调",
             "caveat": "本轮访问日志没有该字段 ⇒ 网关排队无直接观测。"},
            {"field": "gateway.log ts", "source": "internal/accesslog", "semantics": "访问日志**写出**时刻（请求完成后）",
             "clock": "跨进程墙钟", "caveat": "不是请求进入时刻；handler 进入只能用 ts−duration_ms 近似。"},
            {"field": "gateway.log duration_ms", "source": "M11 网关", "semantics": "handler 进入→写日志前的毫秒耗时",
             "clock": "同进程单调", "caveat": "截断到毫秒。"},
            {"field": "runtime-samples unix", "source": "M16 runner", "semantics": "采样时刻", "clock": "跨进程墙钟",
             "caveat": "采样间隔不均匀（存在空洞），差分必须用真实时间差。"},
            {"field": "runtime-samples process_cpu_seconds_total", "source": "网关 /metrics",
             "semantics": "网关进程累计 CPU 秒", "clock": "单调累计量",
             "caveat": "抓取失败即缺测，不用 0 代替；与 /metrics 可达性同源，不是两份独立证据。"},
            {"field": "runtime-samples gateway_receiver_cpu_seconds", "source": "M16 runner",
             "semantics": "压测端日志接收线程 CPU", "clock": "单调累计量", "caveat": "**不是**网关进程 CPU。"},
            {"field": "runtime-samples tcp.system_states", "source": "系统 netstat", "semantics": "系统总量 TCP 状态计数",
             "clock": "瞬时快照", "caveat": "所有进程/端口合计；5 秒级间隔不能证明秒级窗口内无瞬时变化。"},
            {"field": "load-samples t / nodes[].inflight", "source": "Mock /status", "semantics": "节点在途与排队采样",
             "clock": "跨进程墙钟", "caveat": "缺字段的采样原样留空，不补零。"},
        ],
        "client": {
            "outcome_classification": {
                "definitions": {
                    "complete_success": "status_code=200 且 response_complete=true",
                    "transport_failure": "status_code=0（没有拿到 HTTP 响应）",
                    "http_error": "status_code 非 0 且非 200（4xx/5xx 等）",
                    "incomplete_stream": "status_code=200 但 response_complete=false",
                    "unknown": "status_code 缺失，或完整性标记缺失/不可判定",
                },
                "counts": event_group["outcome_counts"],
                "note": "分类互斥且穷尽；成功口径不比旧口径更松。",
                "refusals_section_scope": "client.refusals 段只统计传输失败（status_code=0）；"
                                          "HTTP 错误与 200 但流不完整计入本段与 event_time_group。",
            },
            "request_start_group": start_group,
            "event_time_group": event_group,
            "conservation_checks": conservation,
            "refusals": {
                "count": len(failures),
                "terminal_rel_range_seconds": refusal_window,
                "duration_ms_range": quantile_summary([item["duration_ms"] for item in failures
                                                     if item["duration_ms"] is not None]),
                "events": refusal_events,
            },
            "long_waits": {
                "count": len(long_waits),
                "write_rel_range_seconds": [round(min(w["write_rel"] for w in long_waits), 9),
                                            round(max(w["write_rel"] for w in long_waits), 9)],
                "first_byte_rel_range_seconds": [round(min(w["first_byte_rel"] for w in long_waits), 9),
                                                 round(max(w["first_byte_rel"] for w in long_waits), 9)],
                "write_to_first_byte_ms": quantile_summary([w["write_to_first_byte_ms"] for w in long_waits]),
            },
        },
        "gateway": {
            "accept_timeline": accept_timeline,
            "long_wait_decomposition": decomposition,
        },
        "runtime": runtime,
        "nodes": nodes,
        "mechanism_assessment": mechanism_assessment,
        "cross_check": cross_check,
        "anomaly_windows": {
            "refusal_terminal_window_seconds": refusal_window,
            "tcp_snapshots_inside_refusal_window": tcp_in_refusal_window,
            "long_wait_write_window_seconds": [round(min(w["write_rel"] for w in long_waits), 9),
                                               round(max(w["write_rel"] for w in long_waits), 9)],
            "long_wait_first_byte_window_seconds": [round(min(w["first_byte_rel"] for w in long_waits), 9),
                                                    round(max(w["first_byte_rel"] for w in long_waits), 9)],
        },
        "missing_measurements": missing,
        "environment_preconditions": {
            "reference": reference,
            "comparisons": comparisons_out,
        },
        "protected_inputs": {
            "sha256_before": before,
            "sha256_after": after,
            "unchanged": before == after,
        },
        "previous_result": previous_result_block,
        "limits": [
            "两条时间轴必须分开读：request_start_group 是『该秒发起请求的最终结果』，"
            "event_time_group 是『该秒实际发生的事件』；不同轴之间不做每秒派发数=终态数的比较。",
            "Accept 观测只覆盖『可与正式业务请求配对的连接首请求 Accept 返回记录』；"
            "零计数不能推出监听器停止、accept goroutine 停顿或内核没有接受连接。",
            "Dial→Accept 是跨进程墙钟代理，不是内核 accept 队列驻留时间的直接测量；没有时钟校准。",
            "Accept 返回墙钟−请求起始 与 Accept 返回墙钟−Dial 取样 是两个不同的量，不能互相替代。",
            "同请求分解残差是『按当前端点定义计算』的量，不能无条件解释为精确的客户端读响应耗时。",
            "网关 CPU 与 /metrics 可达性同源；缺测不等于 0，也不等于 CPU 耗尽。",
            "stage_queue_wait_ms 是后端（Mock）排队，网关自身排队本轮无直接观测。",
            "时间重合只是关联；长等待区间较宽，不能把重合计数当作统计显著性或因果证据。",
            "网关日志 ts 是写出时刻；handler 进入时刻只有 ts−duration_ms 这一近似值。",
            "没有异常同期 trace，不能据本材料断言 goroutine 调度机制。",
            "5 秒级 TCP 快照不能证明 1.735 秒拒绝窗口内没有瞬时变化。",
            "不能用整轮分位数代替异常窗口内的观测；本文件的逐秒序列才是同期对齐依据。",
        ],
    }
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="旧 A1 只读时间线归因复核（v2 方法修正）")
    parser.add_argument("--arm", required=True, type=Path, help="旧 A1 轮目录（含 measured/ 与 gateway.log）")
    parser.add_argument("--artifact-root", type=Path, default=None,
                        help="独立复核产物根目录（含 gateway-a1-timeline-review-20261030.json）")
    parser.add_argument("--previous-result", type=Path, default=None,
                        help="上一版（v1）机器可读结果路径；只读取并登记哈希，不覆盖")
    parser.add_argument("--compare", action="append", default=[],
                        metavar="LABEL=DIR", help="用于环境前置状态比较的其它轮目录，可重复")
    parser.add_argument("--out", required=True, type=Path, help="结果 JSON 输出路径（必须是新文件）")
    args = parser.parse_args()

    arm = args.arm.resolve(strict=True)
    out = args.out.resolve()
    if out.exists():
        raise SystemExit("输出文件已存在；本工具拒绝覆盖既有结果。")
    comparisons = []
    for item in args.compare:
        if "=" not in item:
            raise SystemExit(f"--compare 需要 LABEL=DIR 形式：{item!r}")
        label, _, path = item.partition("=")
        comparisons.append((label, Path(path)))

    previous = args.previous_result.resolve() if args.previous_result else None
    result = build_result(arm, args.artifact_root.resolve() if args.artifact_root else None,
                          comparisons, previous)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    print(json.dumps({
        "out": str(out),
        "method": result["method"]["name"],
        "supersedes": result["method"]["supersedes"],
        "formal_requests": result["cross_check"]["formal_requests"],
        "connection_refusals": result["cross_check"]["connection_refusals_computed"],
        "confirmed_long_waits": result["cross_check"]["confirmed_long_waits_computed"],
        "id_set_matches_saved_arm_analysis": result["cross_check"]["id_set_matches_saved_arm_analysis"],
        "protected_inputs_unchanged": result["protected_inputs"]["unchanged"],
        "conservation": result["client"]["conservation_checks"],
        "accept_to_active_ns": result["gateway"]["long_wait_decomposition"]["accept_to_active_ns"],
        "active_to_handler_ns": result["gateway"]["long_wait_decomposition"]["active_to_handler_ns"],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
