"""Only the four affected producer/EWMA children, not a broad retest."""
from collections import Counter
import json
import math

PACKAGE = "maas-smart-gateway/internal/routing"
ROOT = "TestTrustedFastCapacitySpeedSwapAndFallback"
CHILDREN = ["speed_swap_after_4_samples", "tpot_worse_after_4_samples", "speed_swap_one_sample_no_cross", "tpot_worse_one_sample_still_better"]
EXPECTED = {ROOT} | {ROOT+"/"+name for name in CHILDREN}
RUN_PATTERN = "^"+ROOT+"$/^("+"|".join(CHILDREN)+")$"


def check(text):
    run, passed = Counter(), Counter()
    starts = ends = 0
    producer_outputs = []
    for line in text.splitlines():
        if not line.strip(): continue
        event = json.loads(line)
        if event.get("Package") != PACKAGE: raise ValueError("unexpected_package")
        action, test = event.get("Action"), event.get("Test")
        if action == "start" and not test: starts += 1
        elif action == "output":
            if test and test not in EXPECTED: raise ValueError("unexpected_output_test")
            if "actual pre-Pick TPOT" in event.get("Output", ""): producer_outputs.append({"test": test, "output": event["Output"]})
        elif action == "run" and test in EXPECTED: run[test] += 1
        elif action == "pass" and test in EXPECTED:
            if not math.isfinite(event.get("Elapsed", -1)) or event.get("Elapsed", -1) < 0: raise ValueError("bad_elapsed")
            passed[test] += 1
        elif action == "pass" and not test: ends += 1
        else: raise ValueError("fail_skip_extra_or_unexpected_event")
    if run != Counter(EXPECTED) or passed != Counter(EXPECTED) or starts != 1 or ends != 1: raise ValueError("missing_duplicate_or_extra_events")
    if Counter(e["test"] for e in producer_outputs) != Counter(ROOT+"/"+name for name in CHILDREN): raise ValueError("missing_or_duplicate_actual_producer_preconditions")
    return {"valid": True, "selected_roots": 1, "selected_children": 4, "test_run_events": 5, "test_pass_events": 5, "package": PACKAGE, "expected": sorted(EXPECTED), "actual_producer_pre_Pick_outputs": producer_outputs, "scope": "four fixture corrections/controls only; previous55pass and whole-failed V03 preserved separately"}


def self_test():
    events = [{"Action": "start", "Package": PACKAGE}]
    for name in sorted(EXPECTED):
        events.append({"Action": "run", "Package": PACKAGE, "Test": name})
        if name != ROOT: events.append({"Action": "output", "Package": PACKAGE, "Test": name, "Output": "SYNTHETIC parser control actual pre-Pick TPOT not runtime\n"})
        events.append({"Action": "pass", "Package": PACKAGE, "Test": name, "Elapsed": 0})
    events.append({"Action": "pass", "Package": PACKAGE})
    def encoded(items): return "\n".join(json.dumps(e) for e in items)
    assert check(encoded(events))["test_pass_events"] == 5
    rejected = []
    def reject(name, items):
        try: check(encoded(items))
        except (ValueError, TypeError): rejected.append(name)
        else: raise AssertionError(name)
    reject("missing", events[:1]+events[3:])
    reject("duplicate", events+events[1:3])
    reject("skip", events+[{"Action": "skip", "Package": PACKAGE, "Test": ROOT}])
    reject("fail", events+[{"Action": "fail", "Package": PACKAGE}])
    reject("extra_child", events+[{"Action": "run", "Package": PACKAGE, "Test": ROOT+"/busy"}])
    reject("other_package", events+[{"Action": "pass", "Package": "other"}])
    reject("missing_producer_logs", [e for e in events if e["Action"] != "output"])
    return {"scope": "synthetic_parser_controls_not_actual_Go", "positive_events": 5, "negative_controls": rejected}


if __name__ == "__main__": print(json.dumps(self_test()))
