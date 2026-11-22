"""Validate the inference-window JIT observations shared by acceptance and diagnostics."""

from math import isfinite


def inspect_arm(observation, arm, expected_ports):
    start, end = arm.get("first_start_ns"), arm.get("last_terminal_ns")
    if type(start) is not int or type(end) is not int or start <= 0 or end <= start:
        raise ValueError("Missing or invalid issue/drain bounds")
    if not isinstance(observation, dict) or set(observation) != expected_ports:
        raise ValueError("All four engine logs must be represented")
    seconds = (end - start) / 1e9
    ports = {}
    for port, data in sorted(observation.items()):
        if not isinstance(data, dict) or set(data) != {"count", "by_kernel", "first_warning_seconds_from_issue"}:
            raise ValueError(f"Unexpected JIT record for port {port}")
        count, kernels, first = data["count"], data["by_kernel"], data["first_warning_seconds_from_issue"]
        if (type(count) is not int or count < 0 or not isinstance(kernels, dict) or not isinstance(first, dict)
                or kernels.keys() != first.keys()
                or any(type(v) is not int or v <= 0 for v in kernels.values()) or sum(kernels.values()) != count):
            raise ValueError(f"JIT count and kernel accounting disagree for port {port}")
        if any(type(t) not in (int, float) or not isfinite(t) or t < -1.001 or t > seconds + .001
               for t in first.values()):
            raise ValueError(f"Warning bin does not intersect its recorded window for port {port}")
        # A whole one-second bin inside the native window establishes an in-window warning.
        definite = sum(.0005 <= t and t + 1.0005 <= seconds for t in first.values())
        ports[port] = dict(intersecting_warnings=count, definitely_inside_kernel_bins=definite)
    return dict(ports=ports, intersecting_warnings=sum(p["intersecting_warnings"] for p in ports.values()),
                definitely_inside_kernel_bins=sum(p["definitely_inside_kernel_bins"] for p in ports.values()))
