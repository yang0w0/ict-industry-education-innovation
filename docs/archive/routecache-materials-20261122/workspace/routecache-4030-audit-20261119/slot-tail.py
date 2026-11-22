"""Bound post-engine slot retention using the joined C64 timing archive."""

import argparse
from collections import Counter
import json
from pathlib import Path

from replay import ARCHIVE, LONG, distribution, load_trace, sha256


def audit(archive):
    root = archive / "results" / LONG
    hashes = {name: digest for digest, name in (line.split(maxsplit=1) for line in
              (root / "SHA256SUMS.txt").read_text(encoding="utf-8-sig").splitlines())}
    summary = root / "summary.json"
    if sha256(summary) != hashes[summary.name]:
        raise ValueError("Clock-witness summary hash mismatch")
    plan = json.loads(summary.read_bytes())
    clock = plan["arms"]["G"]["clock"]
    if not (clock["corroborated"] and clock["child_namespace_matches"]):
        raise ValueError("No corroborated engine/client clock for gateway observations")
    rows, *_ = load_trace(root, "G", hashes, plan["plan"]["input_rows"])
    origins = [r for r in rows if r["group"] == "origin"]
    kinds = Counter()
    spans = {k: [] for k in ("engine_terminal_to_client_done_ms", "engine_terminal_to_gateway_terminal_ms",
                             "gateway_terminal_to_finalize_ms", "engine_terminal_to_gateway_finalize_ms")}
    for row in origins:
        try:
            issue = row["monotonic_ns"]["issue"]
            end = row["engine"]["monotonic_ns"]["engine_terminal"]
            done = row["monotonic_ns"]["client_sse_done"]
            offset = row["wall_ns"]["client_issue"] - issue
            cb = row["gateway"]["callbacks"]
            terminal = cb["response_terminal"]["unix_ns"] - offset
            finalize = cb["handler_finalize"]["unix_ns"] - offset
            kind = cb["response_terminal_kind"]
            if row["coverage"]["engine_status"] != "complete_chain" or finalize < terminal:
                raise ValueError("Incomplete or inconsistent terminal stamps")
        except (KeyError, TypeError, ValueError):
            kinds["missing_or_invalid"] += 1
            continue
        kinds[kind] += 1
        values = (done - end, terminal - end, finalize - terminal, finalize - end)
        for key, value in zip(spans, values):
            spans[key].append(value / 1e6)
    observe_end = max(r["wall_ns"]["audited_terminal"] for r in rows)
    observe_begin = min(r["wall_ns"]["audited_issue"] for r in rows)
    observed_time_ms = (observe_end - observe_begin) / 1e6
    envelope = spans["engine_terminal_to_gateway_finalize_ms"]
    return dict(scope="C64 first pass. Finalizer is a late bookend for releases on ordinary successful SSE.",
                source_trace_sha256=hashes["G-requests.safe.jsonl.gz"],
                clock_witness=clock, origins=len(origins), terminal_coverage=dict(kinds),
                spans={name: distribution(values) for name, values in spans.items()},
                negative_values={name: sum(v < 0 for v in values) for name, values in spans.items()},
                ideal_open_slots_from_erasing_all_measured_finalize_envelopes=sum(max(0, v) for v in envelope) / observed_time_ms,
                observed_seconds=observed_time_ms / 1000)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive", type=Path, default=ARCHIVE)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    args.out.write_text(json.dumps(audit(args.archive), indent=2, allow_nan=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
