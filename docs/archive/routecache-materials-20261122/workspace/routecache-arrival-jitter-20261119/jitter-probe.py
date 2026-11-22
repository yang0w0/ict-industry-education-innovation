import argparse
import asyncio
from collections import Counter, defaultdict
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import random
import statistics
import time


DURATION_S = 60
LANES = 64
SEED = 20261119
MODES = ("fixed25", "uniform0-50")
GAP_MS = 15


def load_rows(path):
    with path.open(encoding="utf-8") as stream:
        return [json.loads(line) for line in stream if line.strip()]


def save(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def stats(values):
    values = sorted(values)
    if not values:
        return {"n": 0}
    return {"n": len(values), "mean": statistics.fmean(values),
            **{f"p{p}": values[math.ceil(p * len(values) / 100) - 1] for p in (50, 95, 99)}}


async def request(session, url, item, label, previous_end, delay_ms, deadline_ns):
    import aiohttp

    start = time.monotonic_ns()
    if start >= deadline_ns:
        return None
    first = last = None
    usage = None
    finish, done = "", False
    text = []
    error = None
    layer = backend = ""
    try:
        async with session.post(url, json=item["payload"]) as reply:
            reply.raise_for_status()
            layer = reply.headers.get("x-cache-layer") or reply.headers.get("x-cache-status", "")
            backend = reply.headers.get("x-backend-id", "")
            async for packet in reply.content:
                seen = time.monotonic_ns()
                if not packet.startswith(b"data:"):
                    continue
                event = packet[5:].strip()
                if event == b"[DONE]":
                    done = True
                    continue
                frame = json.loads(event)
                usage = frame.get("usage") or usage
                for choice in frame.get("choices", []):
                    finish = choice.get("finish_reason") or finish
                    content = (choice.get("delta") or {}).get("content")
                    if content:
                        first = seen if first is None else first
                        last = seen
                        text.append(content)
    except (aiohttp.ClientError, asyncio.TimeoutError, ValueError, OSError) as exc:
        error = type(exc).__name__
    end = time.monotonic_ns()
    tokens = (usage or {}).get("completion_tokens", 0)
    success = error is None and done and bool(finish) and first is not None
    return {"id": item["session_id"], "cohort": label["cohort"], "layer": layer,
            "backend": backend, "start_ns": start, "first_ns": first, "end_ns": end,
            "requested_gap_ms": delay_ms, "observed_gap_ms": None if previous_end is None else (start - previous_end) / 1e6,
            "ttft_ms": (first - start) / 1e6 if first is not None else None,
            "tpot_ms": (last - first) / (1e6 * (tokens - 1)) if first is not None and tokens > 1 else None,
            "success": success, "correct": success and "".join(text).strip() == label["expected"],
            "error": error}


async def issue(arm, mode, gateway):
    import aiohttp

    inputs = load_rows(arm / "workload.jsonl")
    labels = {item["session_id"]: item for item in load_rows(arm / "labels.jsonl")}
    assert len(inputs) == len(labels) and len({item["session_id"] for item in inputs}) == len(inputs)
    assert all(item["session_id"] in labels and item["payload"]["stream"] and
               item["payload"]["stream_options"]["include_usage"] for item in inputs)
    work = iter(inputs)
    rows = []
    exhausted = False
    connector = aiohttp.TCPConnector(limit=LANES, limit_per_host=LANES)
    timeout = aiohttp.ClientTimeout(total=45)
    async with aiohttp.ClientSession(connector=connector, timeout=timeout, trust_env=False) as session:
        start = time.monotonic_ns()
        deadline = start + DURATION_S * 10**9

        async def lane(index):
            nonlocal exhausted
            rng = random.Random(SEED + index)
            previous_end = delay = None
            while time.monotonic_ns() < deadline:
                item = next(work, None)
                if item is None:
                    exhausted = True
                    return
                row = await request(session, gateway + "/v1/chat/completions", item,
                                    labels[item["session_id"]], previous_end, delay, deadline)
                if row is None:
                    return
                rows.append(row)
                previous_end = row["end_ns"]
                delay = 25 if mode == "fixed25" else rng.uniform(0, 50)
                remaining = (deadline - time.monotonic_ns()) / 1e9
                if remaining <= delay / 1000:
                    return
                await asyncio.sleep(delay / 1000)

        await asyncio.gather(*(lane(i) for i in range(LANES)))

    if exhausted:
        raise RuntimeError("workload exhausted before the end of the issue window")
    assert rows and all(start <= row["start_ns"] < deadline for row in rows)
    return rows, start, deadline


def cluster_sizes(origins):
    by_origin = defaultdict(list)
    for row in origins:
        assert row["backend"] in {"gpu0", "gpu1", "gpu2", "gpu3"}, row["backend"]
        by_origin[row["backend"]].append(row["first_ns"])
    groups = Counter()
    close_gaps = 0
    gaps = 0
    for first_tokens in by_origin.values():
        previous, size = None, 0
        for ts in sorted(first_tokens):
            near = previous is not None and ts - previous <= GAP_MS * 10**6
            if previous is not None:
                gaps += 1
                close_gaps += near
            if near:
                size += 1
            else:
                if size:
                    groups[size] += 1
                size = 1
            previous = ts
        if size:
            groups[size] += 1
    assert sum(size * count for size, count in groups.items()) == len(origins)
    return {"gap_ms": GAP_MS, "clusters": dict(groups), "share_5plus":
            sum(size * count for size, count in groups.items() if size >= 5) / len(origins),
            "adjacent_gap_share_15ms": close_gaps / gaps}


def summarize(rows, start, deadline):
    assert len({row["id"] for row in rows}) == len(rows)
    succeeded = [row for row in rows if row["success"]]
    origins = [row for row in succeeded if row["layer"] == "MISS"]
    assert all(row["layer"] in {"MISS", "L3", "L1", "L2"} for row in succeeded)
    assert origins
    frames = [(time_ns, delta) for row in rows
              for time_ns, delta in ((row["start_ns"], 1), (row["end_ns"], -1))]
    active = peak = 0
    for _, delta in sorted(frames):
        active += delta
        peak = max(peak, active)
    assert active == 0 and peak <= LANES
    in_window = sum(min(deadline, row["end_ns"]) - row["start_ns"] for row in rows)
    last_end = max(row["end_ns"] for row in rows)
    report = {"configured_lanes": LANES, "issue_seconds": DURATION_S, "issued": len(rows),
              "issue_rps": len(rows) / DURATION_S, "origin_issue_rps": len(origins) / DURATION_S,
              "throughput_with_drain": len(succeeded) * 1e9 / (last_end - start),
              "peak_in_flight": peak, "mean_in_flight_issued_window": in_window / (deadline - start),
              "cohorts": Counter(row["cohort"] for row in rows), "success": len(succeeded),
              "correct": sum(row["correct"] for row in rows), "origins": len(origins),
              "new_reuse": sum(row["cohort"] == "NEW" and row["layer"] != "MISS" for row in succeeded),
              "observed_gap_ms": stats(row["observed_gap_ms"] for row in rows if row["observed_gap_ms"] is not None),
              "requested_gap_ms": stats(row["requested_gap_ms"] for row in rows if row["requested_gap_ms"] is not None),
              "ttft_ms": stats(row["ttft_ms"] for row in succeeded),
              "origin_ttft_ms": stats(row["ttft_ms"] for row in origins),
              "origin_tpot_ms": stats(row["tpot_ms"] for row in origins if row["tpot_ms"] is not None),
              "origins_by_backend": Counter(row["backend"] for row in origins)}
    report.update(cluster_sizes(origins))
    return report


def compare(windows):
    first, second = [{row["id"]: row for row in load_rows(w / "G/requests.jsonl")} for w in windows]
    paired = [(row, second[key]) for key, row in first.items()
              if key in second and row["success"] and second[key]["success"]]
    both_origins = [(a, b) for a, b in paired if a["layer"] == b["layer"] == "MISS"]
    both_tpot = [(a, b) for a, b in both_origins if a["tpot_ms"] is not None and b["tpot_ms"] is not None]
    assert paired and both_tpot
    return {"common_input_ttft_ms": [stats(pair[i]["ttft_ms"] for pair in paired) for i in (0, 1)],
            "common_origin_ttft_ms": [stats(pair[i]["ttft_ms"] for pair in both_origins) for i in (0, 1)],
            "common_origin_tpot_ms": [stats(pair[i]["tpot_ms"] for pair in both_tpot) for i in (0, 1)],
            "common_origin_by_cohort": Counter(a["cohort"] for a, _ in both_origins)}


def run_pair(baseline, out):
    script = Path(__file__).resolve()
    spec = importlib.util.spec_from_file_location("prior_benchmark", baseline / "common.py")
    common = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(common)
    with common.job_lock():
        common.asset_check()
        common.guard()
        out.mkdir(mode=0o700)
        for name in ("data", "engine-baseline.json"):
            (out / name).symlink_to(baseline / name, target_is_directory=name == "data")
        common.root = out
        setup = common.arm_root

        def setup_jitter(name, concurrency):
            folder = setup(name, concurrency)
            source = folder / "run.py"
            original = source.read_text(encoding="utf-8")
            start = original.index("        targets=urls if direct else [gateway]\n")
            end = original.index("        command=[str(x) for x in command]\n", start)
            command = ("        command=[root/'.aiperf/bin/python', '-B', "
                       + repr(str(script)) + f", 'window', {name!r}, root, gateway]\n")
            patched = original[:start] + command + original[end:]
            check = 'folder/"aiperf"/"profile_export_aiperf.json"'
            assert patched.count(check) == 1
            source.write_text(patched.replace(check, 'folder/"window.json"'), encoding="utf-8")
            return folder

        common.arm_root = setup_jitter
        windows = [common.measure(mode, 2048, LANES) for mode in MODES]
        same_engines = [
            (r["api_pid"], r["engine_pid"], r["kv_gpu_blocks"])
            for folder in windows for r in common.read(folder / "before-engines.json")
        ]
        assert same_engines[:4] == same_engines[4:]
        result = {"scope": "same-host gateway-only diagnostic, fixed order, no vLLM restart",
                  "implementation": "aiohttp closed-loop driver, monotonic clock",
                  "order": MODES, "seed": SEED, "budget": 2048, "four_engines_unchanged": True,
                  "frozen_inputs": common.asset_check(), "driver_sha256": hashlib.sha256(script.read_bytes()).hexdigest(),
                  "windows": [common.read(folder / "G/window.json") for folder in windows],
                  "paired": compare(windows)}
        save(out / "result.json", result)


def main():
    parser = argparse.ArgumentParser()
    actions = parser.add_subparsers(dest="action", required=True)
    pair = actions.add_parser("pair")
    pair.add_argument("baseline", type=Path)
    pair.add_argument("out", type=Path)
    window = actions.add_parser("window")
    window.add_argument("mode", choices=MODES)
    window.add_argument("arm", type=Path)
    window.add_argument("gateway", choices=["http://127.0.0.1:19490"])
    args = parser.parse_args()
    if args.action == "pair":
        run_pair(args.baseline.resolve(strict=True), args.out.resolve())
    else:
        rows, start, deadline = asyncio.run(issue(args.arm, args.mode, args.gateway))
        with (args.arm / "G/requests.jsonl").open("w", encoding="utf-8") as stream:
            for row in sorted(rows, key=lambda r: r["start_ns"]):
                stream.write(json.dumps(row, separators=(",", ":")) + "\n")
        save(args.arm / "G/window.json", summarize(rows, start, deadline))


if __name__ == "__main__":
    main()
