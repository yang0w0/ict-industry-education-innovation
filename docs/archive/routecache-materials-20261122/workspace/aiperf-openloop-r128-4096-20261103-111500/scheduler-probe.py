"""Read-only offline validation of a single-turn Mooncake fixed schedule."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from collections import Counter
from pathlib import Path

from aiperf.config.flags import CLIConfig
from aiperf.config.flags.converter import convert_cli_to_aiperf
from aiperf.dataset.loader.models import MooncakeTrace


def validate_cli(argv_without_exe_profile: list[str]) -> dict:
    """Parse the actual CLI without invoking profile or starting services."""
    from aiperf.cli_commands.profile import app
    from aiperf.config.flags.resolver import resolve_config

    _, bound, unused = app.parse_args(
        argv_without_exe_profile, exit_on_error=False, print_error=False
    )
    assert not unused, unused
    cli = bound.arguments["cli_config"]
    envelope = resolve_config(cli, cli.config_file)
    config = envelope.benchmark
    phases = config.get_profiling_phases()
    assert len(phases) == 1, "one profiling phase required"
    phase = phases[0]
    assert str(phase.type) == "fixed_schedule", phase.type
    assert phase.concurrency is None and phase.prefill_concurrency is None
    assert phase.duration is not None and phase.requests is not None
    dataset = config.get_default_dataset()
    assert str(dataset.format) == "mooncake_trace", dataset.format
    assert str(dataset.sampling) == "sequential", dataset.sampling
    assert dataset.cache_bust.target == "none", dataset.cache_bust.target
    return {
        "phase": phase.model_dump(mode="json", exclude_none=True),
        "concurrency": phase.concurrency, "prefill_concurrency": phase.prefill_concurrency,
        "workers": config.runtime.workers, "workers_min": config.runtime.workers_min,
        "input_file": str(dataset.path), "dataset_format": str(dataset.format),
        "sampling": str(dataset.sampling), "streaming": config.endpoint.streaming,
        "scope": "CLI parsed only; no services invoked, no timing fidelity proven",
    }


def probe(trace: Path, rate: int, seconds: int = 60) -> dict:
    expected = rate * seconds
    ids, bins = set(), Counter()
    payloads = hashlib.sha256()
    count = 0
    last = None
    with trace.open(encoding="utf-8-sig") as stream:
        for index, line in enumerate(stream):
            row = MooncakeTrace.model_validate_json(line)
            assert row.session_id and row.session_id not in ids, (index, "session_id")
            ids.add(row.session_id)
            assert row.payload is not None, (index, "verbatim payload required")
            assert row.payload.get("stream") is True, (index, "streaming")
            target = index * 1000.0 / rate
            assert row.timestamp is not None and math.isclose(
                row.timestamp, target, rel_tol=0, abs_tol=1e-7
            ), (index, row.timestamp, target)
            bins[int(row.timestamp // 1000)] += 1
            body = json.dumps(row.payload, ensure_ascii=False, sort_keys=True,
                              separators=(",", ":")).encode("utf-8")
            payloads.update(body + b"\n")
            count += 1
            last = row.timestamp
    assert count == expected, (count, expected)
    assert all(bins[i] == rate for i in range(seconds)), bins
    config = convert_cli_to_aiperf(CLIConfig(
        model_names=["DeepSeek33BV3"], urls=["http://127.0.0.1:1"],
        endpoint_type="chat", streaming=True, fixed_schedule=True,
        benchmark_duration=seconds, request_count=expected,
        input_file=trace, custom_dataset_type="mooncake_trace",
        dataset_sampling_strategy="sequential", tokenizer_name="builtin",
        random_seed=2026110303,
    ))
    phase = config.benchmark.phases[0]
    assert str(phase.type) == "fixed_schedule", phase.type
    assert phase.concurrency is None and phase.prefill_concurrency is None
    with trace.open("rb") as handle:
        trace_sha256 = hashlib.file_digest(handle, "sha256").hexdigest()
    return {
        "trace": str(trace.resolve()), "planned_requests": count,
        "planned_rps": rate, "planned_duration_seconds": seconds,
        "first_timestamp_ms": 0, "last_timestamp_ms": last,
        "per_second_min": min(bins.values()), "per_second_max": max(bins.values()),
        "trace_sha256": trace_sha256,
        "canonical_payload_sequence_sha256": payloads.hexdigest(),
        "phase": phase.model_dump(mode="json", exclude_none=True),
        "concurrency": phase.concurrency, "prefill_concurrency": phase.prefill_concurrency,
        "scope": "schema and CLI configuration only; no load or timing fidelity proven",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trace", type=Path, required=True)
    parser.add_argument("--rate", type=int, required=True)
    parser.add_argument("--seconds", type=int, default=60)
    args = parser.parse_args()
    print(json.dumps(probe(args.trace, args.rate, args.seconds), ensure_ascii=False, indent=2))
