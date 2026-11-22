"""Recheck the exact preflight hard-negative requests against the four origins."""
import concurrent.futures
import json
from pathlib import Path

import native
from preflight_checks import observe, reset_prefix
import workload as w


def run(owned, stack):
    failed_receipt = native.read(native.ROOT.parent / "preflight.json")
    report = {"prefix_reset": reset_prefix(stack["origins"]), "checks": {}}
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for kind in w.HARD:
            anchor = next(a for a in w.anchor_set() if a["axis"] == kind)
            payload, expected = w.hard(anchor, anchor["batch"])
            source = failed_receipt["hard_negatives"][kind]
            assert w.digest(payload) == source["test"]["payload_sha256"]
            assert expected == source["test"]["expected"]
            results = list(pool.map(lambda port: observe(port, payload, expected), stack["origins"]))
            report["checks"][kind] = {"same_payload_sha": w.digest(payload), "expected": expected,
                                      "gateway_result": source["test"]["answer"], "origins": results,
                                      "origins_matching": sum(r["correct"] for r in results)}
            native.save(native.ROOT / "origin-control.json", report)
            native.progress("origin_control_check", kind=kind, matching=report["checks"][kind]["origins_matching"])
    report["all_direct_correct"] = all(r["origins_matching"] == 4 for r in report["checks"].values())
    native.save(native.ROOT / "origin-control.json", report)
