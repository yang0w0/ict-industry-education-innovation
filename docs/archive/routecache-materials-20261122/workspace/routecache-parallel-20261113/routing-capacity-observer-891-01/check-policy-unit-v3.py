"""Exact selected test events; cmd/gateway compilation has no selected roots."""
from collections import Counter
import json
import math

ROUTING = "maas-smart-gateway/internal/routing"
API = "maas-smart-gateway/internal/api"
CMD = "maas-smart-gateway/cmd/gateway"
NEW_ROOTS = ["TestTrustedFastCapacityRejectsUnknownMode", "TestTrustedFastCapacityDefaultShadowAndIdentitySwap", "TestTrustedFastCapacitySpeedSwapAndFallback", "TestTrustedFastCapacityEvidenceRejectsUnknownAndStaleZero", "TestTrustedFastCapacityDoesNotRetagCleanGeneration", "TestTrustedFastCapacitySharedEndpointAliases", "TestTrustedFastCapacityDecodeGuardVetoAndRealSettlement", "TestTrustedFastCapacityAtomicRateFallback"]
ROUTING_OLD = ["TestCapacityObserverCountsOnlySuccessfulAdmissionAndKeepsCancel", "TestCapacityObserverOffOnPreservesDecisionAndLease", "TestCapacityObserverSpeedSwapAndSaturatedFastNode"]
API_ROOTS = ["TestCapacityObserverScalarNoDoRetryMissingAndFrozen", "TestCapacityObserverScalarOffAndBounds", "TestCapacityObserverDuplicateNotificationAndIndependentRealEntries", "TestCapacityObserverRealHandlerOffOnWithoutLegacyObservation", "TestCapacityObserverTraceNotificationsDoNotCountDo", "TestCapacityObserverParentTraceCanReenterSnapshot"]
EXPECTED = {(ROUTING, name) for name in NEW_ROOTS+ROUTING_OLD} | {(API, name) for name in API_ROOTS}
EXPECTED |= {(ROUTING, NEW_ROOTS[1]+"/"+side+"/"+mode) for side in ("left", "right") for mode in ("default", "off", "shadow", "enforce")}
EXPECTED |= {(ROUTING, NEW_ROOTS[2]+"/"+scenario) for scenario in ("busy", "missing_sample", "stale_decode", "cancelled", "old_API_no_context", "identity_change", "speed_swap", "tpot_worse")}
EXPECTED |= {(ROUTING, NEW_ROOTS[3]+"/"+scenario) for scenario in ("missing", "generation", "sample_invalid", "stale", "clock", "counter", "queue", "local_busy", "noDo_admission", "manyDo_same_admission", "onlyDo_after_old_admission", "legacy_conflict", "future_latency")}
EXPECTED |= {(ROUTING, NEW_ROOTS[5]+"/"+scenario) for scenario in ("idle_alias", "alias_local_busy", "alias_noDo", "alias_onlyDo", "alias_missing_sample", "alias_mapping_changed")}
EXPECTED |= {(ROUTING, NEW_ROOTS[6]+"/"+settlement) for settlement in ("cancel", "commit_registered")}
EXPECTED |= {(API, "TestCapacityObserverRealHandlerOffOnWithoutLegacyObservation/"+arm) for arm in ("OFF", "ON")}
EXPECTED |= {(API, "TestCapacityObserverTraceNotificationsDoNotCountDo/"+arm) for arm in ("Success", "AdapterError")}


def check(text):
    started, runs, passes, ended = Counter(), Counter(), Counter(), Counter()
    outputs = {p: [] for p in (ROUTING, API, CMD)}
    outcome = {}
    for line in text.splitlines():
        if not line.strip(): continue
        event = json.loads(line)
        package, action, test = event.get("Package"), event.get("Action"), event.get("Test")
        if package not in outputs: raise ValueError("unexpected_package_or_non_test_event")
        if action == "start" and not test: started[package] += 1
        elif action == "output":
            if test and (package, test) not in EXPECTED: raise ValueError("unexpected_output_test")
            outputs[package].append(event.get("Output", ""))
        elif action == "run" and test:
            if (package, test) not in EXPECTED: raise ValueError("unexpected_test")
            runs[package, test] += 1
        elif action == "pass" and test:
            if (package, test) not in EXPECTED or not math.isfinite(event.get("Elapsed", -1)) or event.get("Elapsed", -1) < 0: raise ValueError("bad_test_pass")
            passes[package, test] += 1
        elif action in ("pass", "skip") and not test:
            if action == "skip" and (package != CMD or "[no test files]" not in "".join(outputs[CMD])): raise ValueError("package_skip_not_allowed")
            ended[package] += 1
            outcome[package] = "compiled_no_test_files_N_A" if action == "skip" else "pass"
        else: raise ValueError("failed_skipped_paused_or_unexpected_event")
    target = Counter(EXPECTED)
    packages = Counter({ROUTING: 1, API: 1, CMD: 1})
    if runs != target or passes != target or started != packages or ended != packages: raise ValueError("missing_duplicate_or_extra_selected_events")
    return {"valid": True, "selected_roots": len(NEW_ROOTS+ROUTING_OLD+API_ROOTS), "test_run_events": sum(runs.values()), "test_pass_events": sum(passes.values()), "expected": sorted([list(x) for x in EXPECTED]), "package_outcomes": outcome, "test_skips": 0, "scope": "new private source only; no inherited parent/joint/native qualification"}


def self_test():
    events = []
    for package in (ROUTING, API, CMD):
        events.append({"Action": "start", "Package": package})
        for p, name in sorted(EXPECTED):
            if p == package: events += [{"Action": "run", "Package": p, "Test": name}, {"Action": "pass", "Package": p, "Test": name, "Elapsed": 0}]
        events.append({"Action": "pass", "Package": package})
    def encoded(items): return "\n".join(json.dumps(e) for e in items)
    assert check(encoded(events))["test_pass_events"] == 58
    no_files = events[:-1]+[{"Action": "output", "Package": CMD, "Output": "?\t"+CMD+"\t[no test files]\n"}, {"Action": "skip", "Package": CMD}]
    assert check(encoded(no_files))["package_outcomes"][CMD] == "compiled_no_test_files_N_A"
    rejected = []
    def reject(name, value):
        try: check(encoded(value))
        except (ValueError, TypeError): rejected.append(name)
        else: raise AssertionError(name)
    reject("missing", events[:1]+events[3:])
    reject("duplicate", events+events[1:3])
    reject("test_skip", events+[{"Action": "skip", "Package": ROUTING, "Test": NEW_ROOTS[0]}])
    reject("fail", events+[{"Action": "fail", "Package": API}])
    reject("extra_test", events+[{"Action": "run", "Package": API, "Test": "Unselected"}])
    reject("package_skip", events[:-1]+[{"Action": "skip", "Package": CMD}])
    reject("other_package", events+[{"Action": "pass", "Package": "other"}])
    return {"scope": "synthetic_parser_only_not_actual_Go_events", "positive_events": 58, "cmd_no_test_files_positive": True, "negative_controls": rejected}


if __name__ == "__main__": print(json.dumps(self_test()))
