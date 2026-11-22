"""Corrected standalone component contract; keep old cost07 draft immutable."""
from copy import deepcopy
from pathlib import Path
import hashlib
import json
import check_bench_results_v8 as oracle

ROOT = Path(__file__).resolve().parent
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def save(path, value):
    assert not path.exists(), path
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")


def main():
    plan = deepcopy(json.loads((ROOT/"GO-COMMANDS-07.json").read_text(encoding="utf-8")))
    source = ROOT/"stage1-tested-source-05"
    assert all(sha(source/name) == digest for name, digest in plan["source_full_map"].items())
    plan.update(version=8, input_source=str(source), cwd=str(ROOT/"stage1-tested-source-08"),
                scope_oracle={"path": str(ROOT/"check_bench_results_v8.py"), "sha256": sha(ROOT/"check_bench_results_v8.py"), "expected_names": [oracle.PREFIX+arm+"-2" for arm in ("OFF", "ON")], "rows_each": 3, "total_rows": 6, "required_units": sorted(oracle.UNITS), "extra_missing_failure": "FAIL_NOT_PASS"})
    path = ROOT/"GO-COMMANDS-08.json"; save(path, plan)
    request = deepcopy(json.loads((ROOT/"WINDOW-REQUEST-07.json").read_text(encoding="utf-8")))
    request.pop("prior_stage_return_sha256", None)
    request.update(version=8, plan=str(path), plan_sha256=sha(path), driver=str(ROOT/"run_stage1_v8.py"), driver_sha256=sha(ROOT/"run_stage1_v8.py"),
                   observer=str(ROOT/"observe_stage1_v8.ps1"), observer_sha256=sha(ROOT/"observe_stage1_v8.ps1"), execution_entry="pwsh -NoProfile -File observe_stage1_v8.ps1 -GrantPath <fresh-grant>",
                   input_source=str(source), tested_source=plan["cwd"], source_copy="Copy/hash897 immutable actual API05 postformat files to stage1-tested-source-08 inside new ticket; no gofmt/source mutation; preserve API05/RC06 results",
                   source_parent={"stage": "API05 actually tested formatted source", "input_path": str(source), "map_sha256": "87b855cbb6752619146c7eb5e2a96b39e6859d47ec30268850f135818e0febef", "return_sha256": "9f7942bcbd7f63510fc7bee28b4e5d783e6e7b0fba585ec815c4d5848242b4eb"},
                   machine_previous_return="Not assumed from source parent; coordinator binds actual preceding consumed ticket at issue; L3/collector/cost remain serial",
                   scope_oracle=plan["scope_oracle"], supersedes="Unexecuted component07 draft path/parent ambiguity corrected; independent component08 only, no RC/collector retest", go_executed=False, native_executed=False)
    request["grant_contract"]["plan_sha256"] = sha(path)
    assert request["tested_source"] == plan["cwd"] and request["input_source"] == plan["input_source"]
    save(ROOT/"WINDOW-REQUEST-08.json", request)
    save(ROOT/"BENCH-ORACLE-CONTROLS-08.json", oracle.self_test())
    print(json.dumps({"request_sha256": sha(ROOT/"WINDOW-REQUEST-08.json"), "plan_sha256": sha(path), "driver_sha256": request["driver_sha256"], "observer_sha256": request["observer_sha256"], "oracle_sha256": plan["scope_oracle"]["sha256"], "source_files": 897, "source_delta": 0, "expected_results": 6, "Go_benchmark": "NOT_RUN"}))


if __name__ == "__main__": main()
