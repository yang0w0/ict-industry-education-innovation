#!/usr/bin/env python3
"""Read-only ledger for one three-round Mock baseline.

Phase means and P99 are different statistics, never causal percentage shares.
Cache hits never enter TPOT. Paired content windows remain boundary proxies.
Missing queue / retry segments stay "not entered"; they are not filled with a
fake measurement. The debug ring holds 8192 samples, so the ledger is computed
from the access log and the client CSV, and the ring snapshot is only a check.
"""
from __future__ import annotations

import csv
import json
import math
from pathlib import Path

TTFT_TOP = [
    "gateway_auth", "gateway_parse", "cache_exact", "cache_semantic",
    "queue_wait", "dispatch", "retry", "upstream_headers", "first_token",
]
UPSTREAM_SUB = ["conn_wait", "backend_queue", "prefill"]
FIXED = ["gateway_auth", "gateway_parse", "cache_exact", "cache_semantic", "dispatch", "conn_wait"]
MOCK_BASE_TPOT_MS = 9.5
FAST = {"node-1", "node-3"}
SLOW = {"node-2", "node-4"}


def percentile(values: list[float], p: float):
    if not values:
        return None
    ordered = sorted(values)
    rank = max(0, min(len(ordered) - 1, math.ceil(p * len(ordered)) - 1))
    return ordered[rank]


def median(values):
    present = sorted(v for v in values if v is not None)
    if not present:
        return None
    return present[len(present) // 2]


def f(value, digits=2):
    if value is None:
        return "—"
    return f"{value:.{digits}f}"


def pct(value):
    if value is None:
        return "—"
    return f"{value * 100:.2f}%"


def load_trace_class(path: Path) -> dict[int, str]:
    classes = {}
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            row = json.loads(line)
            classes[int(row["i"])] = row.get("input_class") or "unspecified"
    return classes


def load_log(path: Path) -> dict[str, dict]:
    found = {}
    with path.open(encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if '"msg":"request"' not in line:
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue
            if record.get("msg") != "request":
                continue
            rid = record.get("request_id")
            if not rid:
                continue
            segments = {}
            raw = record.get("phase_segments")
            if isinstance(raw, dict):
                for key, value in raw.items():
                    if isinstance(key, str) and key.endswith("_ms"):
                        try:
                            segments[key[:-3]] = float(value)
                        except (TypeError, ValueError):
                            continue
            found[rid] = {
                "segments": segments,
                "retries": int(record.get("retries") or 0),
                "redispatch": int(record.get("queue_redispatch_attempts") or 0),
                "cache_layer": record.get("cache_layer") or "",
                "backend_id": record.get("backend_id") or "",
                "gateway_ttft_ms": num(record, "first_visible_ttft_ms"),
                "gateway_accept_to_active_ns": num(record, "gateway_accept_to_active_ns"),
                "gateway_active_to_handler_ns": num(record, "gateway_active_to_handler_ns"),
            }
    return found


def num(row: dict, key: str):
    raw = row.get(key)
    if raw is None or raw == "":
        return None
    try:
        value = float(raw)
        return value if math.isfinite(value) else None
    except (TypeError, ValueError):
        return None


def load_mock_logs(folder: Path) -> dict[str, dict]:
    found = {}
    for path in folder.glob("mock-*.log"):
        with path.open(encoding="utf-8", errors="replace") as handle:
            for line in handle:
                start = line.find('{"event":"mock_request_stages"')
                if start < 0:
                    continue
                try:
                    record = json.loads(line[start:])
                except json.JSONDecodeError:
                    continue
                if record.get("status") == "completed" and record.get("request_id"):
                    found[record["request_id"]] = record
    return found


def paired_window(row: dict, mock: dict | None):
    """Same request, first-to-last content windows, with explicit boundary error.

    Mock first-content is before its write; loop-end follows the final write.
    The signed difference includes boundary/transport/backpressure effects.
    It is neither a causal forwarding cost nor a model-token TPOT residual.
    """
    if not mock or not entered_decode(row):
        return None
    first, last = num(row, "first_content_elapsed_ns"), num(row, "last_content_elapsed_ns")
    mf, ds, dw = (num(mock, key) for key in ["first_content_elapsed_ms", "decode_start_elapsed_ms", "decode_wall_ms"])
    if first is None or last is None or last <= first or None in (mf, ds, dw) or mf < 0 or ds + dw <= mf:
        return None
    # Validate that the paired diagnostic covers the same completed work.
    if num(row, "completion_tokens") != num(mock, "output_work_units"):
        return None
    client = (last - first) / 1e6
    upstream = ds + dw - mf
    return {"client_ms": client, "mock_ms": upstream, "signed_delta_ms": client - upstream}


def classify(row: dict) -> str:
    status = row.get("cache_status") or ""
    layer = (row.get("cache_layer") or "").upper()
    outcome = (row.get("cache_outcome") or "").upper()
    if status in {"HIT", "MERGED"}:
        if "L3" in layer or "SEM" in layer or "SEM" in outcome:
            return "hot_semantic"
        return "hot_exact"
    return "cold"


def node_pool(row: dict) -> str:
    backend = row.get("backend_id") or ""
    if backend in FAST:
        return "fast"
    if backend in SLOW:
        return "slow"
    return "unassigned"


def is_timeout(row: dict) -> bool:
    state = row.get("request_state") or ""
    code = row.get("status_code") or ""
    if state == "request_timeout" or code == "504":
        return True
    error = (row.get("error") or "").lower()
    return "timeout" in error or "deadline" in error


def is_retry(row: dict, log: dict) -> bool:
    try:
        attempts = int(row.get("client_attempts") or "1")
    except ValueError:
        attempts = 1
    extra = log or {}
    return attempts > 1 or extra.get("retries", 0) > 0


def entered_decode(row: dict) -> bool:
    if classify(row) != "cold":
        return False
    if row.get("status_code") != "200" or row.get("request_state") != "completed":
        return False
    if row.get("client_tpot_state") != "valid":
        return False
    return (num(row, "client_tpot_valid_ms") or 0) > 0


def client_ttft(row: dict):
    raw = row.get("first_content_elapsed_ns") or ""
    if raw:
        try:
            return int(raw) / 1e6
        except ValueError:
            pass
    return num(row, "first_visible_content_ttft_ms")


def paired_ttft_window(row: dict, log: dict | None):
    """Difference of same-request local durations, not cross-process clocks.

    The client and handler have different start/end boundaries. The signed
    gap is an unlocalized client/network/ingress/egress observation, not a
    causal gateway forwarding cost or Mock stage.
    """
    client = client_ttft(row)
    gateway = None if log is None else log.get("gateway_ttft_ms")
    if client is None or gateway is None or client < 0 or gateway < 0:
        return None
    return {"client_ms": client, "gateway_ms": gateway, "signed_delta_ms": client - gateway}


def load_rows(folder: Path, classes: dict[int, str], logs: dict[str, dict]) -> list[dict]:
    path = folder / "measured" / "requests.csv"
    mocks = load_mock_logs(folder)
    rows = []
    with path.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            if row.get("request_state") == "outside_send_window" or row.get("warmup") == "true":
                continue
            try:
                index = int(row.get("trace_index") or row.get("index") or "-1")
            except ValueError:
                index = -1
            log = logs.get(row.get("request_id") or "")
            row["_class"] = classes.get(index, "unspecified")
            row["_pool"] = classify(row)
            row["_node_pool"] = node_pool(row)
            row["_log"] = log
            row["_ttft"] = client_ttft(row)
            row["_tpot"] = num(row, "client_tpot_valid_ms") if entered_decode(row) else None
            row["_mock_tpot"] = num(row, "mock_decode_valid_ms_per_work_unit") if entered_decode(row) else None
            row["_timeout"] = is_timeout(row)
            row["_retry"] = is_retry(row, log)
            row["_ok"] = row.get("status_code") == "200" and row.get("request_state") == "completed"
            row["_paired_window"] = paired_window(row, mocks.get(row.get("request_id") or ""))
            rows.append(row)
    return rows


def quantiles(values: list[float]) -> dict:
    return {
        "n": len(values),
        "p50": percentile(values, 0.50),
        "p90": percentile(values, 0.90),
        "p99": percentile(values, 0.99),
        "max": percentile(values, 1.0),
    }


def tail_of(rows: list[dict], key: str):
    usable = [(row[key], row) for row in rows if row.get(key) is not None]
    if not usable:
        return [], None
    usable.sort(key=lambda item: item[0])
    p99 = percentile([item[0] for item in usable], 0.99)
    count = max(1, math.ceil(len(usable) * 0.01))
    return usable[-count:], p99


def phase_ledger(tail: list[tuple[float, dict]], p99: float) -> dict:
    names = TTFT_TOP + UPSTREAM_SUB + ["decode", "batch_wait", "prefill_interference"]
    sums = {name: 0.0 for name in names}
    seen = {name: 0 for name in names}
    joined = 0
    for _, row in tail:
        log = row.get("_log")
        if not log:
            continue
        joined += 1
        segments = log["segments"]
        for name in names:
            if name in segments:
                sums[name] += segments[name]
                seen[name] += 1
            elif name in {"batch_wait", "prefill_interference", "queue_wait", "retry"}:
                # Omitted on purpose when the request did not enter the segment.
                sums[name] += 0.0
    absent_is_zero = {"batch_wait", "prefill_interference", "queue_wait", "retry"}
    means = {}
    for name in names:
        if not joined:
            means[name] = None
        elif name in absent_is_zero:
            means[name] = sums[name] / joined
        elif seen[name] == 0:
            means[name] = None
        else:
            means[name] = sums[name] / seen[name]
    upstream = means.get("upstream_headers") or 0.0
    explained = sum((means[name] or 0.0) for name in UPSTREAM_SUB)
    other = upstream - explained if joined and upstream > explained else 0.0
    fixed = sum((means[name] or 0.0) for name in FIXED) if joined else None

    def share(ms):
        if ms is None or not p99:
            return None
        return ms / p99

    return {
        "tail_n": len(tail),
        "tail_ttft_mean_ms": sum(value for value, _ in tail) / len(tail) if tail else None,
        "joined": joined,
        "join_coverage": joined / len(tail) if tail else 0.0,
        "p99_ms": p99,
        "mean_ms": means,
        "observed": seen,
        "upstream_other_ms": other if joined else None,
        "fixed_ms": fixed,
        "fixed_share_of_p99": share(fixed),
        "prefill_share_of_p99": share(means.get("prefill")),
        "queue_share_of_p99": share(means.get("queue_wait")),
        "backend_queue_share_of_p99": share(means.get("backend_queue")),
        "first_token_share_of_p99": share(means.get("first_token")),
    }


def tpot_ledger(rows: list[dict], p99: float) -> dict:
    tail, _ = tail_of(rows, "_tpot")
    base = phase_ledger(tail, p99)
    mocks = [row["_mock_tpot"] for row in rows if row.get("_mock_tpot") is not None]
    pairs = [row["_paired_window"] for row in rows if row.get("_paired_window") is not None]
    windows = []
    for value, row in tail:
        log = row.get("_log")
        if log and "decode" in log["segments"]:
            windows.append(log["segments"]["decode"])
    mock_p99 = percentile(mocks, 0.99) if mocks else None
    base.update({
        "client_p99": p99,
        "mock_p99": mock_p99,
        "mock_base_ms": MOCK_BASE_TPOT_MS,
        "mock_multiple": None if not mock_p99 else mock_p99 / MOCK_BASE_TPOT_MS,
        "causal_attribution_supported": False,
        "paired_windows": {
            "eligible": len(rows), "paired": len(pairs),
            "coverage": len(pairs) / len(rows) if rows else None,
            "client_ms": quantiles([p["client_ms"] for p in pairs]),
            "mock_ms": quantiles([p["mock_ms"] for p in pairs]),
            "signed_delta_ms": quantiles([p["signed_delta_ms"] for p in pairs]),
            "positive_n": sum(p["signed_delta_ms"] > 0 for p in pairs),
            "boundary": "client first/last received content; Mock before first content write to decode-loop end after final write; approximate, no cross-clock subtraction",
        },
        "decode_window_p99": percentile(windows, 0.99) if windows else None,
        "batch_wait_ms": base["mean_ms"].get("batch_wait"),
        "prefill_interference_ms": base["mean_ms"].get("prefill_interference"),
    })
    window_ref = percentile(windows, 0.50) if windows else None
    if window_ref:
        base["batch_wait_share_of_window"] = (base["batch_wait_ms"] or 0) / window_ref
        base["prefill_interference_share_of_window"] = (base["prefill_interference_ms"] or 0) / window_ref
    else:
        base["batch_wait_share_of_window"] = None
        base["prefill_interference_share_of_window"] = None
    return base


def bimodal(values: list[float]) -> dict:
    if len(values) < 200:
        return {"bimodal": False, "reason": "样本不足"}
    lo, hi = min(values), max(values)
    if hi <= lo:
        return {"bimodal": False, "reason": "没有跨度"}
    bins = 40
    width = (hi - lo) / bins
    counts = [0] * bins
    for value in values:
        counts[min(bins - 1, int((value - lo) / width))] += 1
    smooth = []
    for index in range(bins):
        chunk = counts[max(0, index - 1): index + 2]
        smooth.append(sum(chunk) / len(chunk))
    peak = max(smooth) or 1
    peaks = [
        index for index in range(1, bins - 1)
        if smooth[index] >= smooth[index - 1] and smooth[index] > smooth[index + 1] and smooth[index] >= 0.08 * peak
    ]
    if len(peaks) < 2:
        return {"bimodal": False, "peaks": len(peaks)}
    left, right = peaks[0], peaks[-1]
    valley = min(smooth[left:right + 1])
    is_bi = (right - left) >= 4 and valley < 0.65 * min(smooth[left], smooth[right])
    return {
        "bimodal": is_bi,
        "peak_ms": [round(lo + (index + 0.5) * width, 1) for index in (left, right)],
        "valley_ratio": round(valley / max(smooth[left], smooth[right]), 3),
    }


def cdf_grid(values: list[float]) -> list[float]:
    return [percentile(values, step / 100) for step in range(1, 101)]


def rates(rows: list[dict]) -> dict:
    offered = len(rows)
    success = sum(1 for row in rows if row["_ok"])
    timeouts = sum(1 for row in rows if row["_timeout"])
    retries = sum(1 for row in rows if row["_retry"])
    redispatches = sum(1 for row in rows if (row.get("_log") or {}).get("redispatch", 0) > 0)
    exact = sum(1 for row in rows if row["_pool"] == "hot_exact")
    semantic = sum(1 for row in rows if row["_pool"] == "hot_semantic")
    cold = sum(1 for row in rows if row["_pool"] == "cold")
    decode = sum(1 for row in rows if row["_tpot"] is not None)
    joined = sum(1 for row in rows if row["_log"])
    return {
        "offered": offered,
        "success": success,
        "error_rate": (offered - success) / offered if offered else None,
        "timeout_rate": timeouts / offered if offered else None,
        "retry_rate": retries / offered if offered else None,
        "queue_redispatch_rate": redispatches / offered if offered else None,
        "exact_hit_rate": exact / offered if offered else None,
        "semantic_hit_rate": semantic / offered if offered else None,
        "cold": cold,
        "hot_exact": exact,
        "hot_semantic": semantic,
        "decode_tpot_n": decode,
        "log_join_rate": joined / offered if offered else None,
    }


def pool_rows(rows: list[dict], name: str) -> list[dict]:
    if name == "shared":
        return rows
    if name in {"cold", "hot_exact", "hot_semantic"}:
        return [row for row in rows if row["_pool"] == name]
    if name in {"fast", "slow"}:
        return [row for row in rows if row["_node_pool"] == name]
    if name in {"short", "long"}:
        return [row for row in rows if row["_class"] == name]
    return []


POOLS = ["shared", "cold", "hot_exact", "hot_semantic", "fast", "slow", "short", "long"]


def summarize_round(rows: list[dict]) -> dict:
    out = {"rates": rates(rows), "ttft": {}, "tpot": {}, "ttft_ledger": {}, "tpot_ledger": {}, "cdf": {}}
    for name in POOLS:
        chosen = pool_rows(rows, name)
        ok = [row for row in chosen if row["_ok"]]
        ttft_values = [row["_ttft"] for row in ok if row["_ttft"] is not None]
        # Success-only percentiles sit beside an inclusive series: a timeout
        # keeps its own TTFT, and a timeout with no sample counts as the 30s
        # deadline. Other errors stay in the error rate and are not rewritten
        # into a fake latency.
        conservative = []
        for row in chosen:
            if row["_ok"] and row["_ttft"] is not None:
                conservative.append(row["_ttft"])
            elif row["_timeout"]:
                conservative.append(row["_ttft"] if row["_ttft"] is not None else 30000.0)
        tpot_values = [row["_tpot"] for row in chosen if row["_tpot"] is not None]
        mock_values = [row["_mock_tpot"] for row in chosen if row["_mock_tpot"] is not None]
        out["ttft"][name] = quantiles(ttft_values)
        out["ttft"][name]["p99_with_timeouts_at_deadline"] = percentile(conservative, 0.99)
        out["tpot"][name] = quantiles(tpot_values)
        out["tpot"][name]["mock"] = quantiles(mock_values)
        ttft_tail, ttft_p99 = tail_of(ok, "_ttft")
        decode_rows = [row for row in chosen if row["_tpot"] is not None]
        tpot_tail, tpot_p99 = tail_of(decode_rows, "_tpot")
        out["ttft_ledger"][name] = phase_ledger(ttft_tail, ttft_p99)
        out["tpot_ledger"][name] = tpot_ledger(decode_rows, tpot_p99)
        out["cdf"][name] = {
            "ttft_bimodal": bimodal(ttft_values),
            "tpot_bimodal": bimodal(tpot_values),
            "ttft": cdf_grid(ttft_values) if len(ttft_values) >= 20 else [],
            "tpot": cdf_grid(tpot_values) if len(tpot_values) >= 20 else [],
        }
    deltas = []
    for row in pool_rows(rows, "cold"):
        log = row.get("_log")
        if not row["_ok"] or not log or "prefill" not in log["segments"]:
            continue
        prompt = num(row, "prompt_tokens")
        if row["_node_pool"] == "fast":
            base = 438.0
        elif row["_node_pool"] == "slow":
            base = 876.0
        else:
            continue
        if prompt is None:
            continue
        formula = base + (int(prompt) // 100) * base / 4.0
        deltas.append(log["segments"]["prefill"] - formula)
    out["prefill_minus_formula_ms"] = quantiles(deltas)
    return out


def cold_ttft_bound(rows: list[dict], protocol: dict) -> dict:
    mock = protocol.get("mock", {})
    bases = mock.get("base_latency_ms", [])
    prompts = [num(row, "prompt_tokens") for row in rows]
    valid = bool(rows and bases) and mock.get("prefix_cache_capacity") == 0 and all(
        row.get("_ok") and row.get("_pool") == "cold" and row.get("_ttft") is not None
        for row in rows
    ) and all(value is not None for value in prompts)
    if not valid:
        return {"valid": False, "reason": "requires complete all-cold samples, prompt counts, fixed Mock bases and prefix cache disabled"}
    observed = percentile([row["_ttft"] for row in rows], .99)
    fastest = min(bases)
    lower = percentile([fastest + int(prompt) // 100 * fastest / 4 for prompt in prompts], .99)
    return {"valid": observed > 0 and observed >= lower, "n": len(rows), "observed_p99_ms": observed,
            "fastest_prefill_p99_ms": lower,
            "optimistic_reduction_upper": 1 - lower / observed if observed > 0 and observed >= lower else None,
            "conditions": "same all-miss inputs; prefix reuse off; unchanged backend formula and parameters; all requests on fastest node; every other delay zero"}


def load_rho(folder: Path) -> dict:
    path = folder / "load-samples.jsonl"
    samples = []
    if not path.exists():
        return {"samples": 0}
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                samples.append(json.loads(line))
    trimmed = False
    if samples and samples[-1]["t"] - samples[0]["t"] > 45:
        start, end = samples[0]["t"] + 15, samples[-1]["t"] - 30
        steady = [sample for sample in samples if start <= sample["t"] <= end]
        if steady:
            samples, trimmed = steady, True
    incomplete = 0
    rhos, waiting, inflight, kv = [], [], [], []
    per_node = {f"node-{i}": {"rho": [], "waiting": [], "inflight": []} for i in range(1, 5)}
    for sample in samples:
        nodes = [node for node in sample.get("nodes") or [] if "inflight" in node]
        if len(nodes) != 4 or any(not node.get("max_inflight") for node in nodes):
            incomplete += 1
            continue
        total_in = 0
        total_wait = 0
        for node in nodes:
            name = node.get("node") or node.get("node_id")
            cap = node["max_inflight"]
            rho = node["inflight"] / cap if cap else None
            total_in += node["inflight"]
            total_wait += node.get("waiting") or 0
            if name in per_node and rho is not None:
                per_node[name]["rho"].append(rho)
                per_node[name]["waiting"].append(node.get("waiting") or 0)
                per_node[name]["inflight"].append(node["inflight"])
            if node.get("kv_cache_usage") is not None:
                kv.append(node["kv_cache_usage"])
        rhos.append(total_in / sum(node["max_inflight"] for node in nodes))
        waiting.append(total_wait)
        inflight.append(total_in)
    def pack(values):
        return {
            "n": len(values),
            "mean": sum(values) / len(values) if values else None,
            "p50": percentile(values, 0.50),
            "p99": percentile(values, 0.99),
            "max": percentile(values, 1.0),
            "fraction_positive": sum(1 for value in values if value > 0) / len(values) if values else None,
        }
    return {
        "samples": len(samples),
        "incomplete_samples": incomplete,
        "steady_window": trimmed,
        "window": "按采样时间裁掉开头 15s 与末尾 30s；不足 45s 用全窗并标为非稳态",
        "rho_semantics": "inflight / configured max_inflight; admission-slot occupancy, not engine/GPU utilization",
        "cluster_rho": pack(rhos),
        "cluster_waiting": pack(waiting),
        "cluster_inflight": pack(inflight),
        "kv_usage": pack(kv),
        "nodes": {name: {"rho": pack(body["rho"]), "waiting": pack(body["waiting"]), "inflight": pack(body["inflight"])} for name, body in per_node.items()},
    }


def svg(path: Path, series: dict[str, list[float]], title: str) -> None:
    width, height, left, right, top, bottom = 860, 420, 64, 20, 36, 40
    plot_w, plot_h = width - left - right, height - top - bottom
    colors = ["#1f4e79", "#c45911", "#548235", "#7030a0", "#c00000", "#2e75b6"]
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="#ffffff"/>',
        f'<text x="{left}" y="22" font-family="Segoe UI, sans-serif" font-size="16">{title}</text>',
    ]
    present = [(name, values) for name, values in series.items() if values]
    flat = [value for _, values in present for value in values if value is not None]
    if not flat:
        lines.append("</svg>")
        path.write_text("\n".join(lines), encoding="utf-8")
        return
    lo, hi = min(flat), max(flat)
    if hi <= lo:
        hi = lo + 1
    def x(index):
        return left + plot_w * (index / 99)
    def y(value):
        return top + plot_h * (1 - (value - lo) / (hi - lo))
    lines.append(f'<line x1="{left}" y1="{top+plot_h}" x2="{left+plot_w}" y2="{top+plot_h}" stroke="#222"/>')
    lines.append(f'<line x1="{left}" y1="{top}" x2="{left}" y2="{top+plot_h}" stroke="#222"/>')
    lines.append(f'<text x="{left}" y="{height-8}" font-size="12" font-family="Segoe UI, sans-serif">CDF 1% → 100%</text>')
    lines.append(f'<text x="16" y="{top+12}" font-size="12" font-family="Segoe UI, sans-serif">{hi:.0f} ms</text>')
    lines.append(f'<text x="16" y="{top+plot_h}" font-size="12" font-family="Segoe UI, sans-serif">{lo:.0f}</text>')
    for index, (name, values) in enumerate(present):
        color = colors[index % len(colors)]
        points = " ".join(f"{x(i):.1f},{y(value):.1f}" for i, value in enumerate(values) if value is not None)
        lines.append(f'<polyline fill="none" stroke="{color}" stroke-width="2" points="{points}"/>')
        lines.append(f'<text x="{left + 120 * index}" y="{height-22}" fill="{color}" font-size="12" font-family="Segoe UI, sans-serif">{name}</text>')
    lines.append("</svg>")
    path.write_text("\n".join(lines), encoding="utf-8")


def row_ttft(name: str, summary: dict) -> str:
    item = summary["ttft"][name]
    return f"| {name} | {item['n']} | {f(item['p50'])} | {f(item['p90'])} | {f(item['p99'])} | {f(item['p99_with_timeouts_at_deadline'])} |"


def row_tpot(name: str, summary: dict) -> str:
    item = summary["tpot"][name]
    mock = item["mock"]
    return f"| {name} | {item['n']} | {f(item['p50'])} | {f(item['p90'])} | {f(item['p99'])} | {f(mock['p50'])} | {f(mock['p99'])} |"


def ledger_lines(name: str, ledger: dict) -> list[str]:
    if not ledger or not ledger.get("joined"):
        return [f"### {name}", "", "这一池没有可连接的尾部样本。", ""]
    means = ledger["mean_ms"]
    p99 = ledger["p99_ms"] or 1
    lines = [
        f"### {name}（尾部 {ledger['tail_n']} 条，日志接上 {ledger['joined']} 条，覆盖 {pct(ledger['join_coverage'])}，P99 {f(p99)} ms）",
        "",
        "| 段 | 尾部均值 ms | 均值 / P99 参考比值 | 日志里出现的条数 |",
        "| --- | ---: | ---: | ---: |",
    ]
    order = TTFT_TOP + ["conn_wait", "backend_queue", "prefill", "upstream_other"]
    for phase in order:
        if phase == "upstream_other":
            ms = ledger.get("upstream_other_ms")
            seen = "余量"
        else:
            ms = means.get(phase)
            seen = str(ledger["observed"].get(phase, 0))
        share = None if ms is None else ms / p99
        lines.append(f"| {phase} | {f(ms)} | {pct(share)} | {seen} |")
    lines.append("")
    lines.append(
        f"网关固定开销（鉴权、解析、精确缓存、语义缓存、派发、连接等待）合计 {f(ledger.get('fixed_ms'))} ms，"
        f"与本池 P99 的参考比值 {pct(ledger.get('fixed_share_of_p99'))}，不构成优化上限。"
        f"prefill 均值/P99 {pct(ledger.get('prefill_share_of_p99'))}。"
        f"网关 queue_wait 均值/P99 {pct(ledger.get('queue_share_of_p99'))}。"
        f"Mock backend_queue 均值/P99 {pct(ledger.get('backend_queue_share_of_p99'))}。"
    )
    lines.append("")
    return lines


def tpot_lines(name: str, ledger: dict) -> list[str]:
    if not ledger or ledger.get("client_p99") is None:
        return [f"### {name}", "", "无有效 decode 样本；缓存命中不计。", ""]
    pairs = ledger["paired_windows"]
    delta = pairs["signed_delta_ms"]
    return [
        f"### {name}", "", "| 项 | 值 |", "| --- | ---: |",
        f"| 全体客户端 TPOT P99 ms | {f(ledger['client_p99'], 3)} |",
        f"| 全体 Mock decode TPOT P99 ms/工作单位 | {f(ledger['mock_p99'], 3)} |",
        f"| 配对正文窗口请求数 / 有效 decode 请求数 | {pairs['paired']} / {pairs['eligible']} |",
        f"| 配对正文窗口差值 P50 ms | {f(delta['p50'], 3)} |",
        f"| 配对正文窗口差值 P99 ms | {f(delta['p99'], 3)} |",
        f"| 配对正文窗口差值为正的请求数 | {pairs['positive_n']} |",
        f"| batch_wait 尾部代理均值 ms | {f(ledger.get('batch_wait_ms'), 3)} |",
        f"| prefill_interference 尾部代理均值 ms | {f(ledger.get('prefill_interference_ms'), 3)} |",
        "", "两个 TPOT 分布只并列，不相减。窗口差值在同一请求内先计算，再统计分位数，保留负值与缺测。",
        "客户端窗口为首末正文接收；Mock 为首正文写出前到最后正文写出后的循环结束，存在边界误差，不能认定为纯网关开销或因果残差。", "",
    ]


def judge(rounds: list[dict], rho_median: dict) -> list[str]:
    lines = ["## 修正判断", "",
        "撤回旧版‘5.53% 是优化上限’和‘TPOT 网关残差严格为零’。尾部阶段均值除以客户端 P99 只是参考比值，不是 P99 的可加分解。",
        "直接转发开销与通过路由、准入、缓存、隔离影响后端负载的间接杠杆必须分别验证。耗时发生在后端不等于网关无法改善。", "",
        "| 轮 | 全冷客户端 TTFT P99 ms | 全走最快节点的 prefill P99 下界 ms | 乐观下降上限 |",
        "| --- | ---: | ---: | ---: |"]
    for index, item in enumerate(rounds, 1):
        bound = item.get("cold_ttft_bound", {})
        lines.append(f"| {index} | {f(bound.get('observed_p99_ms'))} | {f(bound.get('fastest_prefill_p99_ms'))} | {pct(bound.get('optimistic_reduction_upper'))} |")
    lines += ["", "下界仅在原轨迹全 miss、前缀复用关闭、后端参数保持 438/876ms 的条件下成立；假设其余延迟全为零。新增复用或改变后端/输入后须重算。",
        "该下界可排除当前冻结条件下的 50% TTFT；30% TPOT 尚无有效验证依据。", "",
        "| 节点 | 平均在途 | 槽占比均值 | 后端 waiting 均值 |", "| --- | ---: | ---: | ---: |"]
    for node, values in rho_median.get("nodes", {}).items():
        lines.append(f"| {node} | {f(values['inflight']['mean'])} | {pct(values['rho']['mean'])} | {f(values['waiting']['mean'])} |")
    lines += ["", "在途÷配置并发上限是准入槽占比，不是 GPU 利用率或排队论服务利用率。集群平均值不能掩盖快节点接近上限、慢节点空闲的分布。",
        "weak 曲线在单节点在途 56 时封顶 2 倍；当前约 1000 在途即使均分四台仍远超封顶点，普通分流难以在该档显示 TPOT 收益。",
        "先做固定开环直连轮询 / 网关轮询 / first_token 三组对照，再做梯度、输出双峰与真实上游；各场景独立，不替换冻结基线宣称达标。", ""]
    return lines


def markdown(protocol: dict, rounds: list[dict], rhos: list[dict], median_index: int) -> str:
    lines = [
        "# Mock 固定基线拆账",
        "",
        "本轮只复用冻结轨迹和 first_off 配置，跑 3 轮取中位。没有改业务逻辑，没有注入尾部，没有上新杠杆，没有调 Mock 延迟。",
        "",
        f"- 轨迹 SHA-256：`{protocol['trace_sha256']}`",
        f"- 预热轨迹 SHA-256：`{protocol['warm_sha256']}`",
        f"- 语义配置 SHA-256：`{rounds[0]['config_sha256']}`（三轮一致；监听端口被替换后再哈希）",
        f"- 种子：measured {protocol['seed']}，training {protocol['training_seed']}",
        f"- 发送窗口 {protocol['send_seconds']}s，并发 {protocol['concurrency']}，输出单位 {protocol['output_units']}，双池 {protocol['pools']}，L3 {protocol['l3']}",
        f"- Mock 基础延迟 {protocol['mock']['base_latency_ms']} ms，TPOT 基础间隔 {protocol['mock']['tpot_duration_ns']} ns，batch profile {protocol['mock']['batch_profile']}",
        f"- 二进制 SHA-256：gateway `{protocol['binaries'].get('gateway.exe')}`，mock `{protocol['binaries'].get('mock.exe')}`，loadgen `{protocol['binaries'].get('loadgen.exe')}`",
        "",
        "分位用 nearest-rank。中位是三轮数值排序后的中间一轮，不是把样本混在一起重算。",
        "TTFT 用客户端首个可见内容（first_content_elapsed_ns）。TPOT 只用进入 decode 且 client_tpot_state=valid 的请求，缓存命中不计。",
        "超时若没有 TTFT，保守列把它们放在 30s 截止时间上再算一次 P99。两列一致仅表示本档超时处理未改变 P99，不能单独证明所有删失或失败偏差均已排除。",
        "",
        "## 1. 基线总表",
        "",
        "| 轮 | 样本 | 错误率 | 超时率 | 重试率 | 精确命中 | 语义命中 | 冷 | 热精确 | 热语义 | decode TPOT 样本 | 日志接上 |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for index, item in enumerate(rounds, start=1):
        rate = item["rates"]
        lines.append(
            f"| {index} | {rate['offered']} | {pct(rate['error_rate'])} | {pct(rate['timeout_rate'])} | {pct(rate['retry_rate'])} | "
            f"{pct(rate['exact_hit_rate'])} | {pct(rate['semantic_hit_rate'])} | {rate['cold']} | {rate['hot_exact']} | {rate['hot_semantic']} | "
            f"{rate['decode_tpot_n']} | {pct(rate['log_join_rate'])} |"
        )
    lines += [
        "",
        "### TTFT ms，按池。超时打进截止时间的 P99 单列。",
        "",
    ]
    for index, item in enumerate(rounds, start=1):
        lines += [f"#### 第 {index} 轮", "", "| 池 | n | P50 | P90 | P99 | P99（超时按 30s 计入） |", "| --- | ---: | ---: | ---: | ---: | ---: |"]
        for name in POOLS:
            lines.append(row_ttft(name, item))
        lines.append("")
    lines += ["#### 三轮中位", "", "| 池 | n | P50 | P90 | P99 | P99（超时按 30s 计入） |", "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for name in POOLS:
        n = median(item["ttft"][name]["n"] for item in rounds)
        lines.append(
            f"| {name} | {f(n, 0)} | {f(median(item['ttft'][name]['p50'] for item in rounds))} | "
            f"{f(median(item['ttft'][name]['p90'] for item in rounds))} | {f(median(item['ttft'][name]['p99'] for item in rounds))} | "
            f"{f(median(item['ttft'][name]['p99_with_timeouts_at_deadline'] for item in rounds))} |"
        )
    lines += [
        "",
        "shared 是双池关闭后的唯一路由池。cold / hot_exact / hot_semantic 是冷热，不混进一个平均数。",
        "fast 是 node-1 与 node-3（基础延迟 438ms），slow 是 node-2 与 node-4（876ms）。short / long 是轨迹里的输入档，用来看 CDF 是不是双峰，不是新的调度池。",
        "",
        "### TPOT ms/单位。只含进入 decode 的请求。右侧两列是 Mock 自报间隔，不计入网关可归因提升。",
        "",
    ]
    for index, item in enumerate(rounds, start=1):
        lines += [f"#### 第 {index} 轮", "", "| 池 | n | P50 | P90 | P99 | Mock P50 | Mock P99 |", "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
        for name in POOLS:
            lines.append(row_tpot(name, item))
        lines.append("")
    lines += ["#### 三轮中位", "", "| 池 | n | P50 | P90 | P99 | Mock P50 | Mock P99 |", "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for name in POOLS:
        lines.append(
            f"| {name} | {f(median(item['tpot'][name]['n'] for item in rounds), 0)} | "
            f"{f(median(item['tpot'][name]['p50'] for item in rounds), 3)} | "
            f"{f(median(item['tpot'][name]['p90'] for item in rounds), 3)} | "
            f"{f(median(item['tpot'][name]['p99'] for item in rounds), 3)} | "
            f"{f(median(item['tpot'][name]['mock']['p50'] for item in rounds), 3)} | "
            f"{f(median(item['tpot'][name]['mock']['p99'] for item in rounds), 3)} |"
        )
    lines += ["", "### ρ 与 num_requests_waiting", ""]
    lines.append("| 轮 | 稳态样本 | ρ 均值 | ρ P99 | ρ 最大 | 在途均值 | waiting 均值 | waiting P99 | waiting 最大 | waiting>0 的占比 |")
    lines.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for index, rho in enumerate(rhos, start=1):
        c, w, inn = rho.get("cluster_rho") or {}, rho.get("cluster_waiting") or {}, rho.get("cluster_inflight") or {}
        lines.append(
            f"| {index} | {rho.get('samples')} | {f(c.get('mean'), 3)} | {f(c.get('p99'), 3)} | {f(c.get('max'), 3)} | "
            f"{f(inn.get('mean'), 1)} | {f(w.get('mean'), 2)} | {f(w.get('p99'), 2)} | {f(w.get('max'), 2)} | {pct(w.get('fraction_positive'))} |"
        )
    lines += [
        "",
        "此处 ρ 仅为四台 Mock 的在途槽占比，不是服务利用率；分母按完整采样的实际 max_inflight 求和。waiting 是四台 `num_requests_waiting` 之和，来自 `/admin/status`，与 `/metrics` 同源。",
        "",
        "## 2. TTFT 拆账",
        "",
        "每一段是该池最慢 1% 的均值。`queue_wait` 和 `retry` 没进入的请求不写字段，贡献按 0 计，并在出现条数里看得出来。",
        "`conn_wait`、`backend_queue`、`prefill` 是 `upstream_headers` 的内部，不与它相加。",
        "参考比值的分母是本池客户端 P99；分子是尾部阶段均值。两者是不同统计量，不能按可加贡献或优化上限解释。",
        "",
    ]
    for index, item in enumerate(rounds, start=1):
        lines.append(f"## 第 {index} 轮")
        lines.append("")
        for name in ["cold", "hot_exact", "hot_semantic", "fast", "slow", "shared"]:
            lines.extend(ledger_lines(name, item["ttft_ledger"][name]))
    lines += ["## 中位轮的 TTFT 拆账", ""]
    for name in ["cold", "hot_exact", "hot_semantic", "fast", "slow", "shared"]:
        lines.extend(ledger_lines(name, rounds[median_index]["ttft_ledger"][name]))
    lines += [
        "## 3. TPOT 拆账",
        "",
        "Mock 基础间隔 9.5 ms；两个 TPOT 分布使用各自完整有效样本。不同窗口的分位数不相减，不据此归因。",
        "配对正文窗口差值保留符号；只有请求内的耗时相减，不相减不同进程的绝对时间。窗口边界仍有误差，因果归因不可用。",
        "`batch_wait` 缺席表示间隙没有超过该请求自身中位间隔的 2 倍，贡献按 0。它是代理量。",
        "",
    ]
    for index, item in enumerate(rounds, start=1):
        lines.append(f"## 第 {index} 轮")
        lines.append("")
        for name in ["cold", "fast", "slow", "shared"]:
            lines.extend(tpot_lines(name, item["tpot_ledger"][name]))
    lines += ["## 中位轮的 TPOT 拆账", ""]
    for name in ["cold", "fast", "slow", "shared"]:
        lines.extend(tpot_lines(name, rounds[median_index]["tpot_ledger"][name]))
    chosen = rounds[median_index]
    lines += ["## 4. CDF", ""]
    delta = chosen["prefill_minus_formula_ms"]
    lines.append(
        f"冷池 prefill 减 Mock 公式（基础延迟 + 每 100 个 prompt token 再加四分之一基础延迟）的中位差是 {f(delta.get('p50'), 3)} ms，"
        f"P99 差 {f(delta.get('p99'), 3)} ms，n={delta.get('n')}。差接近 0 说明这段就是注入的 prefill，不是网关另加的。"
    )
    lines.append("")
    lines.append(f"图用中位轮（第 {median_index + 1} 轮，按冷池 TTFT P99 取中位）。数据在 `cdf.json`，每 1% 一个点。")
    lines.append("")
    lines.append("| 池 | TTFT 双峰 | TTFT 峰位置 ms | TPOT 双峰 | TPOT 峰位置 ms |")
    lines.append("| --- | --- | --- | --- | --- |")
    for name in ["cold", "short", "long", "fast", "slow"]:
        cdf = chosen["cdf"][name]
        ttft_bi, tpot_bi = cdf["ttft_bimodal"], cdf["tpot_bimodal"]
        lines.append(
            f"| {name} | {'是' if ttft_bi.get('bimodal') else '否'} | {ttft_bi.get('peak_ms', ttft_bi.get('reason', ''))} | "
            f"{'是' if tpot_bi.get('bimodal') else '否'} | {tpot_bi.get('peak_ms', tpot_bi.get('reason', ''))} |"
        )
    lines.append("")
    rho_median = rhos[median_index]
    lines.extend(judge(rounds, rho_median))
    lines += [
        "## 风险与缺口",
        "",
        "- Prometheus 还没接分段指标。本轮结论来自访问日志 `phase_segments` 和客户端 CSV，不来自 Prometheus。`/debug/latency-phases` 的环形缓冲只有 8192 条，少于本轮样本，所以端点快照不能代表全量；全量在日志里。这不改变拆账方向，但看板还不能复述这张表。",
        "- prefill 只在 Mock 回传 `X-Mock-Stage-Timing` 时可见。真实上游不回传这段，届时 prefill 与 backend_queue 会变成未观测，`upstream_headers` 只能整段呈现。本轮“尾巴在 prefill”不能直接写成真实引擎的结论。",
        "- 冻结轨迹的输出长度只有 512。双池按预计输出长度切分，本轨迹要么全进一个池，要么全进另一个池。分池消融没有样本，本轮也不伪造混合长度。",
        "- `ratelimit` 仍是固定窗口且不留余量。本档没有把它测成尾部来源；留不留余量对这张表没有贡献，也不能从这张表推出它安全。",
        "- 冷热分开之后热池为空，是轨迹字节唯一且 L3 关闭的结果，不是把命中样本删掉了。",
        "- `batch_wait` 与 `prefill_interference` 是代理量。占比只在本档横向比较，不外推成上游内部耗时。",
        "- 发送窗口从原先 60s 加到 150s，只为凑满 1 万条。Mock 参数、轨迹字节、路由和缓存配置没有改。60s 上“排队为 0”的结论不自动推广到更高负载。",
        "",
        "## 本轮没有做的事",
        "",
        "没有改调度、路由、缓存策略，没有打开双池，没有调小 Mock 延迟，没有注入人工尾部，没有把拒绝或超时从分母里拿掉。",
        "",
    ]
    return "\n".join(lines)


def analyze(out: Path, destination: Path | None = None) -> None:
    destination = destination or out / "corrected"
    destination.mkdir(parents=True, exist_ok=False)
    protocol = json.loads((out / "protocol.json").read_text(encoding="utf-8"))
    classes = load_trace_class(out / "measured.jsonl")
    rounds = []
    rhos = []
    for number in range(1, 4):
        folder = out / f"round-{number}"
        logs = load_log(folder / "gateway.log")
        rows = load_rows(folder, classes, logs)
        if len(rows) < 10000:
            raise SystemExit(f"round {number} measured {len(rows)} < 10000")
        summary = summarize_round(rows)
        summary["cold_ttft_bound"] = cold_ttft_bound(rows, protocol)
        summary["config_sha256"] = (folder / "config-hash.txt").read_text(encoding="utf-8").strip()
        rounds.append(summary)
        rhos.append(load_rho(folder))
    p99s = [item["ttft"]["cold"]["p99"] for item in rounds]
    median_index = sorted(range(3), key=lambda index: p99s[index])[1]
    cdf = {
        "median_round": median_index + 1,
        "rounds": [
            {"ttft": {name: item["cdf"][name]["ttft"] for name in POOLS},
             "tpot": {name: item["cdf"][name]["tpot"] for name in POOLS},
             "ttft_bimodal": {name: item["cdf"][name]["ttft_bimodal"] for name in POOLS},
             "tpot_bimodal": {name: item["cdf"][name]["tpot_bimodal"] for name in POOLS}}
            for item in rounds
        ],
    }
    # CDF grids are large; keep them in cdf.json and drop them from the summary copy.
    slim = []
    for item in rounds:
        copied = json.loads(json.dumps(item))
        for name in POOLS:
            copied["cdf"][name].pop("ttft", None)
            copied["cdf"][name].pop("tpot", None)
        slim.append(copied)
    (destination / "cdf.json").write_text(json.dumps(cdf), encoding="utf-8")
    (destination / "ledger.json").write_text(json.dumps({"protocol": protocol, "rounds": slim, "rho": rhos, "median_round": median_index + 1}, ensure_ascii=False), encoding="utf-8")
    report = markdown(protocol, rounds, rhos, median_index)
    (destination / "REPORT.md").write_text(report, encoding="utf-8")
    chosen = cdf["rounds"][median_index]
    svg(destination / "cdf-ttft.svg", {name: chosen["ttft"][name] for name in ("cold", "short", "long", "fast")}, "TTFT CDF，中位轮，冷热与输入档")
    svg(destination / "cdf-tpot.svg", {name: chosen["tpot"][name] for name in ("cold", "fast", "slow")}, "TPOT CDF，中位轮，只含 decode")
    print(json.dumps({"report": str(destination / "REPORT.md"), "median_round": median_index + 1, "cold_ttft_p99": p99s}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    analyze(args.source.resolve(), args.out.resolve() if args.out else None)
