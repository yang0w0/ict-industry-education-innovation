"""Independently verify the three frozen four-GPU acceptance pairs from raw SSE."""
from argparse import ArgumentParser
import hashlib
import json
from pathlib import Path

from analyze_ab_tail import arm_rows, decode_api, metrics
from analyze_origin_occupancy import records, unique


CONFIG_SHA = "6956a8b3c6b6e87373ead09b559032c550b249b0eeb9f8f734e2a7a3267d55a8"
BINARY_SHA = "5be92e8f444dfa06fc836f6e5b50bed0aa71137dfbc2608ca5ee03fd0bd28dd7"
PLAN = (
    ("D/G", "native-blend", "native-blend-comparison.safe.json"),
    ("G/D", "blend-confirm-blend0-2", "blend-confirm-blend0-2-comparison.safe.json"),
    ("D/G", "blend-confirm-blend0-3", "blend-confirm-blend0-3-comparison.safe.json"),
)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify(root, filename, receipts, decode):
    stamp = receipts / filename
    receipt = json.loads(stamp.read_bytes())
    if not (receipt["engine_identity_preserved"] and receipt["loopback_ports_clean"]):
        raise ValueError("same-engine and final port checks must pass")
    if (receipt["gateway_binary_sha256"] != BINARY_SHA
            or receipt["configurations"]["blend0"]["exact_sha256"] != CONFIG_SHA
            or digest(root/"blend0.json") != CONFIG_SHA):
        raise ValueError("the pair ran a different gateway/configuration")
    for path, name in (("workload.jsonl", "workload_sha256"), ("labels.jsonl", "labels_sha256")):
        if digest(root/path) != receipt[name]:
            raise ValueError("frozen input digest mismatch")
    label_rows = unique(((row["session_id"], row) for row in records(root/"labels.jsonl")), "label")
    d_rows = arm_rows(root/"D", label_rows, decode, gateway=False)
    g_rows = arm_rows(root.parent/(root.name+"-blend0")/"ub256/G", label_rows, decode, gateway=True)
    for name, rows in (("D", d_rows), ("blend0", g_rows)):
        arm = receipt["arms"][name]
        if arm["requests"] != arm["correct_wire"] or arm["correct_wire"] != len(rows) or arm["new_false_reuse"]:
            raise ValueError("first-pass correctness, coverage or NEW reuse failed")
    shared = d_rows.keys() & g_rows.keys()
    observed = metrics({"direct": d_rows, "gateway": g_rows}, shared)
    expected = receipt["arms"]["blend0"]["against_D"]
    direct_ttft, gateway_ttft = observed["ttft_p99_ms"].values()
    direct_tpot, gateway_tpot = observed["common_tpot_average_ms"].values()
    if (len(shared) != expected["shared"] or observed["common_tpot_n"] != expected["common_origin_with_tpot"]
            or [direct_ttft, gateway_ttft] != expected["ttft_p99_ms"]
            or max(abs(direct_tpot-expected["origin_mean_tpot_ms"][0]),
                   abs(gateway_tpot-expected["origin_mean_tpot_ms"][1])) > 1e-9):
        raise ValueError("raw stream recomputation differs from pair receipt")
    if observed["common_tpot_output_tokens_differ"]:
        raise ValueError("matched origins produced different native output token counts")
    ttft_pass = gateway_ttft <= direct_ttft * .70
    tpot_pass = gateway_tpot <= direct_tpot * .80
    if [ttft_pass, tpot_pass] != [expected["ttft_pass"], expected["tpot_pass"]]:
        raise ValueError("performance gates differ from the receipt")
    return {
        "receipt": filename, "receipt_sha256": digest(stamp),
        "workload_sha256": receipt["workload_sha256"], "labels_sha256": receipt["labels_sha256"],
        "shared": len(shared), "common_origins": observed["common_tpot_n"],
        "direct_correct": len(d_rows), "gateway_correct": len(g_rows), "new_false_reuse": 0,
        "ttft_p99_ms": [direct_ttft, gateway_ttft], "tpot_mean_ms": [direct_tpot, gateway_tpot],
        "ttft_reduction_pct": 100 * (1-gateway_ttft/direct_ttft),
        "tpot_reduction_pct": 100 * (1-gateway_tpot/direct_tpot),
        "throughput_with_drain_rps": [receipt["arms"][name]["with_drain_rps"] for name in ("D", "blend0")],
        "ttft_pass": ttft_pass, "tpot_pass": tpot_pass,
    }


def main():
    cli = ArgumentParser(description=__doc__)
    for field in ("benchmark_parent", "receipts", "decoder", "output"):
        cli.add_argument(field, type=Path)
    args = cli.parse_args()
    decode = decode_api(args.decoder)
    results = []
    for order, slug, filename in PLAN:
        result = verify(args.benchmark_parent/f"routecache-c64-{slug}-20261119", filename, args.receipts, decode)
        result["order"] = order
        results.append(result)
    for name in ("workload_sha256", "labels_sha256"):
        if len({row[name] for row in results}) != 1:
            raise ValueError("same-input witness changed between pairs")
    data = {
        "scope": "four local Qwen replicas; AIPerf C64; three same-input 60 second pairs, including initial screening",
        "config_sha256": CONFIG_SHA,
        "gateway_binary_sha256": BINARY_SHA,
        "all_three_pass": all(row["ttft_pass"] and row["tpot_pass"] for row in results),
        "all_first_pass_answers_correct": sum(row["direct_correct"]+row["gateway_correct"] for row in results),
        "pairs": results,
    }
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(data, stream, indent=2)
        stream.write("\n")
    print(json.dumps(data))


if __name__ == "__main__":
    main()
