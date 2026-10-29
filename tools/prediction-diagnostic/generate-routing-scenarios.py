"""Write the preregistered Mock routing screen catalogue deterministically."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


SEEDS = (20261021, 20261023)
SCENARIOS = [
    {"id": "homogeneous-none-low", "class": "no-opportunity", "base_ms": [120, 120], "tpot_ms": [8, 8], "batch": ["none", "none"], "load": "low", "outputs": [16, 64], "telemetry": "fresh"},
    {"id": "mild-legacy-near-knee", "class": "congestion", "base_ms": [120, 140], "tpot_ms": [8, 9], "batch": ["weak", "legacy"], "load": "near-saturation", "outputs": [16, 128], "telemetry": "fresh"},
    {"id": "strong-reversed-knee", "class": "congestion", "base_ms": [120, 170], "tpot_ms": [8, 10], "batch": ["legacy", "alternative-knee"], "load": "near-saturation", "outputs": [16, 128], "telemetry": "fresh"},
    {"id": "hotspot-burst-recovery", "class": "congestion", "base_ms": [120, 160], "tpot_ms": [8, 10], "batch": ["legacy", "alternative-knee"], "queue_threshold": [8, 20], "queue_slope_ms": [80, 30], "load": "burst-recovery", "outputs": [16, 128], "telemetry": "fresh"},
    {"id": "strong-slow-reversal", "class": "congestion", "base_ms": [170, 120], "tpot_ms": [10, 8], "batch": ["alternative-knee", "legacy"], "load": "near-saturation", "outputs": [64, 128], "telemetry": "fresh"},
    {"id": "cold-start-missing-telemetry", "class": "risk", "base_ms": [120, 170], "tpot_ms": [8, 10], "batch": ["legacy", "alternative-knee"], "load": "sustained", "outputs": [16, 128], "telemetry": "missing-then-fresh"},
    {"id": "stale-telemetry-recovery", "class": "risk", "base_ms": [120, 170], "tpot_ms": [8, 10], "batch": ["legacy", "alternative-knee"], "load": "burst-recovery", "outputs": [16, 128], "telemetry": "stale-then-fresh"},
    {"id": "short-backend-anomaly", "class": "risk", "base_ms": [120, 170], "tpot_ms": [8, 10], "batch": ["legacy", "alternative-knee"], "load": "burst-recovery", "outputs": [16, 128], "telemetry": "temporary-error"},
]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    payload = {"generator": "routing-scenario-catalog-v1", "seeds": list(SEEDS), "scenario_rule": "fixed risk coverage; congestion representatives are selected by class and capacity model before observing routing outcomes", "scenarios": SCENARIOS}
    encoded = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8") + b"\n"
    (out / "scenario-catalog.json").write_bytes(encoded)
    (out / "scenario-catalog.sha256").write_text(hashlib.sha256(encoded).hexdigest() + "  scenario-catalog.json\n", encoding="ascii")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
