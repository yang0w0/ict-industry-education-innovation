"""Exact18 split/calibration rows plus actual two Go-produced fixed snapshots."""
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import re

PACKAGE = "maas-smart-gateway/internal/api"
FUNCTIONS = ["BenchmarkCapacityObserverScalar", "BenchmarkCapacityObserverCapture", "BenchmarkCapacityObserverMarshalSnapshot"]


def check(text, fixture_dir):
    rows, headers = [], {}
    passed = summary = 0
    for raw in text.splitlines():
        line = raw.strip()
        if not line: continue
        if any(line.startswith(k+":") for k in ("goos", "goarch", "pkg", "cpu")):
            k, value = line.split(":", 1)
            if k in headers or not value.strip(): raise ValueError("invalid_header")
            headers[k] = value.strip(); continue
        if line == "PASS": passed += 1; continue
        if line.startswith("ok"):
            parts = line.split()
            if len(parts) != 3 or parts[:2] != ["ok", PACKAGE] or not parts[2].endswith("s") or not math.isfinite(float(parts[2][:-1])) or float(parts[2][:-1]) <= 0: raise ValueError("bad_summary")
            summary += 1; continue
        parts = line.split()
        match = re.fullmatch(r"("+"|".join(FUNCTIONS)+r")/(OFF|ON)-2", parts[0])
        if not match or len(parts) != 10 or not parts[1].isdigit() or int(parts[1]) <= 0: raise ValueError("unexpected_row")
        function, arm = match.groups()
        units = {"ns/op", "B/op", "allocs/op", "snapshotbytes_last" if function == FUNCTIONS[1] else "logbytes/op"}
        values = {}
        for value, unit in zip(parts[2::2], parts[3::2]):
            if unit not in units or unit in values: raise ValueError("wrong_or_duplicate_unit")
            number = float(value)
            if not math.isfinite(number) or number < 0: raise ValueError("invalid_number")
            values[unit] = number
        if set(values) != units or values["ns/op"] <= 0 or any(values[u] != int(values[u]) for u in ("B/op", "allocs/op")): raise ValueError("invalid_metrics")
        byte_unit = "snapshotbytes_last" if function == FUNCTIONS[1] else "logbytes/op"
        if values[byte_unit] <= 0 or (function != FUNCTIONS[0] and values[byte_unit] != int(values[byte_unit])): raise ValueError("invalid_snapshot_bytes")
        rows.append({"function": function, "arm": arm, "iterations": int(parts[1]), "metrics": values})
    expected = Counter((function, arm) for function in FUNCTIONS for arm in ("OFF", "ON") for _ in range(3))
    if Counter((r["function"], r["arm"]) for r in rows) != expected or passed != 1 or summary != 1: raise ValueError("missing_extra_or_failed_rows")
    if headers.get("goos") != "windows" or headers.get("goarch") != "amd64" or headers.get("pkg") != PACKAGE or not headers.get("cpu"): raise ValueError("wrong_headers")
    fixture_dir = Path(fixture_dir)
    names = {"capacity-OFF.expected.json", "capacity-ON.expected.json"}
    if not fixture_dir.is_dir() or {p.name for p in fixture_dir.iterdir()} != names: raise ValueError("missing_extra_fixtures")
    fixtures = {}
    for arm in ("OFF", "ON"):
        path = fixture_dir/("capacity-"+arm+".expected.json")
        if not path.is_file(): raise ValueError("fixture_not_file")
        raw = path.read_bytes()
        if not 0 < len(raw) <= 1048576: raise ValueError("fixture_size")
        value = json.loads(raw)
        if value.get("v") != 1 or len(value.get("attempts", [])) != 1: raise ValueError("fixture_shape")
        if arm == "OFF":
            if "capacity_choices" in value or "capacity" in value["attempts"][0]: raise ValueError("off_capacity")
        else:
            choices = value.get("capacity_choices", [])
            if len(choices) != 1: raise ValueError("on_choice_missing")
            choice, actual = choices[0], value["attempts"][0].get("capacity", {})
            if choice.get("valid") is not True or actual.get("valid") is not True or type(choice.get("choice_do_count")) is not int or choice.get("choice_do_count") != 1 or type(actual.get("choice_do_ordinal")) is not int or actual.get("choice_do_ordinal") != 1: raise ValueError("fixture_counter")
            if choice["observation"]["identity"] != actual["identity"] or choice["selected"] != actual["selected"]: raise ValueError("fixture_identity")
            sample = choice["observation"]["sample"]
            if sample.get("valid") or sample.get("unknown") != "missing_sample": raise ValueError("fixture_unknown_rewritten")
            selected, entered = actual["selected"], actual["actual_do"]
            if selected.get("valid") is not True or entered.get("valid") is not True or entered.get("do_started") != 1 or selected.get("admitted") != 1: raise ValueError("fixture_point")
        for row in rows:
            if row["function"] == FUNCTIONS[2] and row["arm"] == arm and row["metrics"]["logbytes/op"] != len(raw): raise ValueError("marshal_bytes_do_not_match_actual_fixture")
        fixtures[arm] = {"path": str(path), "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest(), "Go_loop_byte_equality": "asserted by selected benchmark; this oracle checks actual output and reported bytes"}
    return {"valid": True, "rows": rows, "headers": headers, "fixtures": fixtures, "expected_rows": 18, "scope": "component only; no additive fit/native inference"}
