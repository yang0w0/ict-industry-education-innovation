"""Bind only necessary collector tests; RC06 failure remains immutable."""
from pathlib import Path
from copy import deepcopy
import difflib
import hashlib
import json
import check_collector_c07 as oracle

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT/"collector-fix-v07/source"
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def save(path, value):
    assert not path.exists(), path
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")


def main():
    parent = json.loads((ROOT/"collector-fix-v07/PARENT-FILES-SHA256.json").read_text(encoding="utf-8"))
    files = {str(p.relative_to(SOURCE)).replace("\\", "/"): sha(p) for p in SOURCE.rglob("*") if p.is_file()}
    changed = {name: digest for name, digest in files.items() if parent.get(name) != digest}
    name = "internal/collector/capacity_observer_test.go"
    assert len(files) == 897 and set(changed) == {name}
    patch = "".join(difflib.unified_diff((ROOT/"stage1-tested-source-06"/name).read_text(encoding="utf-8").splitlines(keepends=True), (SOURCE/name).read_text(encoding="utf-8").splitlines(keepends=True), fromfile="v06/"+name, tofile="collector-v07/"+name))
    (ROOT/"collector-fix-v07/MINIMAL-FIX.diff").write_text(patch, encoding="utf-8")
    plan = deepcopy(json.loads((ROOT/"GO-COMMANDS-06.json").read_text(encoding="utf-8")))
    plan.update(version="collector-c07", scope="COLLECTOR_LABEL_FIX_AND_NEGATIVE_ONLY", input_source=str(SOURCE), cwd=str(ROOT/"collector-tested-source-c07"),
                source_full_map=files, source_before=changed, source_files=897, source_delta_to_parent=changed, tested_source_mutation_allowed=[name],
                commands=[{"name": "format", "tool": "gofmt", "args": ["-w", name], "max_seconds": 20}, {"name": "targeted_collector", "tool": "go", "args": ["test", "-mod=readonly", "-p=1", "-json", "./internal/collector", "-run", "^("+"|".join(oracle.ROOTS)+")$", "-count=1", "-parallel=1", "-timeout=55s"], "max_seconds": 150}],
                scope_oracle={"path": str(ROOT/"check_collector_c07.py"), "sha256": sha(ROOT/"check_collector_c07.py"), "expected_roots": oracle.ROOTS, "expected_pass_events": oracle.EXPECTED, "required_run_and_pass_count_each": 1, "skip_missing_extra": "FAIL_NOT_PASS"},
                scope_limits="Only corrected collector fixture and unlabelled/wrong-model controls; no routing/API/config/registry rerun/full/race/build/bench/native/C32")
    path = ROOT/"GO-COMMANDS-C07.json"; save(path, plan)
    request = deepcopy(json.loads((ROOT/"WINDOW-REQUEST-06.json").read_text(encoding="utf-8")))
    request.update(version="collector-c07", plan=str(path), plan_sha256=sha(path), driver=str(ROOT/"run_collector_c07.py"), driver_sha256=sha(ROOT/"run_collector_c07.py"),
                   observer=str(ROOT/"observe_collector_c07.ps1"), observer_sha256=sha(ROOT/"observe_collector_c07.ps1"), execution_entry="pwsh -NoProfile -File observe_collector_c07.ps1 -GrantPath <fresh-grant>",
                   input_source=str(SOURCE), tested_source=plan["cwd"], source_copy="Copy/hash897 corrected fixture leaf to collector-tested-source-c07; format only one test file; preserve v06 failure source/maps/results", changed_files=1, go_files=1,
                   purpose="Only fix fixture model labels and retain missing/wrong model rejecting controls; production filter unchanged", scope=[c["name"] for c in plan["commands"]], scope_oracle=plan["scope_oracle"],
                   local_http_scope="Total3 sequential httptest loopback servers, at most1 concurrent: positive two metrics HTTP calls(success then503); old-unlabelled and wrong-model one call each; no other services",
                   network="No downloads/external network; four bounded metrics requests on loopback only", product_go_changes="NONE; only collector test file", services="Only explicitly declared in-process httptest loopback; no fourMock/gateway/vector/external services",
                   supersedes="New corrected collector-only scope after failed RC06 was consumed; do not rerun passed routing roots or reuse old ticket", prior_stage_return_sha256="7a9cc399bb57e93c6352e76bfa29c20df9f7c4104d3b88c47b5a57977623b6ec")
    request["grant_contract"]["plan_sha256"] = sha(path)
    save(ROOT/"WINDOW-REQUEST-C07.json", request)
    save(ROOT/"collector-fix-v07/SOURCE-MAP.json", files)
    save(ROOT/"collector-fix-v07/ORACLE-CONTROLS.json", oracle.self_test())
    print(json.dumps({"request_sha256": sha(ROOT/"WINDOW-REQUEST-C07.json"), "plan_sha256": sha(path), "driver_sha256": request["driver_sha256"], "observer_sha256": request["observer_sha256"], "oracle_sha256": plan["scope_oracle"]["sha256"], "source_files": 897, "changed_test_files": 1, "production_go_changes": 0, "roots": 2, "expected_test_pass_events": 4, "Go": "NOT_RUN_C07"}))


if __name__ == "__main__": main()
