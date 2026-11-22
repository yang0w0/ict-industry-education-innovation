"""Collector-only corrected fixture + preserved negative controls scope."""
from collections import Counter
import json

PACKAGE = "maas-smart-gateway/internal/collector"
ROOTS = ["TestCapacityObserverUsesExistingScrapeAndInvalidatesFailures", "TestCapacityObserverRejectsMissingOrWrongModelLabels"]
EXPECTED = ROOTS+[ROOTS[1]+"/UnlabelledV06", ROOTS[1]+"/WrongModel"]


def check(text):
    run, passed = Counter(), Counter()
    packages = 0
    for line in text.splitlines():
        if not line.strip(): continue
        try: event = json.loads(line)
        except (ValueError, TypeError) as error: raise ValueError("non_json_output") from error
        if not isinstance(event, dict): raise ValueError("malformed_event")
        action, pkg, name = event.get("Action"), event.get("Package"), event.get("Test")
        if action in ("skip", "fail", "build-fail"): raise ValueError("failed_or_skipped_event")
        if name:
            if pkg != PACKAGE or name not in EXPECTED: raise ValueError("unexpected_test")
            if action == "run": run[name] += 1
            if action == "pass": passed[name] += 1
        elif action == "pass":
            if pkg != PACKAGE: raise ValueError("unexpected_package")
            packages += 1
    if run != Counter(EXPECTED) or passed != Counter(EXPECTED) or packages != 1: raise ValueError("missing_duplicate_or_incomplete")
    return {"valid": True, "package": PACKAGE, "roots": 2, "test_pass_events": 4, "expected": EXPECTED, "skip": 0, "unexpected": 0}


def self_test():
    rows = [{"Package": PACKAGE, "Test": name, "Action": action} for name in EXPECTED for action in ("run", "pass")]+[{"Package": PACKAGE, "Action": "pass"}]
    encode = lambda values: "\n".join(json.dumps(v) for v in values)
    assert check(encode(rows))["valid"]
    bad = [rows[1:], rows[:-1], rows+[rows[1]], rows+[{"Action": "fail"}], rows+[{"Action": "skip"}], rows+[{"Package": PACKAGE, "Test": "unfrozen", "Action": "pass"}]]
    for values in bad:
        try: check(encode(values))
        except ValueError: pass
        else: raise AssertionError("negative accepted")
    try: check("malformed")
    except ValueError: pass
    else: raise AssertionError("non_json accepted")
    return {"kind": "synthetic_scope_oracle_only", "positive": 1, "negative": 7, "Go": "NOT_RUN_C07"}


if __name__ == "__main__": print(json.dumps(self_test()))
