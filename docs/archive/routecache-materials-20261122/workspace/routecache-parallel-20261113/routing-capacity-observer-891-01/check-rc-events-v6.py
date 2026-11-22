"""Exact two-package collector/routing Go-json scope; no skip/missing pass."""
from collections import Counter
import json

EXPECTED = {
    "maas-smart-gateway/internal/collector": ["TestCapacityObserverUsesExistingScrapeAndInvalidatesFailures"],
    "maas-smart-gateway/internal/routing": ["TestCapacityObserverCountsOnlySuccessfulAdmissionAndKeepsCancel", "TestCapacityObserverOffOnPreservesDecisionAndLease", "TestCapacityObserverSpeedSwapAndSaturatedFastNode"],
}


def check(text):
    wanted = Counter((pkg, name) for pkg, names in EXPECTED.items() for name in names)
    ran, passed, packages = Counter(), Counter(), Counter()
    for line in text.splitlines():
        if not line.strip(): continue
        try: e = json.loads(line)
        except (ValueError, TypeError) as error: raise ValueError("non_json_go_output") from error
        if not isinstance(e, dict): raise ValueError("malformed_event")
        action, pkg, name = e.get("Action"), e.get("Package"), e.get("Test")
        if action in ("skip", "fail", "build-fail"): raise ValueError("failed_or_skipped_event")
        if name:
            key = (pkg, name)
            if key not in wanted: raise ValueError("unexpected_test")
            if action == "run": ran[key] += 1
            if action == "pass": passed[key] += 1
        elif action == "pass":
            if pkg not in EXPECTED: raise ValueError("unexpected_package")
            packages[pkg] += 1
    if ran != wanted or passed != wanted: raise ValueError("missing_duplicate_or_incomplete_tests")
    if packages != Counter(EXPECTED.keys()): raise ValueError("missing_duplicate_package_pass")
    return {"valid": True, "expected": EXPECTED, "roots": 4, "test_pass_events": 4, "packages": 2, "skip": 0, "unexpected": 0}


def self_test():
    rows = [{"Package": pkg, "Test": name, "Action": action} for pkg, names in EXPECTED.items() for name in names for action in ("run", "pass")]
    rows += [{"Package": pkg, "Action": "pass"} for pkg in EXPECTED]
    encode = lambda values: "\n".join(json.dumps(v) for v in values)
    assert check(encode(rows))["valid"]
    cases = [rows[1:], rows[:-1], rows+[rows[1]], rows+[{"Action": "skip"}], rows+[{"Action": "fail"}], rows+[{"Package": next(iter(EXPECTED)), "Test": "unfrozen", "Action": "pass"}]]
    for values in cases:
        try: check(encode(values))
        except ValueError: pass
        else: raise AssertionError("negative accepted")
    try: check("malformed")
    except ValueError: pass
    else: raise AssertionError("nonjson accepted")
    return {"kind": "synthetic_scope_oracle_only", "positive": 1, "negative": 7, "Go": "NOT_RUN_FOR_V06"}


if __name__ == "__main__": print(json.dumps(self_test()))
