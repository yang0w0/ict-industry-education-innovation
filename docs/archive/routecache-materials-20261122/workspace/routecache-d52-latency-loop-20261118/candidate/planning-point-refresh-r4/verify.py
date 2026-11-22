"""Compare refresh admission on the same R4 gateway over isolated Qdrant and Mock HTTP."""

import importlib.util
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
HARNESS = HERE.parents[2] / "routecache-l3-priority-20261119/verify-paths.py"
spec = importlib.util.spec_from_file_location("verify_paths", HARNESS)
paths = importlib.util.module_from_spec(spec)
spec.loader.exec_module(paths)

FLAG = "ROUTECACHE_PLANNING_RETAIN_REFRESH"
REFRESH_MS = 3000


def check_hit_group(group, points):
    n = group["requests"]
    assert group["gateway_l3_hits"] == n and group["reasons"] == {"verified_planning": n}
    assert group["verified_points"] == (n if points else 0)
    assert group["mock_origins"] == 0
    calls = group["foreground_rpc"]
    expected = {"vector_other": n * 2} if points else {"embedding": n, "vector_search": n * 2}
    assert {k: v for k, v in calls.items() if v} == expected, (points, calls, expected)


def check_arm(arm, retain):
    check_hit_group(arm["two_sources"], points=True)
    check_hit_group(arm["after_refresh"], points=retain)
    check_hit_group(arm["recovered_sources"], points=True)
    assert arm["one_source"]["verified_points"] == 0
    new = arm["new_miss"]
    assert new["gateway_l3_hits"] == new["verified_points"] == 0
    assert new["mock_origins"] == new["requests"]


def main():
    archive = HERE / "local-verified"
    binary = archive / "gateway-r4.exe"
    build = json.loads((archive / "receipt.json").read_text("utf-8"))
    binary_sha = paths.bench.digest(binary)
    if binary_sha != build["binaries_sha256"][binary.name]:
        raise ValueError("R4 executable does not match its build receipt")
    out = HERE / "local-comparison"
    out.mkdir()
    groups = paths.request_sets()
    runs = {}
    order = (("off-first", False), ("on-second", True), ("on-first", True), ("off-second", False))
    for name, retain in order:
        runs[name] = paths.arm(out / name, True, groups, REFRESH_MS, probe_refresh=True,
                               gateway=binary, extra_flags={FLAG: str(int(retain))})
        runs[name][FLAG] = retain
        (out / name / "summary.json").write_text(json.dumps(runs[name], indent=2) + "\n", encoding="utf-8")
        check_arm(runs[name], retain)
        print(f"{name}: refreshed point hits={runs[name]['after_refresh']['verified_points']}", flush=True)
    for left, right in (("off-first", "on-second"), ("on-first", "off-second")):
        assert runs[left]["warmup"] == runs[right]["warmup"]
        for phase in groups.keys() - {"warmup", "primes", "recovery_seeds"}:
            assert runs[left][phase]["source_order"] == runs[right][phase]["source_order"]
    receipt = {
        "scope": "same Windows gateway, isolated real Qdrant, deterministic Mock origin/embedding/rerank",
        "gateway_sha256": binary_sha, "harness_sha256": paths.bench.digest(HARNESS),
        "flag": FLAG, "same_ordered_preheat": True, "pair_order": ["off/on", "on/off"],
        "index_refresh_ms": REFRESH_MS, "measured_complete_refresh": True,
        "new_requests": sum(run["new_miss"]["requests"] for run in runs.values()),
        "new_reuses": sum(run["new_miss"]["gateway_l3_hits"] for run in runs.values()),
        "runs": runs,
    }
    (out / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
