"""Bind a reviewed private 90002-derived source; never runs Go or services."""
from pathlib import Path
import argparse
import ast
from copy import deepcopy
import hashlib
import json
import check_policy_unit_v3 as oracle

ROOT = Path(__file__).resolve().parent


def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def read(path): return json.loads(path.read_text(encoding="utf-8-sig"))
def save(path, value):
    assert not path.exists(), path
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidate-root", type=Path, required=True)
    args = parser.parse_args()
    candidate = args.candidate_root.resolve()
    assert candidate.is_relative_to(ROOT) and candidate != ROOT
    owner = read(candidate/"OWNER.json")
    assert owner["owner"] == "01a1d27a-5d9d-7303-9ee8-a0c26b83976a"
    assert owner["state"] == "FROZEN_FOR_REVIEW_NOT_COMPILED_NOT_RUN"
    assert owner["parent_revision"] == "90002", "preserve official deterministic test fix; original902 leaf is not the next unit input"
    source = candidate/"source"
    files, delta = read(candidate/"SOURCE-MAP.json"), read(candidate/"SOURCE-DELTA.json")
    assert len(files) == 903 and len(delta) == 11
    actual = {p.relative_to(source).as_posix(): sha(p) for p in source.rglob("*") if p.is_file()}
    assert actual == files
    gofiles = sorted(n for n in delta if n.endswith(".go"))
    assert len(gofiles) == 7
    for name in ("run_policy_unit_v3.py", "check_policy_unit_v3.py", "bind_policy_unit_v3.py"):
        ast.parse((ROOT/name).read_text(encoding="utf-8-sig"))
    controls = oracle.self_test()
    plan = deepcopy(read(ROOT/"GO-COMMANDS-09a.json"))
    plan["environment"].pop("MAAS_CAPACITY_BENCH_FIXTURE_DIR", None)
    plan["cost_attribution"] = "UNIT_AND_COMPILE_ONLY; no benchmark/per-op/encoding/native performance inference"
    plan["internal_fixture_workers"] = "Existing queue worker only in token-rate case; cleanup closes queue; exact internal goroutine join not independently observed; original process/job exit required"
    plan.pop("parent_tested_map_sha256", None)
    roots = oracle.NEW_ROOTS+oracle.ROUTING_OLD+oracle.API_ROOTS
    plan.update(version="POLICY_UNIT_03", scope="PRIVATE_ROUTING_CANDIDATE_TARGETED_TESTS_AND_COMPILATION_ONLY", input_source=str(source), cwd=str(ROOT/"policy-unit-tested-source-03"), source_full_map=files, source_files=903, source_before={n: files[n] for n in gofiles}, source_delta_to_parent=delta, tested_source_mutation_allowed=gofiles,
                parent_source=owner,
                commands=[{"name": "format", "tool": "gofmt", "args": ["-w"]+gofiles, "max_seconds": 20}, {"name": "policy_unit", "tool": "go", "args": ["test", "-mod=readonly", "-p=1", "./internal/routing", "./internal/api", "./cmd/gateway", "-run", "^("+"|".join(roots)+")$", "-count=1", "-timeout=60s", "-json"], "max_seconds": 150}],
                scope_oracle={"path": str(ROOT/"check_policy_unit_v3.py"), "sha256": sha(ROOT/"check_policy_unit_v3.py"), "selected_roots": roots, "exact_test_run_and_pass_events": 58, "expected_package_test_pairs": sorted([list(x) for x in oracle.EXPECTED]), "gateway_package": "compile only; [no test files] may yield package-only skip N_A; no selected test may skip", "synthetic_controls": controls},
                scope_limits="17 exact roots /58 run-pass events across routing/API; cmd/gateway compilation only; no listeners/real HTTP/services/native; no inherited qualification; source private copy only")
    planpath = ROOT/"POLICY-UNIT-COMMANDS-03.json"
    save(planpath, plan)
    request = deepcopy(read(ROOT/"WINDOW-REQUEST-09a.json"))
    request.update(version="POLICY_UNIT_03", plan=str(planpath), plan_sha256=sha(planpath), driver=str(ROOT/"run_policy_unit_v3.py"), driver_sha256=sha(ROOT/"run_policy_unit_v3.py"), observer=str(ROOT/"observe_policy_unit_v3.ps1"), observer_sha256=sha(ROOT/"observe_policy_unit_v3.ps1"), execution_entry="pwsh -NoProfile -File observe_policy_unit_v3.ps1 -GrantPath <fresh-grant>", input_source=str(source), tested_source=plan["cwd"], scope=["format", "policy_unit"], source_files=903, go_files=7, changed_files=11,
                   purpose="DefaultOFF observed-idle routing preference directed regressions and compile, not a performance experiment", source_parent=owner, scope_oracle=plan["scope_oracle"], product_go_changes="Independent candidate source changes; preserve parent90002 deterministic test fix, original M4 observer/cache/Mock unchanged", source_copy="Exact903 private parent90002+reviewed11delta; gofmt only7 declared Go files in new tested copy; input immutable", output_contract="Strict17 roots/58 exact run-pass events, no test skip/extra/missing; cmd compile-only result separated; full source postmap and original actor exit proof", cost_attribution="UNIT_FUNCTIONAL_ONLY; no native TTFT/TPOT/RPS/RSS or target claim", local_http_scope="NONE; chosen tests use in-process fake adapters/public scalar and registry observations; cmd has no TestMain/init listener", supersedes="Independent policy unit scope; no09A/oldW1 ticket reuse; not native/joint public gate", go_executed=False, native_executed=False)
    request["grant_contract"]["plan_sha256"] = sha(planpath)
    requestpath = ROOT/"POLICY-UNIT-WINDOW-REQUEST-03.json"
    save(requestpath, request)
    print(json.dumps({"request_sha256": sha(requestpath), "plan_sha256": sha(planpath), "driver_sha256": request["driver_sha256"], "observer_sha256": request["observer_sha256"], "oracle_sha256": plan["scope_oracle"]["sha256"], "input_source": str(source), "test_events": 58, "Go": "NOT_RUN"}, ensure_ascii=True))


if __name__ == "__main__": main()
