import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import sys
import time


PINS = {
    "common.py": "bbdcdf48d05f983f5eb0cc94305c9f9a220b9a048905c997fdd93c3c49dc3c70",
    "rollout.py": "e757ab266a09b40af330b25bff0b4d95bb35a6a23dbbc1f3b4c3bb4dcef77117",
    "analyze_requests.py": "cb3368a3dfbfe981bcc21dfcf1e1aa600b63c774f08b5ba08ea719566473e5fd",
}
TTFT_GATE = 0.60
TPOT_GATE = 0.70
WARM_WIDTHS = (1, 2, 4, 8, 16)
JIT_WARNING = re.compile(r"Triton kernel JIT compilation during inference", re.I)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def insert_runner_hooks(path):
    text = path.read_text(encoding="utf-8")
    start_gateway = """        if not direct:
            start_gateway(folder,stack)
            hosts.append(("gateway",gateway))
"""
    warm_start = """        if not direct:
            rows.extend(warm(gateway,seed) for seed in seeds)
"""
    warm_end = """        dump(folder/"seeds.json",rows)
"""
    before = '        snapshot(folder,"before",hosts)\n'
    after = '            snapshot(folder,"after",hosts)\n'
    assert all(text.count(s) == 1 for s in (start_gateway, warm_start, warm_end, before, after))
    text = text.replace(start_gateway, """        start_gateway(folder,stack)
        hosts.append(("gateway",gateway))
""")
    offset = text.index(warm_start)
    end = text.index(warm_end, offset)
    seed_block = text[offset + len("        if not direct:\n"):end]
    seed_block = "".join(line[4:] if line.startswith("    ") else line
                         for line in seed_block.splitlines(keepends=True))
    text = text[:offset] + seed_block + text[end:]
    text = text.replace(before, "        warm_origins(folder,urls)\n        await_idle()\n" +
                        before + '        jit_boundary(folder,"before")\n')
    text = text.replace(after, after + '            jit_boundary(folder,"after")\n')
    path.write_text(text, encoding="utf-8")


def warm_inference(runner, inputs, labels, folder, urls):
    ordered = sorted(labels, key=lambda key: labels[key]["sequence"])
    ids = ordered[:sum(WARM_WIDTHS)]
    if len(ids) != sum(WARM_WIDTHS):
        raise RuntimeError("too few frozen inputs for preheat")

    def verify(job):
        index, key = job
        reply, _ = runner.request(urls[index] + "/v1/chat/completions", inputs[key], timeout=45)
        frames = [line[6:] for line in reply.splitlines() if line.startswith("data: ")]
        objects = [json.loads(frame) for frame in frames if frame != "[DONE]"]
        answer = "".join(choice.get("delta", {}).get("content") or "" for frame in objects
                         for choice in frame.get("choices", [])).strip()
        if not frames or frames[-1] != "[DONE]" or answer != labels[key]["expected"]:
            raise RuntimeError(f"GPU{index} engine preheat failed on {key}")
        return index, key

    offset = 0
    rounds = []
    with ThreadPoolExecutor(max_workers=64) as executor:
        for width in WARM_WIDTHS:
            ids_for_round = ids[offset:offset + width]
            jobs = [(gpu, key) for gpu in range(len(urls)) for key in ids_for_round]
            verified = list(executor.map(verify, jobs))
            runner.await_idle()
            rounds.append({"per_replica_concurrency": width, "session_ids": ids_for_round,
                           "verified_by_replica": Counter(gpu for gpu, _ in verified)})
            offset += width
    runner.dump(folder / "warm-control.json", {"windows": rounds, "correct": len(urls) * len(ids)})


def measure_jit(common, log_paths):
    begin = {}

    def capture(folder, stage):
        rows = {}
        for gpu, path in log_paths.items():
            with path.open("rb") as stream:
                status = os.fstat(stream.fileno())
                if stage == "before":
                    assert status.st_size > 0
                    begin[gpu] = (status.st_ino, status.st_size)
                    rows[str(gpu)] = {"offset": status.st_size}
                    continue
                inode, offset = begin[gpu]
                assert status.st_ino == inode and status.st_size >= offset
                stream.seek(offset)
                text = stream.read(status.st_size - offset).decode("utf-8", errors="replace")
                rows[str(gpu)] = {"offset_start": offset, "offset_end": status.st_size,
                                  "triton_inference_jit_warnings": len(JIT_WARNING.findall(text))}
        common.save(folder / f"jit-{stage}.json", {"time_ns": time.time_ns(), "engines": rows})

    return capture


def measure(common, req, labels, inputs, name, arm, expected, baseline, log_paths):
    common.asset_check()
    common.guard()
    before = common.snapshots(expected, log_paths if expected == 512 else None)
    assert common.stable_config(before) == common.stable_config(baseline)
    window = common.arm_root(name, 64)
    insert_runner_hooks(window / "run.py")
    common.save(window / "before-engines.json", before)
    spec = importlib.util.spec_from_file_location("window_" + name, window / "run.py")
    runner = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(window))
    try:
        spec.loader.exec_module(runner)
    finally:
        sys.path.pop(0)
    runner.warm_origins = lambda folder, urls: warm_inference(runner, inputs, labels, folder, urls)
    runner.jit_boundary = measure_jit(common, log_paths)
    common.stamp(f"START {name} {arm} C64 {expected}")
    runner.run_arm(arm)
    after = common.snapshots(expected, log_paths if expected == 512 else None)
    assert before == after, f"{name}: vLLM fleet changed within arm"
    common.guard()
    common.save(window / "after-engines.json", after)
    req.root = window
    records, full = req.analyze(arm, labels, inputs)
    if not full["native"]["is_complete"] or full["native"]["request_count"]["avg"] != len(records):
        raise RuntimeError(f"{name}: incomplete native export")
    if any(full["audit"].values()) or len({row["session_id"] for row in records}) != len(records):
        raise RuntimeError(f"{name}: per-request join or frozen payload mismatch {full['audit']}")
    if arm == "G" and full["gateway_phases"]["ALL"]["n"] != len(records):
        raise RuntimeError(f"{name}: missing gateway receipts")
    if Counter(row["cohort"] for row in records if row["sequence"] < 100) != {"NEW": 50, "REPEAT": 50}:
        raise RuntimeError(f"{name}: first 100 not 50/50")
    if not 59 <= full["issued_sec"] <= 60.2:
        raise RuntimeError(f"{name}: not a full 60 s issue window ({full['issued_sec']:.3f})")
    path = window / arm
    warm = common.read(path / "warm-control.json")
    assert warm["correct"] == 124 and len(common.read(path / "seeds.json")) == 4
    jit = common.read(path / "jit-after.json")["engines"]
    fields = ("session_id", "sequence", "cohort", "path", "origin", "success", "answer_ok",
              "exact_integer", "backend", "ttft_ms", "tpot_ms", "output_tokens", "start", "end")
    with (path / "requests-analysis.jsonl").open("w", encoding="utf-8") as output:
        for row in sorted(records, key=lambda item: item["sequence"]):
            export = {key: row[key] for key in fields}
            output.write(json.dumps(export, separators=(",", ":")) + "\n")
    summary = {"name": name, "arm": arm, "budget": expected, "requests": len(records),
               "successful": full["groups"]["ALL"]["success"], "exact_integer": full["groups"]["ALL"]["exact_integer"],
               "ttft_ms": full["groups"]["ALL"]["ttft_ms"], "origins": full["groups"]["ORIGIN"]["requests"],
               "rps": full["native"]["request_throughput"]["avg"], "issue_span_s": full["issued_sec"],
               "wall_peak": full["peak"], "backend_mix": full["backend_cohort"],
               "new_reuse": sum(row["cached"] and row["cohort"] == "NEW" for row in records) if arm == "G" else 0,
               "engine_prefill_n": int(sum(req.total(full["counter_deltas"][f"gpu{i}"], "vllm:request_prefill_time_seconds_count") for i in range(4))),
               "jit": jit, "jit_count": sum(k["triton_inference_jit_warnings"] for k in jit.values()),
               "warm": warm, "kv_gpu_blocks": [r["kv_gpu_blocks"] for r in before]}
    common.save(path / "summary.json", summary)
    common.stamp(f"DONE {name} n={len(records)} p99={summary['ttft_ms']['p99']:.3f} jit={summary['jit_count']}")
    return records, summary, before


def aligned(req, direct, gateway, ids):
    common = [(direct[sid], gateway[sid]) for sid in ids]
    paired_ttft = [pair for pair in common if all(row["success"] and row["ttft_ms"] is not None for row in pair)]
    paired_tpot = [pair for pair in common if all(row["success"] and row["origin"] and row["tpot_ms"] is not None
                                                 and row["output_tokens"] > 1 for row in pair)]
    if not paired_ttft or not paired_tpot:
        raise RuntimeError("no common valid samples")
    ttft = [req.stats(pair[i]["ttft_ms"] for pair in paired_ttft) for i in range(2)]
    tpot = [req.stats(pair[i]["tpot_ms"] for pair in paired_tpot) for i in range(2)]
    return {"ttft": ttft, "ttft_ratio": ttft[1]["p99"] / ttft[0]["p99"],
            "tpot": tpot, "tpot_ratio": tpot[1]["mean"] / tpot[0]["mean"],
            "common_ttft_inputs": len(paired_ttft), "common_origin_inputs": len(paired_tpot),
            "common_origin_cohorts": Counter(d["cohort"] for d, _ in paired_tpot),
            "common_origin_output_token_mismatches": sum(d["output_tokens"] != g["output_tokens"] for d, g in paired_tpot)}


def compare(req, measured):
    ready = {name: {row["session_id"]:row for row in pair[0]} for name, pair in measured.items()}
    common_four = set.intersection(*(set(rows) for rows in ready.values()))
    common_origins_all = {sid for sid in common_four if all(rows[sid]["origin"] for rows in ready.values())}
    out = {}
    for budget in (2048, 512):
        d, g = f"b{budget}_D", f"b{budget}_G"
        direct, gateway = ready[d], ready[g]
        same = aligned(req, direct, gateway, direct.keys() & gateway.keys())
        ds, gs = [measured[name][1] for name in (d, g)]
        ratio = gs["ttft_ms"]["p99"] / ds["ttft_ms"]["p99"]
        stable_pair = aligned(req, direct, gateway, common_origins_all)
        fixed_ttft = [req.stats(rows[sid]["ttft_ms"] for sid in common_four
                                if all(items[sid]["success"] for items in ready.values())) for rows in (direct, gateway)]
        out[str(budget)] = {"D": ds, "G": gs, "ttft_p99_ratio_all": ratio,
                            "same_input": same, "all_four_common_inputs": fixed_ttft,
                            "all_four_common_ttft_ratio": fixed_ttft[1]["p99"] / fixed_ttft[0]["p99"],
                            "all_four_common_origin_tpot": stable_pair["tpot"],
                            "all_four_common_origin_tpot_ratio": stable_pair["tpot_ratio"],
                            "ttft_gate_ms": TTFT_GATE * ds["ttft_ms"]["p99"],
                            "tpot_gate_ms_per_token": TPOT_GATE * same["tpot"][0]["mean"],
                            "ttft_gate_pass": ratio <= TTFT_GATE, "tpot_gate_pass": same["tpot_ratio"] <= TPOT_GATE}
    return out


def run(prior, root):
    for name, sha in PINS.items():
        if digest(prior / name) != sha:
            raise RuntimeError(f"prior harness checksum mismatch: {name}")
    sys.path.insert(0, str(prior))
    import common
    import analyze_requests as req

    with common.job_lock():
        common.asset_check()
        common.guard()
        baseline = common.snapshots(2048)
        root.mkdir(mode=0o700)
        (root / "data").symlink_to(prior / "data", target_is_directory=True)
        (root / "candidate-logs").mkdir()
        (root / "rollback").mkdir()
        common.root = root
        import rollout

        common.save(root / "before-engines.json", baseline)
        common.save(root / "pins.json", common.asset_check() | {"driver": digest(Path(__file__))})
        labels = {x["session_id"]: x for x in req.rows(root / "data/labels.jsonl")}
        inputs = {x["session_id"]: x["payload"] for x in req.rows(root / "data/workload.jsonl")}
        assert len(inputs) == len(labels) == 20000
        environments = {i: common.process_env(i) for i in common.gpus}
        stock_logs = {i: common.base / "logs" / f"serve-{8000+i}.log" for i in common.gpus}
        measured = {}
        touched = False
        try:
            for budget in (2048, 512):
                logs = stock_logs
                if budget == 512:
                    touched = True
                    for gpu in common.gpus:
                        rollout.start_low(gpu, baseline[gpu], environments[gpu])
                    logs = rollout.candidate_logs
                for attempt in range(2):
                    previous = None
                    pair = {}
                    for arm in ("D", "G"):
                        key = f"b{budget}_{arm}"
                        name = key if attempt == 0 else key + "_rewarm"
                        rows, record, fleet = measure(common, req, labels, inputs, name, arm, budget, baseline, logs)
                        if previous is not None and previous != fleet:
                            raise RuntimeError(f"B{budget}: same-budget engine fleet changed between D and G")
                        previous = fleet
                        pair[key] = (rows, record)
                    if not any(row["jit_count"] for _, row in pair.values()):
                        break
                    common.stamp(f"B{budget} inference JIT observed in pair {attempt + 1}")
                measured.update(pair)
        finally:
            if touched:
                rollout.restore(baseline, environments)
            else:
                common.save(root / "engines-restored.json", common.snapshots(2048))
        rollout.point_probe("restore-probe", common.gpus, 2048)
        final = common.snapshots(2048)
        assert common.stable_config(final) == common.stable_config(baseline)
        common.guard()
        common.save(root / "engines-final.json", final)
        common.save(root / "comparison.json", {"scope": "same host, four C64 AIPerf 60 s windows",
                    "order": list(measured), "thresholds": {"ttft": TTFT_GATE, "tpot": TPOT_GATE},
                    "pairs": compare(req, measured),
                    "restored_budget": 2048, "restore_health": [r["health"] for r in final],
                    "jit_clean": all(record["jit_count"] == 0 for _, record in measured.values())})
        common.stamp("PAIRED_BENCHMARK_FINISHED")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("prior", type=Path)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    run(args.prior.resolve(strict=True), args.root.resolve())
