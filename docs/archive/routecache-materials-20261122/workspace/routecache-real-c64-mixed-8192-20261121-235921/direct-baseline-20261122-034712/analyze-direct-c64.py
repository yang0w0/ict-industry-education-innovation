import argparse
from collections import Counter
import csv
import json
from pathlib import Path

from analyze_gateway_c64 import ROOT, load_truth, read, summarize_arm


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--reference", type=Path, required=True)
    reference = parser.parse_args().reference
    existing = read(reference / "gateway-result.json")
    baseline, used = summarize_arm("direct", *load_truth())
    with (reference / "gateway/requests-verified.csv").open(encoding="utf-8", newline="") as f:
        gateway_inputs = Counter(row["payload_sha256"] for row in csv.DictReader(f))
    gateway = existing["gateway"]
    changes = {}
    for name, baseline_value, gateway_value in (
        ("rps", baseline["rps"], gateway["rps"]),
        ("ttft_p99", baseline["ttft_ms"]["p99"], gateway["ttft_ms"]["p99"]),
        ("full_tpot_avg", baseline["full_tpot_ms"]["avg"], gateway["full_tpot_ms"]["avg"]),
        ("full_tpot_p99", baseline["full_tpot_ms"]["p99"], gateway["full_tpot_ms"]["p99"]),
    ):
        changes[name] = 100 * (gateway_value / baseline_value - 1)
    result = {"deployment": read(ROOT / "deployment.json"), "preflight": read(ROOT / "preflight.json"),
              "direct": baseline, "reference_gateway": gateway,
              "matched_input_occurrences": sum((used & gateway_inputs).values()),
              "comparison_type": "separate 600s runs on the same server",
              "gateway_minus_direct_pct": changes}
    (ROOT / "baseline-comparison.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"direct": baseline, "matched_input_occurrences": result["matched_input_occurrences"],
                      "gateway_minus_direct_pct": changes}, ensure_ascii=False))


if __name__ == "__main__":
    main()
