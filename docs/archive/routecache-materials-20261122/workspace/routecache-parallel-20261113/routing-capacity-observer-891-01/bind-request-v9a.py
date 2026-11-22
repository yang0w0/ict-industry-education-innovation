"""Split benchmark request only; disk/native/joint readiness do not gate this micro scope."""
from pathlib import Path
from copy import deepcopy
import hashlib
import json
import check_split_bench_v9a as oracle

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT/"bench-split-v09/source"
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def save(path, value):
    assert not path.exists(), path
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")


def main():
    files = json.loads((ROOT/"bench-split-v09/SOURCE-MAP.json").read_text(encoding="utf-8"))
    assert len(files) == 898 and all(sha(SOURCE/name) == digest for name, digest in files.items())
    assert {str(p.relative_to(SOURCE)).replace("\\", "/") for p in SOURCE.rglob("*") if p.is_file()} == set(files)
    original = "internal/api/capacity_observer_test.go"
    assert files[original] == "cb86870d6823bb0291b5d0c97e429f16b50bae3c4644c96cb470509e5aa1b9bf"
    added = "internal/api/capacity_observer_components_bench_test.go"
    plan = deepcopy(json.loads((ROOT/"GO-COMMANDS-08.json").read_text(encoding="utf-8")))
    plan["environment"]["MAAS_CAPACITY_BENCH_FIXTURE_DIR"] = str(ROOT/"bench-fixtures-09a")
    plan.update(version="9A", scope="SPLIT_AND_UNCHANGED_WHOLE_CALIBRATION_ONLY", input_source=str(SOURCE), cwd=str(ROOT/"stage1-tested-source-09a"),
                source_full_map=files, source_before={added: files[added]}, source_files=898, source_delta_to_parent={added: files[added]}, tested_source_mutation_allowed=[added],
                parent_tested_map_sha256="1e744b538ba76999518b1e938ef8120c6631394f26b3300427dce32a993d3df2",
                commands=[{"name": "format", "tool": "gofmt", "args": ["-w", added], "max_seconds": 20}, {"name": "split_bench", "tool": "go", "args": ["test", "-mod=readonly", "-p=1", "./internal/api", "-run", "^$", "-bench", "^("+"|".join(oracle.FUNCTIONS)+")$", "-benchmem", "-benchtime=1s", "-count=3", "-timeout=60s"], "max_seconds": 150}],
                scope_oracle={"path": str(ROOT/"check_split_bench_v9a.py"), "sha256": sha(ROOT/"check_split_bench_v9a.py"), "functions": oracle.FUNCTIONS, "expected_rows": 18, "per_function_arm": 3, "fixtures": {"path": str(ROOT/"bench-fixtures-09a"), "names": ["capacity-OFF.expected.json", "capacity-ON.expected.json"], "max_bytes_each": 1048576, "match_marshal_reported_bytes": True}},
                scope_limits="Only three exact component benchmarks OFF/ONx3, no tests/listeners/native/joint qualification; original whole kept byte-identical; no product Go change")
    path = ROOT/"GO-COMMANDS-09a.json"; save(path, plan)
    request = deepcopy(json.loads((ROOT/"WINDOW-REQUEST-08.json").read_text(encoding="utf-8")))
    request.update(version="9A", plan=str(path), plan_sha256=sha(path), driver=str(ROOT/"run_stage1_v9a.py"), driver_sha256=sha(ROOT/"run_stage1_v9a.py"), observer=str(ROOT/"observe_stage1_v9a.ps1"), observer_sha256=sha(ROOT/"observe_stage1_v9a.ps1"),
                   execution_entry="pwsh -NoProfile -File observe_stage1_v9a.ps1 -GrantPath <fresh-grant>", input_source=str(SOURCE), tested_source=plan["cwd"], scope=["format", "split_bench"], source_files=898, go_files=1, changed_files=1,
                   purpose="Unchanged whole calibration and separate capture/Marshal costs; no causal attribution before results", scope_oracle=plan["scope_oracle"],
                   source_copy="898-file new C07-derived test-only leaf into copy09; format newfile only; keep original whole benchmark/source snapshots immutable", product_go_changes="NONE; one new benchmark test file only",
                   source_parent={"stage": "C07 actual formatted source", "map_sha256": plan["parent_tested_map_sha256"], "original_whole_file_sha256": files[original]},
                   output_contract="Actual Go writes two complete immutable prepared expected snapshots once before timers, exports bytes/hash after run; Marshal byte-equality before/after timer, capture dynamic counters/clocks; no zero rewrite/removing fields; strict18 rows and unit-specific validation",
                   cost_attribution="Whole calibration unchanged; Capture excludes JSON and reports snapshotbytes_last only; Marshal uses each arm's fixed actual complete DTO with byte-equality. No summation fit/native P99/RSS/full logging inference; real counters/clocks/UNKNOWN retained",
                   supersedes="Independent split09 scope; not blocked by native banks/joint qualification; no old08 ticket reuse", go_executed=False, native_executed=False)
    request["grant_contract"]["plan_sha256"] = sha(path)
    save(ROOT/"WINDOW-REQUEST-09a.json", request)
    print(json.dumps({"request_sha256": sha(ROOT/"WINDOW-REQUEST-09a.json"), "plan_sha256": sha(path), "driver_sha256": request["driver_sha256"], "observer_sha256": request["observer_sha256"], "oracle_sha256": plan["scope_oracle"]["sha256"], "files": 898, "expected_rows": 18, "actual_fixture_outputs": "PENDING_GO_RUN_NOT_PYTHON_GENERATED", "Go": "NOT_RUN"}))


if __name__ == "__main__": main()
