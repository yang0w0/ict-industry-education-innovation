"""Bind API-only follow-up; v4 source/receipts/commands remain immutable."""
from pathlib import Path
from copy import deepcopy
import hashlib
import json
import sys
import check_api_events_v5 as oracle

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT/"version05/source"
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def save(path, value):
    assert not path.exists(), path
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")


def main():
    plan = deepcopy(json.loads((ROOT/"GO-COMMANDS-04.json").read_text(encoding="utf-8")))
    parent = json.loads((ROOT/"version05/PARENT-FILES-SHA256.json").read_text(encoding="utf-8"))
    files = {str(p.relative_to(SOURCE)).replace("\\", "/"): sha(p) for p in SOURCE.rglob("*") if p.is_file()}
    changed = {name: digest for name, digest in files.items() if parent.get(name) != digest}
    assert len(files) == 897 and set(changed) == {"internal/api/capacity_observer_test.go", "docs/interfaces/api.md", "docs/interfaces/registry.md"}
    for tool in plan["tools"].values(): assert sha(Path(tool["path"])) == tool["sha256"]
    commands = [
        {"name": "format", "tool": "gofmt", "args": ["-w", "internal/api/capacity_observer_test.go"], "max_seconds": 20},
        {"name": "targeted_api", "tool": "go", "args": ["test", "-mod=readonly", "-p=1", "-json", "./internal/api", "-run", "^("+"|".join(oracle.ROOTS)+")$", "-count=1", "-parallel=1", "-timeout=55s"], "max_seconds": 150},
    ]
    plan.update(version=5, scope="API_CAPACITY_ENTRY_AND_HANDLER_ONLY", cwd=str(ROOT/"stage1-tested-source-05"), input_source=str(SOURCE),
                source_full_map=files, source_before=changed, source_files=len(files), commands=commands,
                scope_oracle={"path": str(ROOT/"check_api_events_v5.py"), "sha256": sha(ROOT/"check_api_events_v5.py"), "expected_roots": oracle.ROOTS, "expected_pass_events": oracle.EXPECTED, "required_run_and_pass_count_each": 1, "skip_unexpected_missing": "FAIL_NOT_PASS"},
                parent_tested_map_sha256="a8a301776dd1e883078345141e8f2e97f8102421e6ea72beb5ae51fc1fed26e1", source_delta_to_parent=changed,
                scope_limits="No config/registry rerun; no collector/routing test execution, full regression/race/build/native/C32/bench; only inprocess handler/fakeAdapter/trace, no listener or external service",
                cache_reuse="Own v4 private caches only; same bound seed106; cache size guard is conservative absolute <=1GiB including pre-existing 114272235B",
                future_commands_not_authorized=[])
    path = ROOT/"GO-COMMANDS-05.json"; save(path, plan)
    request = deepcopy(json.loads((ROOT/"WINDOW-REQUEST-04.json").read_text(encoding="utf-8")))
    request.update(version=5, plan=str(path), plan_sha256=sha(path), driver=str(ROOT/"run_stage1_v5.py"), driver_sha256=sha(ROOT/"run_stage1_v5.py"),
                   observer=str(ROOT/"observe_stage1_v5.ps1"), observer_sha256=sha(ROOT/"observe_stage1_v5.ps1"), python_exe=sys._base_executable, python_exe_sha256=sha(Path(sys._base_executable)),
                   execution_entry="pwsh -NoProfile -File observe_stage1_v5.ps1 -GrantPath <fresh-grant>", purpose="API counter actual-entry/duplicate/trace/next-request baseline/default OFF/ON and bounds only",
                   scope=[x["name"] for x in commands], go_files=1, changed_files=3, source_files=897, tested_source=plan["cwd"], input_source=str(SOURCE),
                   local_http_scope="NONE: httptest request/recorder in-process only; selected roots do not start httptest.Server/listener; fakeAdapter and manual trace events are not physical HTTP evidence",
                   services="NONE: no gateway/fourMock/vector store/external service/listener", network="No module/toolchain download; no real HTTP transport test in this scope",
                   source_copy="Copy897 v05 files/hash in ticket; gofmt only new API test in stage1-tested-source-05; keep v4 tested/source/maps immutable",
                   scope_oracle=plan["scope_oracle"], product_go_changes="NONE vs v4 formatted parent; only API test and two interface docs changed",
                   status="NOT_RUN_REQUIRES_FRESH_COORDINATOR_TICKET", go_executed=False, native_executed=False,
                   supersedes="New API-only stage; v4 successfully consumed, cannot reuse its ticket", prior_stage_return_sha256="bb342c9e95f3fca18bfac250a9b40935c07e15afe245a693ffd6c17fd3942e36")
    request["grant_contract"]["plan_sha256"] = sha(path)
    save(ROOT/"WINDOW-REQUEST-05.json", request)
    save(ROOT/"version05/SOURCE-MAP-05.json", files)
    save(ROOT/"version05/ORACLE-CONTROLS-05.json", oracle.self_test())
    print(json.dumps({"request_sha256": sha(ROOT/"WINDOW-REQUEST-05.json"), "plan_sha256": sha(path), "driver_sha256": request["driver_sha256"], "observer_sha256": request["observer_sha256"], "oracle_sha256": plan["scope_oracle"]["sha256"], "roots": 5, "expected_pass_events": 9, "source_files": 897, "parent_delta": list(changed), "Go": "NOT_RUN_FOR_V05"}))


if __name__ == "__main__": main()
