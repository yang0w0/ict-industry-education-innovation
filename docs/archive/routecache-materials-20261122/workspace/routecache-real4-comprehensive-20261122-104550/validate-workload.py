"""Audit all generated rows and resolve AIPerf 0.13.0 with no HTTP traffic."""
from collections import Counter
from importlib.metadata import version
from pathlib import Path
import json
import os
import sys

from aiperf.cli_commands.profile import app
from aiperf.config.flags.resolver import resolve_config
from aiperf.dataset.loader.models import MooncakeTrace

import generate_workload as w

root, target = map(Path, sys.argv[1:])
assert version("aiperf") == "0.13.0"
dataset = root / "dataset"
manifest = json.loads((dataset / "workload-manifest.json").read_text())
assert all(w.file_hash(dataset / name) == expected for name, expected in manifest["sha256"].items())
seed = {a["session_id"]: a for a in w.jsonl(dataset / "warmup.jsonl")}
seen = {a["payload_sha256"] for a in seed.values()}
anchors = Counter()
counts = Counter()
domains = Counter()
runes = []
paired = set()
for i, (row, label) in enumerate(zip(w.jsonl(dataset / "requests.jsonl"), w.jsonl(dataset / "labels.jsonl"), strict=True)):
    MooncakeTrace.model_validate(row)
    payload = row["payload"]
    assert row["session_id"] == label["id"]
    sha = w.digest(payload)
    assert sha == label["payload_sha256"] and sha not in seen
    seen.add(sha)
    kind = label["kind"]
    counts[kind] += 1
    domains[label["domain"]] += 1
    anchors[label["anchor"]] += bool(label["anchor"])
    paired.add(kind == "semantic")
    if i % 2 == 1:
        assert paired == {False, True}
        paired.clear()
    assert label["input_tokens"] + payload["max_tokens"] <= 8192
    if kind == "semantic" or kind in w.HARD:
        original = seed[label["anchor"]]["payload"]
        assert payload["messages"][0] == original["messages"][0]
        assert all(payload[k] == original[k] for k in ("max_tokens", "model", "temperature", "stream_options"))
        assert len(payload["messages"]) == len(original["messages"]) == 2
        assert payload["messages"][-1] != original["messages"][-1]
        if kind == "semantic":
            value = len(payload["messages"][-1]["content"]) / len(original["messages"][-1]["content"])
            assert .82 <= value <= 1.22
            runes.append(value)
    if kind in w.BYPASS:
        assert ("tools" in payload) == (kind == "structured" and manifest["tool_supported"])
        assert (payload["temperature"] == .7) == (kind == "hot")
assert len(seed) == 72 and len(seen) == 150_072 and counts == manifest["counts"]


def resolve(trace, fixed):
    duration = "85" if fixed else "600"
    urls = [f"http://127.0.0.1:{port}" for port in (35963, 43233, 46773, 55785)]
    argv = ["--model", w.MODEL, "--endpoint-type", "chat", "--streaming", "--input-file", str(trace),
            "--custom-dataset-type", "mooncake_trace", "--dataset-sampling-strategy", "sequential",
            "--tokenizer", "builtin", "--use-server-token-count", "--use-legacy-max-tokens",
            "--export-level", "raw", "--export-http-trace", "--benchmark-duration", duration,
            "--benchmark-grace-period", "120", "--url-strategy", "round_robin",
            "--workers-max", "12" if fixed else "4", "--record-processors", "6" if fixed else "2",
            "--request-timeout-seconds", "45", "--ui", "none", "--no-gpu-telemetry", "--no-server-metrics",
            "--artifact-dir", str(root / "unissued")]
    if fixed:
        argv += ["--fixed-schedule"]
    else:
        argv += ["--no-fixed-schedule", "--concurrency", "64", "--request-count", "150000"]
    for url in urls:
        argv += ["--url", url]
    _, bound, unused = app.parse_args(argv, exit_on_error=False, print_error=False)
    cli = bound.arguments["cli_config"]
    bench = resolve_config(cli, cli.config_file).benchmark
    phases = bench.get_profiling_phases()
    phase = phases[0]
    assert not unused and len(phases) == 1
    assert str(phase.type) == ("fixed_schedule" if fixed else "concurrency")
    assert phase.concurrency == (None if fixed else 64)
    assert phase.duration == int(duration) and phase.grace_period == 120
    assert str(bench.get_default_dataset().format) == "mooncake_trace"
    assert len(cli.urls) == 4 and cli.streaming and cli.use_server_token_count
    return {"argv": argv, "timing_mode": str(phase.type), "concurrency": phase.concurrency,
            "duration_s": phase.duration, "grace_s": phase.grace_period, "workers": bench.runtime.workers,
            "record_processors": bench.runtime.record_processors}


open_path = root / "open-smoke" / "requests.jsonl"
schedule = [MooncakeTrace.model_validate(row).timestamp for row in w.jsonl(open_path)]
assert schedule == sorted(schedule) and 0 <= schedule[0] < schedule[-1] < 85_000
open_manifest = json.loads((open_path.parent / "workload-manifest.json").read_text())
rate_error = abs(len(schedule) / 85 - open_manifest["target_rps"]) / open_manifest["target_rps"]
assert rate_error <= .01
result = {"unique_measurement_payloads": sum(counts.values()), "unique_anchors": len(seed),
          "counts": counts, "domain_counts": domains, "sha256_verified": manifest["sha256"],
          "semantic_user_rune_ratio": w.summarize(runes), "one_semantic_and_one_new_per_adjacent_pair": True,
          "aiperf_version": version("aiperf"), "http_dispatch": False,
          "closed_config": resolve(dataset / "requests.jsonl", False),
          "open_config": resolve(open_path, True), "open_generated_target_rps": open_manifest["target_rps"],
          "open_generated_trajectory_rps": len(schedule) / 85, "open_schedule_rate_rounding_error": rate_error}
w.dump(target, result)
print(json.dumps({k: result[k] for k in ("unique_measurement_payloads", "unique_anchors", "aiperf_version",
                                         "open_generated_trajectory_rps", "open_schedule_rate_rounding_error")}))
