"""Screen archived D52 pairs for recorded inference-time JIT before using a warm comparison."""

import argparse
import json
from pathlib import Path
import sys

from replay import ARCHIVE, sha256

sys.path.insert(0, str(ARCHIVE / "acceptance"))
from jit_window import inspect_arm as inspect_jit_arm


PORTS = {str(port) for port in range(19011, 19015)}
CAMPAIGNS = ("c32-b216-mtp3-kv45-20261118-a", "c64-b216-mtp3-kv45-20261118-a")


def inspect_arm(archive_window, arm):
    return inspect_jit_arm(archive_window, arm, PORTS)


def compare(pair, windows):
    values = {}
    for role in "DG":
        try:
            values[role] = inspect_arm(windows.get(f"{pair['pair']}-{role}"), pair["arms"][role])
        except (KeyError, TypeError, ValueError) as error:
            values[role] = {"unverified": str(error)}
    if any("unverified" in v for v in values.values()):
        status = "unverified"
    else:
        d, g = (values[role] for role in "DG")
        if ((d["definitely_inside_kernel_bins"] > 0 and g["intersecting_warnings"] == 0)
                or (g["definitely_inside_kernel_bins"] > 0 and d["intersecting_warnings"] == 0)):
            status = "asymmetric_in_window_jit"
        elif d["definitely_inside_kernel_bins"] + g["definitely_inside_kernel_bins"]:
            status = "in_window_jit"
        elif d["intersecting_warnings"] + g["intersecting_warnings"]:
            status = "warning_at_window_boundary"
        else:
            status = "no_warning_in_archived_observer"
    return dict(pair=pair["pair"], original_pair_status=pair["status"], recorded_jit_status=status,
                eligible_for_warm_review=status == "no_warning_in_archived_observer",
                original_pass_vetoed=pair["status"] == "PASS" and status != "no_warning_in_archived_observer",
                arms=values)


def evaluate(archive, name):
    receipt = archive / "acceptance" / f"{name}-diagnostic.json"
    jit = archive / "analysis" / f"{name}-jit.json"
    data = json.loads(receipt.read_bytes())
    observed = json.loads(jit.read_bytes()) if jit.is_file() else {"windows": {}}
    if data["job_id"] != name:
        raise ValueError("Receipt job identity differs from the requested campaign")
    pairs = [pair for tier in data["tiers"].values() for pair in tier["pairs"]]
    known = {f"{p['pair']}-{role}" for p in pairs for role in "DG"}
    if not set(observed["windows"]).issubset(known):
        raise ValueError("JIT archive contains windows not owned by the receipt")
    return dict(job_id=name, receipt_sha256=sha256(receipt), jit_sha256=sha256(jit) if jit.is_file() else None,
                formal_acceptance=False, pairs=[compare(pair, observed["windows"]) for pair in pairs])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, default=ARCHIVE)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    output = {"scope": "Warm-comparison screening. No warning in an archived observer does not prove kernel warm parity.",
              "campaigns": [evaluate(args.archive, name) for name in CAMPAIGNS]}
    args.out.write_text(json.dumps(output, indent=2, allow_nan=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
