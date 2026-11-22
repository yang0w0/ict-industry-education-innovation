"""Exact Go -json scope oracle. Missing/skipped/unexpected tests cannot pass."""
from collections import Counter
import json

PACKAGE = "maas-smart-gateway/internal/api"
ROOTS = [
    "TestCapacityObserverScalarOffAndBounds",
    "TestCapacityObserverDuplicateNotificationAndIndependentRealEntries",
    "TestCapacityObserverRealHandlerOffOnWithoutLegacyObservation",
    "TestCapacityObserverTraceNotificationsDoNotCountDo",
    "TestCapacityObserverParentTraceCanReenterSnapshot",
]
EXPECTED = ROOTS + [ROOTS[2]+"/OFF", ROOTS[2]+"/ON", ROOTS[3]+"/Success", ROOTS[3]+"/AdapterError"]


def check(text):
    passed, ran = Counter(), Counter()
    package_pass = 0
    for line in text.splitlines():
        if not line.strip(): continue
        try: event = json.loads(line)
        except (ValueError, TypeError) as error: raise ValueError("non_json_go_output") from error
        if not isinstance(event, dict): raise ValueError("malformed_go_event")
        package, action, name = event.get("Package"), event.get("Action"), event.get("Test")
        if action in ("fail", "skip", "build-fail"): raise ValueError("failed_or_skipped_event")
        if name:
            if package != PACKAGE or name not in EXPECTED: raise ValueError("unexpected_test_scope")
            if action == "run": ran[name] += 1
            if action == "pass": passed[name] += 1
        elif package == PACKAGE and action == "pass": package_pass += 1
    if package_pass != 1: raise ValueError("missing_or_duplicate_package_pass")
    if passed != Counter(EXPECTED) or ran != Counter(EXPECTED): raise ValueError("missing_duplicate_or_incomplete_tests")
    return {"valid": True, "package": PACKAGE, "roots": len(ROOTS), "test_pass_events": len(EXPECTED), "expected": EXPECTED, "skip": 0, "unexpected": 0}


def self_test():
    events = [{"Package": PACKAGE, "Test": name, "Action": action} for name in EXPECTED for action in ("run", "pass")]
    events += [{"Package": PACKAGE, "Action": "pass"}]
    encode = lambda values: "\n".join(json.dumps(v) for v in values)
    assert check(encode(events))["valid"]
    bad = [events[1:], events+[{"Package": PACKAGE, "Test": ROOTS[0], "Action": "skip"}],
           events+[{"Package": PACKAGE, "Test": ROOTS[0]+"/unfrozen", "Action": "pass"}],
           events+[{"Package": PACKAGE, "Action": "fail"}], events[:-1], events+[events[1]]]
    for values in bad:
        try: check(encode(values))
        except ValueError: pass
        else: raise AssertionError("negative accepted")
    try: check("not json")
    except ValueError: pass
    else: raise AssertionError("nonjson accepted")
    return {"kind": "synthetic_scope_oracle_only", "positive": 1, "negative": len(bad)+1, "Go": "NOT_RUN_FOR_V05"}


if __name__ == "__main__": print(json.dumps(self_test()))
