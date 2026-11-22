"""RC-only follow-up from exact v05 postformat source; no Go execution."""
from pathlib import Path
from copy import deepcopy
import hashlib
import json
import check_rc_events_v6 as oracle

ROOT = Path(__file__).resolve().parent
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def save(path, value):
    assert not path.exists(), path
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")


def main():
    map_path = ROOT/"stage1-evidence-05/routing-capacity-api-05-84b43968fc/tested-source-after.json"
    assert sha(map_path) == "87b855cbb6752619146c7eb5e2a96b39e6859d47ec30268850f135818e0febef"
    files = json.loads(map_path.read_text(encoding="utf-8")); source = ROOT/"stage1-tested-source-05"
    assert len(files) == 897 and all(sha(source/name) == digest for name, digest in files.items())
    plan = deepcopy(json.loads((ROOT/"GO-COMMANDS-05.json").read_text(encoding="utf-8")))
    plan.update(version=6, scope="ROUTING_COLLECTOR_DIRECTED_ONLY", cwd=str(ROOT/"stage1-tested-source-06"), input_source=str(source),
                source_full_map=files, source_before={}, source_files=897, source_delta_to_parent={}, tested_source_mutation_allowed=[],
                parent_tested_map_sha256=sha(map_path),
                commands=[{"name": "targeted_rc", "tool": "go", "args": ["test", "-mod=readonly", "-p=1", "-json", "./internal/collector", "./internal/routing", "-run", "^TestCapacityObserver", "-count=1", "-parallel=1", "-timeout=55s"], "max_seconds": 150}],
                scope_oracle={"path": str(ROOT/"check_rc_events_v6.py"), "sha256": sha(ROOT/"check_rc_events_v6.py"), "expected": oracle.EXPECTED, "required_run_and_pass_count_each": 1, "skip_unexpected_missing": "FAIL_NOT_PASS"},
                scope_limits="Only collector/routing four existing directed roots; collector httptest.Server loopback fixture; no config/registry/API rerun, no full/race/build/bench/native/C32",
                cache_reuse="Own existing private caches only; absolute <=1GiB guard, same106 seed files; no downloads")
    path = ROOT/"GO-COMMANDS-06.json"; save(path, plan)
    request = deepcopy(json.loads((ROOT/"WINDOW-REQUEST-05.json").read_text(encoding="utf-8")))
    request.update(version=6, plan=str(path), plan_sha256=sha(path), driver=str(ROOT/"run_stage1_v6.py"), driver_sha256=sha(ROOT/"run_stage1_v6.py"),
                   observer=str(ROOT/"observe_stage1_v6.ps1"), observer_sha256=sha(ROOT/"observe_stage1_v6.ps1"), execution_entry="pwsh -NoProfile -File observe_stage1_v6.ps1 -GrantPath <fresh-grant>",
                   purpose="Routing admission/cancel/equivalence/speed-swap/saturation and existing collector HTTP bracket/failure only",
                   scope=["targeted_rc"], go_files=0, changed_files=0, source_files=897, tested_source=plan["cwd"], input_source=str(source),
                   local_http_scope="Collector fixture starts one httptest.Server on ephemeral loopback; existing primary metrics scrape twice (success then503). Routing fixtures no listener. Listener port number not separately logged.",
                   services="No gateway/fourMock/vector store/external services; only explicitly scoped inprocess collector loopback test listener",
                   network="No downloads/external network; collector unit loopback HTTP only", source_copy="Copy/hash all897 exact v05 postformat files inside ticket to private copy06; no gofmt/source mutations",
                   scope_oracle=plan["scope_oracle"], product_go_changes="NONE vs actual v05 postformat map; all source bytes identical", status="NOT_RUN_REQUIRES_FRESH_COORDINATOR_TICKET", go_executed=False,
                   supersedes="Independent RC scope; cannot reuse v05 ticket; v05 return must be consumed before serial new execution",
                   prior_stage_return_sha256="9f7942bcbd7f63510fc7bee28b4e5d783e6e7b0fba585ec815c4d5848242b4eb")
    request["grant_contract"]["plan_sha256"] = sha(path)
    save(ROOT/"WINDOW-REQUEST-06.json", request)
    save(ROOT/"RC-ORACLE-CONTROLS-06.json", oracle.self_test())
    print(json.dumps({"request_sha256": sha(ROOT/"WINDOW-REQUEST-06.json"), "plan_sha256": sha(path), "driver_sha256": request["driver_sha256"], "observer_sha256": request["observer_sha256"], "oracle_sha256": plan["scope_oracle"]["sha256"], "roots": 4, "packages": 2, "source_files": 897, "source_delta": 0, "Go": "NOT_RUN_FOR_V06"}))


if __name__ == "__main__": main()
