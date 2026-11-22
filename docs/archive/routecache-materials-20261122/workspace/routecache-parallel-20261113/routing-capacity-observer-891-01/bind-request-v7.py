"""Independent scalar component benchmark request; no Go execution."""
from copy import deepcopy
from pathlib import Path
import hashlib
import json
import check_bench_results_v7 as oracle

ROOT = Path(__file__).resolve().parent
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def save(path, value):
    assert not path.exists(), path
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")


def main():
    plan = deepcopy(json.loads((ROOT/"GO-COMMANDS-06.json").read_text(encoding="utf-8")))
    source = Path(plan["input_source"])
    assert all(sha(source/name) == digest for name, digest in plan["source_full_map"].items())
    command = {"name": "component_bench", "tool": "go", "args": ["test", "-mod=readonly", "-p=1", "./internal/api", "-run", "^$", "-bench", "^BenchmarkCapacityObserverScalar$", "-benchmem", "-benchtime=1s", "-count=3", "-timeout=30s"], "max_seconds": 150}
    plan.update(version=7, scope="SCALAR_COMPONENT_BENCH_ONLY", cwd=str(ROOT/"stage1-tested-source-07"), commands=[command],
                scope_oracle={"path": str(ROOT/"check_bench_results_v7.py"), "sha256": sha(ROOT/"check_bench_results_v7.py"), "expected_names": [oracle.PREFIX+arm+"-2" for arm in ("OFF", "ON")], "rows_each": 3, "total_rows": 6, "required_units": sorted(oracle.UNITS), "extra_missing_failure": "FAIL_NOT_PASS"},
                scope_limits="Only exact scalar component benchmark; no tests run, no RC/API regression/full/race/build/native/C32/HTTP/listener/services",
                cost_attribution="Both arms already instantiate legacy scalar. Includes per-op snapshots/entry/admission/JSON. Registry construction/epoch RNG outside ResetTimer; not native TTFT/throughput/tail/RSS/full candidate JSON or startup cost.")
    path = ROOT/"GO-COMMANDS-07.json"; save(path, plan)
    request = deepcopy(json.loads((ROOT/"WINDOW-REQUEST-06.json").read_text(encoding="utf-8")))
    request.update(version=7, plan=str(path), plan_sha256=sha(path), driver=str(ROOT/"run_stage1_v7.py"), driver_sha256=sha(ROOT/"run_stage1_v7.py"),
                   observer=str(ROOT/"observe_stage1_v7.ps1"), observer_sha256=sha(ROOT/"observe_stage1_v7.ps1"), execution_entry="pwsh -NoProfile -File observe_stage1_v7.ps1 -GrantPath <fresh-grant>",
                   purpose="Independent OFF/ON scalar component benchmark with exact6 valid results and4 required units; no native inference", scope=["component_bench"], scope_oracle=plan["scope_oracle"],
                   local_http_scope="NONE; no tests selected (-run ^$), exact benchmark creates no listener/adapter HTTP", services="NONE", network="No downloads or network calls",
                   cost_attribution=plan["cost_attribution"], supersedes="Independent component request; do not mix with RC06 or reuse API/RC ticket; coordinator serial window only")
    request["grant_contract"]["plan_sha256"] = sha(path)
    save(ROOT/"WINDOW-REQUEST-07.json", request)
    save(ROOT/"BENCH-ORACLE-CONTROLS-07.json", oracle.self_test())
    print(json.dumps({"request_sha256": sha(ROOT/"WINDOW-REQUEST-07.json"), "plan_sha256": sha(path), "driver_sha256": request["driver_sha256"], "observer_sha256": request["observer_sha256"], "oracle_sha256": plan["scope_oracle"]["sha256"], "expected_results": 6, "source_delta": 0, "Go_benchmark": "NOT_RUN"}))


if __name__ == "__main__": main()
