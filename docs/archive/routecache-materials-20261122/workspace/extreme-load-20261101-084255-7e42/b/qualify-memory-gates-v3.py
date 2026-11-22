"""Offline qualification; no service, build, real HTTP or external process control."""
import hashlib
import json
from pathlib import Path
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch

repo = Path(sys.argv[1]).resolve(strict=True)
sys.path.insert(0, str(repo / "tests/l3-acceptance"))
import extreme_load_stack as X
import psutil

root = Path(__file__).resolve().parent
out = root / "memory-gate-v3-qualification"
out.mkdir(exist_ok=False)
floor, reserve = 7 * 1073741824, 512 * 1048576
checks = []


class Diag:
    def __init__(self):
        self.first_failure, self.events = None, []
    def fail(self, reason, detail):
        self.first_failure = self.first_failure or dict(reason=reason, detail=detail)
    def check(self):
        if self.first_failure:
            raise RuntimeError(self.first_failure["reason"])
    def event(self, name, **fields):
        self.events.append(dict(event=name, **fields))
    def resources(self):
        raise AssertionError("sampler must not consume Diagnostic.resources CPU counter state")


def stack(available, extra=True):
    value = X.ExtremeStack.__new__(X.ExtremeStack)
    value.plan = dict(min_available_memory_bytes=floor, min_free_disk_bytes=32 * 1073741824)
    if extra:
        value.plan["next_action_memory_reserve_bytes"] = reserve
    value.diag = Diag()
    observed = dict(host_available_physical_bytes=available, volume_free_bytes=100 * 1073741824)
    return value, observed


value, observed = stack(floor + reserve)
with patch.object(X.NativeStack, "resource_floor", return_value=observed) as original:
    assert value.resource_floor("next_action") == observed
    original.assert_called_once_with("next_action")
assert value.diag.events[0]["required_memory_bytes"] == floor + reserve
checks.append("original_floor_called_and_floor_plus_reserve_equality_passes")

value, observed = stack(floor + reserve - 1)
with patch.object(X.NativeStack, "resource_floor", return_value=observed):
    try:
        value.resource_floor("next_action")
    except RuntimeError:
        pass
    else:
        raise AssertionError("insufficient new-action memory accepted")
assert value.diag.first_failure["reason"] == "extreme_host_resource_floor"
checks.append("next_action_one_byte_below_floor_plus_reserve_rejected")

value, observed = stack(floor, extra=False)
with patch.object(X.NativeStack, "resource_floor", return_value=observed):
    assert value.resource_floor("legacy_no_reserve") == observed
checks.append("absent_reserve_defaults_to_zero")

value, observed = stack(0)
with patch.object(X.NativeStack, "resource_floor", side_effect=RuntimeError("original6GiB_rejection")):
    try:
        value.resource_floor("original_gate")
    except RuntimeError as exc:
        assert str(exc) == "original6GiB_rejection"
    else:
        raise AssertionError("original rejection bypassed")
checks.append("original_native_floor_rejection_preserved")

diag = Diag()
X.check_runtime_memory_floor(diag, dict(min_available_memory_bytes=floor, next_action_memory_reserve_bytes=reserve), floor)
assert diag.first_failure is None
checks.append("continuous_gate_does_not_apply_next_action_reserve")
try:
    X.check_runtime_memory_floor(diag, dict(min_available_memory_bytes=floor), floor - 1)
except RuntimeError:
    pass
else:
    raise AssertionError("continuous minimum violation accepted")
assert diag.first_failure["reason"] == "extreme_runtime_memory_floor"
checks.append("continuous_one_byte_below_floor_stops")

for name, available in (("low", floor - 1), ("above_minimum_below_action_reserve", floor + 1)):
    diag = Diag()
    fake_stack = SimpleNamespace(diag=diag, arm="D", ports=dict(mock=1),
                                plan=dict(min_available_memory_bytes=floor, next_action_memory_reserve_bytes=reserve))
    sampler = X.RuntimeSampler(fake_stack, out / name, enabled=True)
    def fake_request(session, endpoint, url):
        sampler.done.set()
        return dict(endpoint=endpoint, status=200, response="mock_metric 0\n", error=None)
    with patch.object(sampler, "_request", side_effect=fake_request), patch.object(psutil, "virtual_memory", return_value=SimpleNamespace(available=available)):
        sampler.start()
        sampler.thread.join(3)
        result = sampler.close()
    raw = (out / name / "runtime-samples.jsonl").read_bytes()
    row = json.loads(raw)
    assert row["host_available_physical_bytes"] == available and row["host_memory_floor_bytes"] == floor
    assert result["closed"] is True and result["samples"] == 1
    if name == "low":
        assert diag.first_failure["reason"] == "extreme_runtime_memory_floor"
    else:
        assert diag.first_failure is None and result["failure"] is None
    checks.append("sampler_" + name + "_full_receipt_without_Diagnostic_resources_or_HTTP")

tool = repo / "tests/l3-acceptance/extreme_load_stack.py"
report = dict(schema="extreme_load_memory_gates_v3_offline_qualification_v1", created_unix_ns=time.time_ns(),
              tool_sha256=X.sha(tool), old_tool_sha256=X.sha(root / "frozen-stack-v2.py"),
              floor_bytes=floor, next_action_reserve_bytes=reserve, passed=len(checks), checks=checks,
              real_HTTP_requests=0, service_starts=0, builds=0, production_changes=0,
              qualification_scope="Offline positive/negative memory gates and real sampler thread with fake HTTP; no capacity or performance claim.")
path = root / "memory-gates-v3-offline-qualification.json"
with path.open("x", encoding="utf-8") as output:
    json.dump(report, output, ensure_ascii=True, indent=2)
    output.write("\n")
print(json.dumps(dict(tool_sha256=report["tool_sha256"], passed=len(checks), review_sha256=X.sha(path))))
