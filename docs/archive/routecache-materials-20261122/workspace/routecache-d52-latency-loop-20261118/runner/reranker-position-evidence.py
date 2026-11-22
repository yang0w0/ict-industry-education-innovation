"""Score parity and bounded resource summaries for the two resident rankers."""

from collections import defaultdict
import hashlib
import json
import math
import re
import stat
import time

from long_window_summary import distribution, jsonlines


SCORE_TOLERANCE = 1e-4
PORTS = (18192, 18193)
EXPORT_NAMES = {18192: "reranker", 18193: "reranker-gpu0"}
COUNTERS = ("prompt_tokens_total", "prompt_seconds_total", "tokens_predicted_total",
            "tokens_predicted_seconds_total", "n_decode_total")
QUEUES = ("requests_processing", "requests_deferred")
GPU_FIELDS = ("utilization.gpu", "utilization.memory", "memory.used", "memory.free", "power.draw", "clocks.sm")


def startup(path, *, batch=512, full=False):
    if not stat.S_ISREG(path.stat().st_mode):
        raise ValueError("Reranker startup log is not a regular file")
    with path.open("rb") as stream:
        log = stream.read(1024 * 1024)
    checks = {key: (rb"\bllama_context:\s+" + key.encode() + rb"\s*=\s*(\d+)\b", str(batch))
              for key in ("n_batch", "n_ubatch")}
    if full:
        from run_pair import RERANKER_STARTUP

        checks.update({key: (pattern.encode(), expected) for key, (pattern, expected) in RERANKER_STARTUP.items()
                       if key not in checks})
    result = {}
    for key, (pattern, expected) in checks.items():
        if set(re.findall(pattern, log)) != {expected.encode()}:
            raise ValueError(f"Reranker startup did not verify {key}={expected}")
        result[key] = int(expected) if expected.isdecimal() else expected
    return dict(result, startup_prefix_sha256=hashlib.sha256(log).hexdigest())


def probe_payloads(inputs, labels, model):
    groups = defaultdict(list)
    for payload, label in zip(jsonlines(inputs), jsonlines(labels), strict=True):
        if label["kind"] != "semantic":
            continue
        intent = label["intent_id"]
        if intent in groups or len(groups) < 8:
            text = payload["messages"][-1]["content"]
            if isinstance(text, str) and text and text not in groups[intent]:
                groups[intent].append(text)
        if len(groups) == 8 and min(map(len, groups.values())) >= 3:
            break
    if len(groups) != 8 or min(map(len, groups.values())) < 3:
        raise ValueError("Frozen input lacks eight probe groups with three distinct questions each")
    groups = list(groups.values())
    for index, own in enumerate(groups):
        other = groups[(index + 1) % len(groups)]
        documents = [text + "\n" for text in (own[1], other[0], own[2], other[1])]
        yield dict(model=model, query=own[0], documents=documents, texts=documents)


def scores(body, size):
    def unique(items):
        value = dict(items)
        if len(value) != len(items):
            raise ValueError("Duplicate reranker response field")
        return value

    obj = json.loads(body, object_pairs_hook=unique)
    if isinstance(obj, list):
        rows = obj
        score_field, other_field = "score", "relevance_score"
    elif isinstance(obj, dict) and "data" not in obj and isinstance(obj.get("results"), list):
        rows = obj["results"]
        score_field, other_field = "relevance_score", "score"
    else:
        raise ValueError("Invalid llama reranker response envelope")
    if len(rows) != size:
        raise ValueError("Incomplete reranker result")
    result, order = {}, []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Invalid llama reranker result")
        idx, score = row.get("index"), row.get(score_field)
        if (type(idx) is not int or not 0 <= idx < size or idx in result or row.get(other_field) is not None
                or type(score) not in (int, float) or not math.isfinite(score)):
            raise ValueError("Invalid, duplicate or nonfinite reranker score")
        result[idx] = score
        order.append(idx)
    return dict(wire_order=order, descending_order=sorted(result, key=lambda idx: (-result[idx], idx)),
                by_index=[result[idx] for idx in range(size)])


def probe_scores(request, endpoint, payload):
    started = time.monotonic_ns()
    status, body = request(endpoint, payload, timeout=10)
    elapsed = (time.monotonic_ns() - started) / 1e6
    if status != 200:
        raise ValueError("Reranker probe failed HTTP validation")
    return dict(http_ms=elapsed, **scores(body, len(payload["documents"])))


def compare_scores(payloads, pairs):
    probes = []
    for payload, (order, responses) in zip(payloads, pairs, strict=True):
        left, right = (responses[key] for key in ("A", "B"))
        maximum = max(abs(x - y) for x, y in zip(left["by_index"], right["by_index"], strict=True))
        matches = maximum <= SCORE_TOLERANCE and all(left[k] == right[k] for k in ("wire_order", "descending_order"))
        payload_hash = hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=True).encode()).hexdigest()
        probes.append(dict(payload_sha256=payload_hash, request_order=order, max_abs_score_delta=maximum,
                           order_and_scores_match=matches, responses=responses))
    return dict(pass_=bool(probes) and all(probe["order_and_scores_match"] for probe in probes),
                absolute_logit_tolerance=SCORE_TOLERANCE, probes=probes, timing_scope="Untimed HTTP probe round trip")


def check_scores(request, configs, payloads):
    payloads = list(payloads)
    pairs = []
    for index, payload in enumerate(payloads):
        order = ("A", "B") if index % 2 == 0 else ("B", "A")
        pairs.append((order, {label: probe_scores(request, configs[label], payload) for label in order}))
    return compare_scores(payloads, pairs)


def monitor_class(original, *, extra_name=EXPORT_NAMES[18193]):
    class BothRerankers(original):
        def __init__(self, folder, gateway=False):
            super().__init__(folder, gateway)
            self.sources[extra_name] = "http://127.0.0.1:18193/metrics"

    return BothRerankers


def metric_snapshot(path):
    if not path.is_file():
        return {}
    rows = defaultdict(list)
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            parts = line.split()
            if len(parts) < 2 or not parts[0].startswith("llamacpp:"):
                continue
            key = parts[0].split("{", 1)[0].removeprefix("llamacpp:")
            if key in COUNTERS + QUEUES:
                rows[key].append(_number(parts[1]))
    return {key: values[0] for key, values in rows.items() if len(values) == 1 and values[0] is not None}


def _number(value):
    if type(value) in (str, int, float):
        try:
            number = float(value)
            if math.isfinite(number) and number >= 0:
                return number
        except ValueError:
            pass
    return None


def _service(before, after):
    drained = all(before.get(key) == after.get(key) == 0 for key in QUEUES)
    delta, missing = {}, {}
    for key in COUNTERS:
        if key not in before or key not in after:
            missing[key] = "counter_missing"
        elif after[key] < before[key]:
            missing[key] = "counter_regressed"
        elif not drained:
            missing[key] = "before_or_after_queue_not_verified_idle"
        else:
            delta[key] = after[key] - before[key]
    return dict(drained_boundary=drained, before_queue={key: before.get(key) for key in QUEUES},
                after_queue={key: after.get(key) for key in QUEUES}, counter_deltas=delta, counter_missing=missing)


def resource_report(case):
    requests = list(jsonlines(case / "requests-audited.jsonl"))
    starts = [row.get("start_ns") for row in requests if type(row.get("start_ns")) is int]
    ends = [row.get("end_ns") for row in requests if type(row.get("end_ns")) is int]
    clock_covered = bool(requests) and len(starts) == len(ends) == len(requests) and min(starts) < max(ends)
    first, last = (min(starts) / 1e9, max(ends) / 1e9) if clock_covered else (None, None)
    path = case / "resources.jsonl"
    sampled = [row for row in jsonlines(path) if clock_covered and type(row.get("unix")) in (int, float)
               and first <= row["unix"] <= last] if path.is_file() else []
    gpus = defaultdict(list)
    for row in sampled:
        for gpu in row.get("gpus", ()):
            index = gpu.get("index")
            if index in ("0", "1"):
                gpus[index].append(gpu)
    by_port = {}
    for port, name in EXPORT_NAMES.items():
        before = metric_snapshot(case / "prometheus" / f"before-{name}.prom")
        after = metric_snapshot(case / "prometheus" / f"after-{name}.prom")
        by_port[str(port)] = _service(before, after)
    ticks = sorted(t for row in sampled if (t := _number(row.get("monotonic"))) is not None)
    native_errors = sum(row.get("measurement_errors") != [] or row.get("native_input_matches_usage") is not True
                        or row.get("native_output_matches_usage") is not True for row in requests if row.get("ok") is True)
    return dict(resource_clock_complete=clock_covered, resource_samples=len(sampled), native_usage_errors=native_errors,
                sampling_error_rows=sum(bool(row.get("sampling_errors")) for row in sampled),
                sampled_monotonic_span_seconds=ticks[-1] - ticks[0] if len(ticks) >= 2 else None,
                sample_interval_seconds=distribution(b - a for a, b in zip(ticks, ticks[1:])),
                gpu_samples={key: {"samples": len(gpus[key]),
                                   **{field: distribution(_number(row.get(field)) for row in gpus[key]) for field in GPU_FIELDS}}
                             for key in ("0", "1")},
                service_native_counters=by_port,
                service_scope="llama.cpp cumulative service counters between the existing before and after scrapes",
                gpu_sample_scope="Device-wide nvidia-smi samples within client first issue through terminal drain",
                reranker_gpu_kernel_ms={"observed": False, "value": None, "reason": "No process-attributed GPU kernel trace"},
                reranker_service_request_latency_ms={"observed": False, "value": None,
                                                     "reason": "No per-request native service clock"})
