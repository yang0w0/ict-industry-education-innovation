"""Strict six-row component benchmark oracle; never infers native latency."""
from collections import Counter
from decimal import Decimal, InvalidOperation
import json
import math
import re

PACKAGE = "maas-smart-gateway/internal/api"
PREFIX = "BenchmarkCapacityObserverScalar/"
UNITS = {"ns/op", "B/op", "allocs/op", "logbytes/op"}


def number(text):
    try: value = Decimal(text)
    except InvalidOperation as error: raise ValueError("invalid_number") from error
    if not value.is_finite(): raise ValueError("non_finite_number")
    return value


def check(text):
    rows, headers = [], {}
    pass_lines = ok_lines = 0
    for raw in text.splitlines():
        line = raw.strip()
        if not line: continue
        if any(line.startswith(key+":") for key in ("goos", "goarch", "pkg", "cpu")):
            key, value = line.split(":", 1)
            if key in headers or not value.strip(): raise ValueError("duplicate_or_empty_header")
            headers[key] = value.strip(); continue
        if line == "PASS": pass_lines += 1; continue
        if line.startswith("ok"):
            parts = line.split()
            if len(parts) != 3 or parts[:2] != ["ok", PACKAGE] or not parts[2].endswith("s") or number(parts[2][:-1]) <= 0: raise ValueError("invalid_package_summary")
            ok_lines += 1; continue
        if not line.startswith(PREFIX): raise ValueError("unexpected_output_or_benchmark")
        parts = line.split()
        match = re.fullmatch(re.escape(PREFIX)+r"(OFF|ON)-2", parts[0])
        if match is None or len(parts) != 10: raise ValueError("unexpected_benchmark_name_or_fields")
        if not parts[1].isdigit() or int(parts[1]) <= 0: raise ValueError("invalid_iterations")
        metrics = {}
        for value, unit in zip(parts[2::2], parts[3::2]):
            if unit not in UNITS or unit in metrics: raise ValueError("unexpected_or_duplicate_metric")
            metrics[unit] = number(value)
        if set(metrics) != UNITS or metrics["ns/op"] <= 0 or metrics["logbytes/op"] <= 0: raise ValueError("missing_or_nonpositive_metric")
        if any(not math.isfinite(float(metrics[unit])) or float(metrics[unit]) <= 0 for unit in ("ns/op", "logbytes/op")): raise ValueError("unrepresentable_positive_metric")
        if any(metrics[unit] < 0 or metrics[unit] != metrics[unit].to_integral_value() for unit in ("B/op", "allocs/op")): raise ValueError("invalid_memory_metric")
        rows.append({"arm": match[1], "iterations": int(parts[1]), "ns_per_op": float(metrics["ns/op"]), "bytes_per_op": int(metrics["B/op"]), "allocs_per_op": int(metrics["allocs/op"]), "logbytes_per_op": float(metrics["logbytes/op"])})
    if headers.get("goos") != "windows" or headers.get("goarch") != "amd64" or headers.get("pkg") != PACKAGE or not headers.get("cpu"): raise ValueError("missing_or_wrong_headers")
    if pass_lines != 1 or ok_lines != 1: raise ValueError("missing_or_duplicate_pass")
    if len(rows) != 6 or Counter(row["arm"] for row in rows) != Counter({"OFF": 3, "ON": 3}): raise ValueError("missing_or_extra_benchmark_rows")
    return {"valid": True, "rows": rows, "counts": {"OFF": 3, "ON": 3}, "headers": headers,
            "scope": "component only; both arms already allocate legacy scalar; constructor/epoch initialization outside timer; no HTTP/native/tail/RSS inference"}


def self_test():
    headers = "goos: windows\ngoarch: amd64\npkg: "+PACKAGE+"\ncpu: synthetic CPU\n"
    row = lambda arm: PREFIX+arm+"-2 100 1234 ns/op 512 logbytes/op 1024 B/op 12 allocs/op\n"
    lines = [row(arm) for arm in ("OFF", "OFF", "OFF", "ON", "ON", "ON")]
    footer = "PASS\nok "+PACKAGE+" 8.000s\n"
    valid = headers+"".join(lines)+footer
    assert check(valid)["valid"]
    bad = [headers+"".join(lines[:-1])+footer, valid+row("ON"), valid.replace("PASS", "FAIL"),
           valid.replace("1234 ns/op", "NaN ns/op", 1), valid.replace("1234 ns/op", "0 ns/op", 1),
           valid.replace("1024 B/op", "-1 B/op", 1), valid.replace("512 logbytes/op", "512 unexpected/op", 1),
           valid.replace("/OFF-2", "/unexpected-2", 1), valid.replace("cpu: synthetic CPU\n", ""),
           valid.replace(" 100 ", " 0 ", 1), valid.replace("12 allocs/op", "12.5 allocs/op", 1),
           valid+"unexpected text\n", valid.replace("1234 ns/op", "1e999 ns/op", 1), valid.replace("1234 ns/op", "1e-999 ns/op", 1)]
    for value in bad:
        try: check(value)
        except ValueError: pass
        else: raise AssertionError("negative accepted")
    return {"kind": "synthetic_bench_parser_only", "positive": 1, "negative": len(bad), "Go_benchmark": "NOT_RUN"}


if __name__ == "__main__": print(json.dumps(self_test()))
