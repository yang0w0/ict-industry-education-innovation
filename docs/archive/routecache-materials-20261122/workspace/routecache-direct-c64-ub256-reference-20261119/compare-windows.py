"""Compare the sealed gateway run with its same-machine direct follow-up."""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys
import tarfile


GATEWAY_SHA = "9cf99c2afcf2d85a6dfd1f354a359aa7dbf0d8ab34b1ed28a720f9de26cf2a93"
NODES = [f"gpu{number}" for number in range(4)]


def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def jsonl(file):
    for line in file:
        if line.strip():
            yield json.loads(line)


def p99(values):
    ordered = sorted(values)
    return ordered[math.ceil(len(ordered) * 0.99) - 1]


def verify_window(archive, arm, report, truth, decode):
    with archive.extractfile(f"{arm}/requests-analysis.jsonl") as file:
        rows = {row["session_id"]: row for row in jsonl(file)}
    with archive.extractfile(f"{arm}/aiperf/profile_export_aiperf.json") as file:
        native = json.load(file)
    assert native["is_complete"] and not native["was_cancelled"]
    assert native["request_count"]["avg"] == len(rows) == report["first_pass_count"]
    assert len(rows) < len(truth)
    assert sorted(row["sequence"] for row in rows.values()) == list(range(len(rows)))
    seen, exact = set(), 0
    with archive.extractfile(f"{arm}/aiperf/profile_export_raw.jsonl") as file:
        for raw in jsonl(file):
            metadata = raw["metadata"]
            if metadata.get("benchmark_phase") != "profiling":
                continue
            session = metadata["conversation_id"]
            assert session not in seen
            seen.add(session)
            row, label = rows[session], truth[session]
            assert (row["sequence"], row["cohort"]) == (label["sequence"], label["cohort"])
            answer, usage, finish, done, ttft, tpot = decode(raw)
            assert (row["ttft_ms"], row["tpot_ms"], row["output_tokens"]) == (
                ttft, tpot, usage.get("completion_tokens"))
            assert row["success"] == bool(raw["status"] == 200 and finish and done
                                          and not metadata["was_cancelled"] and not raw.get("error"))
            correct = answer == label["expected"]
            assert row["exact_integer"] == correct
            exact += bool(row["success"] and correct)
    assert seen == rows.keys()
    mix = {node: Counter() for node in NODES}
    for row in rows.values():
        if row["origin"]:
            mix[row["backend"]][row["cohort"]] += 1
    for node, counter in mix.items():
        proof = report["origin_nodes"][node]
        assert proof["counts_match"]
        assert sum(counter.values()) == proof["vllm_finished"] == proof["vllm_prefill_samples"]
    return rows, {
        "requests": len(rows),
        "correct": exact,
        "cohorts": dict(Counter(row["cohort"] for row in rows.values())),
        "origin_cohorts_by_gpu": {node: dict(counts) for node, counts in mix.items()},
        "issue_span_s": report["monotonic_first_to_last_issue_s"],
        "drain_duration_s": native["benchmark_duration"]["avg"],
        "throughput_rps": native["request_throughput"]["avg"],
        "ttft_all_p99_ms": p99(row["ttft_ms"] for row in rows.values()
                               if row["success"] and row["ttft_ms"] is not None),
    }, native["aiperf_version"]


def ratio(direct, gateway):
    return {"D": direct, "G": gateway, "G_over_D": gateway / direct}


def comparable_command(argv, urls):
    filtered, actual_urls, index = [], [], 1
    while index < len(argv):
        arg = argv[index]
        if arg == "--url":
            actual_urls.append(argv[index + 1])
        elif arg not in {"--input-file", "--artifact-dir"}:
            filtered.append(arg)
            index += 1
            continue
        index += 2
    assert actual_urls == urls
    assert argv[argv.index("--concurrency") + 1] == "64"
    assert argv[argv.index("--benchmark-duration") + 1] in {"60", "60s"}
    return filtered


def read(archive, member):
    with archive.extractfile(member) as file:
        return json.load(file)


def compare(direct, gateway, labels, decode):
    assert digest(gateway) == GATEWAY_SHA
    with labels.open("rb") as file:
        truth = {label["session_id"]: label for label in jsonl(file)}
    with tarfile.open(direct) as d, tarfile.open(gateway) as g:
        dr, gr = read(d, "comparison.json"), read(g, "comparison.json")
        assert dr["gateway_reference_archive_sha256"] == GATEWAY_SHA
        assert all(gr["assets"][key] == value for key, value in dr["assets"].items())
        assert digest(labels) == gr["assets"]["labels"]
        assert dr["configured_issue_s"] == gr["configured_issue_seconds"] == 60
        assert dr["peak_in_flight"] == gr["peak_in_flight"] == 64
        engine_state = read(g, "engines-before.json")
        assert engine_state == read(g, "engines-after.json")
        assert engine_state == read(d, "engines-before.json") == read(d, "engines-after.json")
        dc, gc = read(d, "D/receipt.json"), read(g, "ub256/G/receipt.json")
        assert dc["exit_code"] == gc["exit_code"] == 0
        assert comparable_command(dc["command"], [f"http://127.0.0.1:{8000+i}" for i in range(4)]) == (
            comparable_command(gc["command"], ["http://127.0.0.1:19490"]))
        direct_rows, ds, dv = verify_window(d, "D", dr, truth, decode)
        gateway_rows, gs, gv = verify_window(g, "ub256/G", gr, truth, decode)
    assert dv == gv
    shared = [(direct_rows[sid], row) for sid, row in gateway_rows.items()
              if sid in direct_rows and row["success"] and direct_rows[sid]["success"]]
    origins = [(dx, gx) for dx, gx in shared if dx["origin"] and gx["origin"]
               and dx["tpot_ms"] is not None and gx["tpot_ms"] is not None]
    return {
        "direct_archive_sha256": digest(direct),
        "gateway_archive_sha256": GATEWAY_SHA,
        "aiperf_version": dv,
        "engine_pids": [{"api": item["api_pid"], "engine": item["engine_pid"]} for item in engine_state],
        "D": ds,
        "G": gs,
        "successful_shared_inputs": len(shared),
        "common_origin_samples_with_tpot": len(origins),
        "common_origin_cohorts": dict(Counter(dx["cohort"] for dx, _ in origins)),
        "common_origin_output_token_count_differences": sum(
            dx["output_tokens"] != gx["output_tokens"] for dx, gx in origins),
        "ttft_all_p99_ms": ratio(ds["ttft_all_p99_ms"], gs["ttft_all_p99_ms"]),
        "ttft_shared_input_p99_ms": ratio(
            *(p99(pair[i]["ttft_ms"] for pair in shared if pair[i]["ttft_ms"] is not None)
              for i in (0, 1))),
        "common_origin_tpot_mean_ms": ratio(
            *(statistics.fmean(pair[i]["tpot_ms"] for pair in origins) for i in (0, 1))),
        "common_origin_tpot_p99_ms": ratio(
            *(p99(pair[i]["tpot_ms"] for pair in origins) for i in (0, 1))),
        "throughput_rps": ratio(ds["throughput_rps"], gs["throughput_rps"]),
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("direct", "gateway", "labels", "analyzer_directory"):
        cli.add_argument(name, type=Path)
    args = cli.parse_args()
    sys.path.insert(0, str(args.analyzer_directory.resolve(strict=True)))
    from analyze_requests import decode
    print(json.dumps(compare(args.direct, args.gateway, args.labels, decode), indent=2))
