"""Prepare existing qualified harness copies only; no native/service calls."""
import ast
import hashlib
import json
import shutil
from pathlib import Path

E = Path(__file__).resolve().parent
M = E.parent
TEAM = M.parent
OLD = M / "round05-observation-E02"
SIX = M / "round06-query-facts-native"

def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()

ticket = json.loads((TEAM / "round07-rpc-cpu-probe-ticket.json").read_text("utf-8-sig"))
assert ticket["state"] == "FUNCTIONAL_AND_RPC_CPU_PROBE_GRANTED"
for name in ("helper.py", "owned_native.py", "console_control_v5.py", "mock_judge.py", "sample_resources.py"):
    assert not (E / name).exists()
    shutil.copy2(OLD / name, E / name)
shutil.copytree(OLD / "profile", E / "profile")
shutil.copy2(SIX / "functional_gate.py", E / "functional_gate.py")
audit = (SIX / "functional_audit.py").read_text("utf-8")
assert audit.count("r06-query-facts-native") == 1
audit = audit.replace("r06-query-facts-native", "r07-rpc-cpu-probe-01")
ast.parse(audit)
(E / "functional_audit.py").write_text(audit, encoding="utf-8")
base = (OLD / "base.py").read_text("utf-8")
old = "RUNTIME_ROOT=None;GATEWAY_BINARY=None;DISPATCH_SECONDS=10"
assert base.count(old) == 1
base = base.replace(old, old + ";SAMPLE_HOOK=None;SAMPLE_JOIN=None")
old = "        deadline=time.monotonic()+DISPATCH_SECONDS\n"
assert base.count(old) == 1
base = base.replace(old, old + "        business_start_ns=time.perf_counter_ns();h.save('business-clock.json',dict(dispatch_begin_perf_ns=business_start_ns,dispatch_seconds=DISPATCH_SECONDS))\n        if SAMPLE_HOOK is not None:SAMPLE_HOOK(a,business_start_ns)\n")
old = "        settle(a,'final')\n"
assert base.count(old) == 1
base = base.replace(old, "        if SAMPLE_JOIN is not None:SAMPLE_JOIN()\n" + old)
ast.parse(base)
(E / "base.py").write_text(base, encoding="utf-8")
for name, expected in (("capture.py", ticket["helper"]["capture_sha256"]), ("analyze.py", ticket["helper"]["analyze_sha256"])):
    source = TEAM / ticket["helper"]["dir"] / name
    assert sha(source) == expected
    shutil.copy2(source, E / name)
cfg = json.loads((SIX / "functional-config.json").read_text("utf-8-sig"))
assert cfg["auth"]["allow_anonymous"] is False and cfg["auth"]["allow_admin_with_api_key"] is False
assert len(cfg["auth"]["admin_api_keys"]) == 1 and cfg["metrics"]["latency_phases"]["enabled"] is True
for name in ("functional-config.json", "G0.json"):
    (E / name).write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
(E / "preparation.json").write_text(json.dumps(dict(status="PREPARED_NOT_RUN", copied_files={str(p.relative_to(E)):sha(p) for p in E.rglob("*") if p.is_file() and p.name != "preparation.json"},
    changes=["Existing E02 base: add business-start/join callbacks; no workload/prime/C32/dispatch changes", "R06 exact five-case gate unchanged; audit runtime path only rebound", "Same strict admin config; no credentials in new metadata", "Reviewed capture/analyzer copied byte-identically"]), ensure_ascii=False, indent=2), encoding="utf-8")
print("PREPARED_ONLY_NO_NATIVE")
