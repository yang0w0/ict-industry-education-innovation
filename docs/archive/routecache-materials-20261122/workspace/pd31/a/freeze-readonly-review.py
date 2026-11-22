"""Capture small read-only provenance and freeze the A baseline artifacts."""
import hashlib
import json
from pathlib import Path
import subprocess
import time

ROOT = Path(__file__).resolve().parent
REPO = Path.cwd()
PASSED_SOURCE_HASHES = {
    "tests/l3-acceptance/perf_day_baseline.py": "fa3556a79d4657550d3fbfd911faecfd81e3133f927d168ac02f404a60a23815",
    "tests/l3-acceptance/test_perf_day_baseline.py": "5d43ac9b5130d3fee387f473466b352133ff7adaa86119d126cca180cb5f2360",
}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def identity(path):
    raw = path.read_bytes()
    return {"path": str(path), "bytes": len(raw), "sha256": digest(raw)}


def write(name, obj):
    path = ROOT / name
    if path.exists():
        raise RuntimeError("refuse overwriting frozen receipt: " + str(path))
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return identity(path)


for relative, expected in PASSED_SOURCE_HASHES.items():
    if digest((REPO / relative).read_bytes()) != expected:
        raise RuntimeError("source drift since passed pure tests: " + relative)


segments = {
    "docs/interfaces/tooling.md": [(196, 215)],
    "docs/interfaces/routing.md": [(35, 61), (1516, 1558), (1699, 1730), (1995, 2014), (2023, 2044)],
    "docs/interfaces/registry.md": [(113, 127), (284, 327)],
    "docs/interfaces/collector.md": [(99, 120)],
    "docs/interfaces/mock-backend.md": [(30, 58), (64, 98)],
    "docs/interfaces/api.md": [(232, 256), (400, 412), (870, 883)],
    "docs/interfaces/tests.md": [(238, 244)],
    "docs/experiments/baseline-ledger-corrected-20261029.md": [(3, 43)],
    "docs/experiments/tail-fixes-20261029.md": [(51, 63)],
    "docs/experiments/mock-attribution-20261029.md": [(77, 86)],
    "docs/experiments/gateway-runtime-reproduction-20261030.md": [(3, 5), (76, 86), (110, 118)],
}
sources = []
for relative, spans in segments.items():
    path = REPO / relative
    raw = path.read_bytes()
    lines = raw.decode("utf-8-sig").splitlines()
    excerpts = []
    for first, last in spans:
        text = "\n".join(lines[first - 1:last]) + "\n"
        excerpts.append({"physical_first_line": first, "physical_last_line": last,
                         "normalized_excerpt_sha256": digest(text.encode("utf-8")), "text": text})
    sources.append({"repo_path": relative, "bytes": len(raw), "sha256": digest(raw), "excerpts": excerpts})

go_sources = {path.relative_to(REPO).as_posix(): digest(path.read_bytes())
              for path in sorted((REPO / "internal/routing").glob("*.go"))}
main_identity_path = ROOT.parent / "main/loadgen-evidence-identity.json"
main_identity = json.loads(main_identity_path.read_text(encoding="utf-8"))
route_binding_mismatch = {p: h for p, h in go_sources.items() if main_identity["go_sources"].get(p) != h}
if route_binding_mismatch:
    raise RuntimeError("routing workspace mismatch with main source identity")

prior_path = ROOT.parents[1] / "bm80/a/actual-source-review.json"
prior = json.loads(prior_path.read_text(encoding="utf-8"))
assert prior["completed_business_requests"] == prior["source_versions"] == 0
provenance = write("analysis-sources.json", {
    "schema": "pd31_A_readonly_sources_v1", "observed_unix_ns": time.time_ns(),
    "repo": str(REPO), "git_head": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
    "method": "Public contracts plus existing reports, physical file line excerpts; hashes only for M7 Go; no M7 implementation behavior asserted from these hashes.",
    "historical_reports_raw_recomputed": False, "native_or_HTTP": 0,
    "sources": sources, "routing_go_sources_sha256": go_sources,
    "routing_go_source_count": len(go_sources), "main_current_source_manifest": identity(main_identity_path),
    "routing_hashes_match_main_manifest": True,
    "binary_binding_limit": "Main manifest covers workspace Go source; hashing M7 does not imply loadgen links M7 or that a new Gateway was built.",
    "loadgen_identity_reference": {k: main_identity[k] for k in ("path", "bytes", "sha256", "direct_targets_present", "new_raw_flag_present")},
    "bm80_reference": dict(identity(prior_path), business=0, native_sources=0, versions=0, undispatched=80),
    "bm80_reference_limit": "Historical zero attempt only; no current native source or latency evidence.",
})

contract_path = ROOT / "baseline-contract.json"
contract = json.loads(contract_path.read_text(encoding="utf-8"))
contract["control"]["first_failure"] = "business/source/output/control/resource failure seals new dispatch for every later face; preserve real discovery time"
contract["model_contract"] = "Client literal -model and all nontransport body/trace options stay identical; registered Mock model capability and server argv must be frozen in the batch plan, not inferred by this pure helper."
contract["response_evidence"] = "Main-built optional native response-evidence gzip/index is available; C must freeze its use/cost and checked close. No proxy in D."
contract["unresolved_outside_this_helper"] = "Batch workload/Mock argv, global budget/stop integration, native evidence cost and actual Baseline qualification remain C/main responsibilities. No real performance run is authorized by this contract."
contract_path.write_text(json.dumps(contract, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

paths = [REPO / "tests/l3-acceptance/perf_day_baseline.py",
         REPO / "tests/l3-acceptance/test_perf_day_baseline.py",
         ROOT / "baseline-contract.json", ROOT / "baseline-api.md", ROOT / "baseline-unit-tests.log",
         ROOT / "routing-queue-review.md", ROOT / "analysis-sources.json", Path(__file__)]
receipt = write("baseline-freeze.json", {
    "schema": "pd31_A_baseline_freeze_v1", "time_ns": time.time_ns(),
    "files": [identity(path) for path in paths], "analysis_provenance": provenance,
    "validation": {"command": "python -m unittest -v test_perf_day_baseline", "passed": 10, "failed": 0, "skipped": 0,
                   "log": str(ROOT / "baseline-unit-tests.log"), "new_HTTP": 0, "new_services": 0,
                   "TEMP": str(ROOT / "temp"), "TMP": str(ROOT / "temp"), "TMPDIR": str(ROOT / "temp"),
                   "PYTHONDONTWRITEBYTECODE": "1", "source_unchanged_after_test": True},
    "production_changed_by_A": False, "optimization_selected": False,
    "next": "Wait for main-authorized D/G evidence and exact file assignment; helper does not grant execution.",
})
print(json.dumps({"receipt": receipt, "provenance": provenance, "routing_source_count": len(go_sources)}, ensure_ascii=False))
