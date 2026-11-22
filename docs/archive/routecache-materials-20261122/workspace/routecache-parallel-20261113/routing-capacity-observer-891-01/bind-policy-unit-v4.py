"""Exact fixture-only five-event follow-up; no Go execution."""
from pathlib import Path
from copy import deepcopy
import ast
import hashlib
import json
import check_policy_unit_v4 as oracle

ROOT = Path(__file__).resolve().parent
CANDIDATE = ROOT/"trusted-fast-idle-v04-01"
FIXTURE = "internal/routing/trusted_fast_capacity_test.go"


def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p): return json.loads(p.read_text(encoding="utf-8-sig"))
def save(p, value):
    assert not p.exists(), p
    p.write_text(json.dumps(value, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")


def main():
    files = read(CANDIDATE/"SOURCE-MAP.json")
    actual = {p.relative_to(CANDIDATE/"source").as_posix(): sha(p) for p in (CANDIDATE/"source").rglob("*") if p.is_file()}
    before = read(CANDIDATE/"ACTUAL-V03-POST-MAP.json")
    assert len(files) == 903 and actual == files and set(files) == set(before)
    assert [n for n in files if files[n] != before[n]] == [FIXTURE]
    for name in ("check_policy_unit_v4.py", "run_policy_unit_v4.py", "bind_policy_unit_v4.py"): ast.parse((ROOT/name).read_text(encoding="utf-8-sig"))
    controls = oracle.self_test()
    plan = deepcopy(read(ROOT/"POLICY-UNIT-COMMANDS-03.json"))
    owner = read(CANDIDATE/"OWNER.json")
    assert owner["state"] == "FROZEN_FOR_REVIEW_NOT_COMPILED_NOT_RUN"
    plan.update(version="POLICY_UNIT_04", scope="ONLY_AFFECTED_EWMA_FIXTURE_ROOT_AND_FOUR_CHILDREN", input_source=str(CANDIDATE/"source"), cwd=str(ROOT/"policy-unit-tested-source-04"), source_full_map=files, source_files=903, source_before={FIXTURE: files[FIXTURE]}, source_delta_to_parent=read(CANDIDATE/"SOURCE-DELTA.json"), source_delta_since_actual_V03={FIXTURE: files[FIXTURE]}, tested_source_mutation_allowed=[FIXTURE], parent_source=owner,
                commands=[{"name": "format", "tool": "gofmt", "args": ["-w", FIXTURE], "max_seconds": 20}, {"name": "policy_unit", "tool": "go", "args": ["test", "-mod=readonly", "-p=1", "./internal/routing", "-run", oracle.RUN_PATTERN, "-count=1", "-timeout=60s", "-json"], "max_seconds": 150}],
                scope_oracle={"path": str(ROOT/"check_policy_unit_v4.py"), "sha256": sha(ROOT/"check_policy_unit_v4.py"), "package": oracle.PACKAGE, "selected_roots": [oracle.ROOT], "children": oracle.CHILDREN, "exact_test_run_and_pass_events": 5, "actual_producer_log_each_child_required": True, "synthetic_controls": controls},
                cost_attribution="TARGETED_FIXTURE_UNIT_ONLY; no benchmark or native performance inference", internal_fixture_workers="NONE_SELECTED; DefaultQueue disabled for these four children", scope_limits="Only affected parent/four children5events in routing, no API/cmd/other prior17 roots retest; no listeners/HTTP/services/native; product bytes inherited from actualV03postmap")
    planpath = ROOT/"POLICY-UNIT-COMMANDS-04.json"; save(planpath, plan)
    request = deepcopy(read(ROOT/"POLICY-UNIT-WINDOW-REQUEST-03.json"))
    request.update(version="POLICY_UNIT_04", plan=str(planpath), plan_sha256=sha(planpath), driver=str(ROOT/"run_policy_unit_v4.py"), driver_sha256=sha(ROOT/"run_policy_unit_v4.py"), observer=str(ROOT/"observe_policy_unit_v4.ps1"), observer_sha256=sha(ROOT/"observe_policy_unit_v4.ps1"), execution_entry="pwsh -NoProfile -File observe_policy_unit_v4.ps1 -GrantPath <fresh-grant>", input_source=plan["input_source"], tested_source=plan["cwd"], source_files=903, go_files=1, changed_files=1, full_delta_to_official90002_files=11, source_parent=owner, scope_oracle=plan["scope_oracle"],
                   purpose="Correct fixture EWMA sequence and retain one-feedback noncrossing controls; only failed-scope follow-up", product_go_changes="NONE vs actual formattedV03; one test file only", source_copy="903 actualV03formatted source plus one fixture correction; input immutable, format only affected file in new tested copy", output_contract="One parent/four children=5 exact run-pass events and4 actual producer snapshot logs; no API/cmd or broad58 rerun", cost_attribution=plan["cost_attribution"], local_http_scope="NONE; in-process registry/scheduler only, selected fixture queue disabled", supersedes="Fresh narrow follow-up to consumed FAILED03; no old-ticket reuse or relabeling; prior55PASS scoped records remain separate", go_executed=False, native_executed=False)
    request["grant_contract"]["plan_sha256"] = sha(planpath)
    path = ROOT/"POLICY-UNIT-WINDOW-REQUEST-04.json"; save(path, request)
    print(json.dumps({"request_sha256": sha(path), "plan_sha256": sha(planpath), "driver_sha256": request["driver_sha256"], "observer_sha256": request["observer_sha256"], "oracle_sha256": plan["scope_oracle"]["sha256"], "source_map_sha256": sha(CANDIDATE/"SOURCE-MAP.json"), "events": 5, "Go": "NOT_RUN"}))


if __name__ == "__main__": main()
