import argparse
from collections import Counter
import hashlib
import http.client
import importlib.util
import json
import math
from pathlib import Path
import re
import sys
import tarfile
import time

import analyze_requests as req
import compare as timing
from replay import replay
from cuda_reranker import reranker_command, validate_scores


LIMITS = (256, 512)
COUNT = 100
SLOTS = 16


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def startup_context(path, requested, full=True):
    text = path.read_text(encoding="utf-8")
    slots = re.search(r"initializing, n_slots\s*=\s*(\d+), n_ctx_slot\s*=\s*(\d+)", text)
    batch = re.search(r"setting n_batch = n_ubatch = (\d+)", text)
    if not slots or tuple(map(int, slots.groups())) != (SLOTS, 256):
        raise RuntimeError("reranker startup slot shape changed")
    if not batch or int(batch[1]) != requested:
        raise RuntimeError(f"effective rerank batch does not match {requested}")
    values = {"n_slots": SLOTS, "n_ctx_slot": 256, "n_batch": requested, "n_ubatch": requested}
    if full:
        for key, expected in (("n_ctx", 4096), ("n_ctx_seq", 256),
                              ("n_batch", requested), ("n_ubatch", requested)):
            observed = re.search(r"llama_context:\s+" + key + r"\s*=\s*(\d+)", text)
            if not observed or int(observed[1]) != expected:
                raise RuntimeError(f"unexpected actual {key} for {requested}")
            values[key] = int(observed[1])
    return values


def c1_probe(runner, folder, labels, inputs):
    listed = json.loads(runner.request(runner.vector + f"/collections/{runner.collection}/points/scroll",
                        {"limit": 64, "with_payload": ["question", "evidence"], "with_vector": False})[0])
    docs = sorted({item["payload"]["question"] + "\n" + item["payload"]["evidence"]
                   for item in listed["result"]["points"]})
    if len(docs) != 4:
        raise RuntimeError(f"expected four frozen seed documents, got {len(docs)}")
    repeats = sorted((item for item in labels.values() if item["cohort"] == "REPEAT"),
                     key=lambda item: item["sequence"])[:COUNT]
    assert Counter(item["intent"] for item in repeats) == {"S1": 25, "S2": 25, "S3": 25, "S4": 25}
    cases = []
    for index, item in enumerate(repeats):
        sid = item["session_id"]
        pairs = [docs[index % 4], docs[(index + 1 + (index // 4) % 3) % 4]]
        payload = {"model": runner.cfg["cache"]["l3"]["reranker"]["model"],
                   "query": inputs[sid]["messages"][-1]["content"], "documents": pairs, "texts": pairs}
        cases.append((sid, canonical(payload)))

    runner.await_idle()
    rows = []
    connection = http.client.HTTPConnection("127.0.0.1", 19482, timeout=10)
    def post(data):
        start = time.perf_counter_ns()
        connection.request("POST", "/rerank", body=data, headers={"Content-Type": "application/json"})
        response = connection.getresponse()
        body = response.read()
        elapsed = (time.perf_counter_ns() - start) / 1e6
        if response.status != 200:
            raise RuntimeError(f"C1 rerank HTTP {response.status}")
        scored = validate_scores(json.loads(body), 2)
        return elapsed, [scored[0], scored[1]]
    try:
        for _, data in cases[:8]:
            post(data)
        for sid, data in cases:
            elapsed, scores = post(data)
            rows.append({"session_id": sid, "payload_sha256": hashlib.sha256(data).hexdigest(),
                         "serialized_bytes": len(data), "elapsed_ms": elapsed, "scores": scores})
    finally:
        connection.close()
    with (folder / "c1.jsonl").open("w", encoding="utf-8") as output:
        for row in rows:
            output.write(json.dumps(row, separators=(",", ":")) + "\n")
    stats = req.stats(row["elapsed_ms"] for row in rows)
    print(f"C1 n={len(rows)} median={stats['p50']:.3f} p99={stats['p99']:.3f}", flush=True)
    return rows, stats


def stage(out, reference, base, requested):
    root = out / f"ub{requested}"
    root.mkdir()
    for filename in ("gateway", "models", "tools", ".aiperf", "hf-cache", "embedding-batch-linux-amd64"):
        (root / filename).symlink_to(reference / "b2048" / filename)
    for filename in ("workload.jsonl", "seeds.json", "labels.jsonl"):
        (root / filename).symlink_to(reference / "data" / filename)
    (root / "gateway.json").symlink_to(out / "gateway.json")
    entry = root / "run.py"
    entry.write_bytes((Path(__file__).parent / "run.py").read_bytes())
    for name, value in (("slot-count", "16"), ("batch-mode", "off"), ("concurrency", "64"),
                        ("reranker-gpu.uuid", base.pin)):
        (root / name).write_text(value + "\n")
    spec = importlib.util.spec_from_file_location(f"rerank_ub{requested}", entry)
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    runner.reranker_command = lambda *args, **kwargs: reranker_command(*args, **kwargs) + ["-ub", str(requested)]
    runner.slot_context = lambda path, full=True: startup_context(path, requested, full)
    return root, runner


def evaluate(base, out, reference, requested, labels, inputs, startup):
    base.guard()
    assert base.snapshots(2048) == startup
    root, runner = stage(out, reference, base, requested)
    snapshot = runner.snapshot
    c1 = None
    def with_c1(folder, event, hosts):
        nonlocal c1
        if event == "before":
            c1 = c1_probe(runner, folder, labels, inputs)
        snapshot(folder, event, hosts)
    runner.snapshot = with_c1
    base.stamp(f"START ub{requested}")
    runner.run_arm("G")
    base.guard()
    assert base.snapshots(2048) == startup
    folder = root / "G"
    req.root = root
    rows, full = req.analyze("G", labels, inputs)
    if (not full["native"]["is_complete"] or full["native"]["request_count"]["avg"] != len(rows)
        or any(full["audit"].values()) or len(rows) != full["gateway_phases"]["ALL"]["n"]):
        raise RuntimeError("benchmark exports or exact payload receipts failed")
    assert Counter(row["cohort"] for row in rows if row["sequence"] < 100) == {"NEW": 50, "REPEAT": 50}
    assert full["peak"] == 64 and 59 <= full["issued_sec"] <= 60.2
    stages = timing.gateway_timing(folder, rows)
    offload = req.load(folder / "reranker-cuda.json")
    assert offload["offloaded_layers"] == 13 and offload["selected_gpu"] == base.pin
    assert offload["binary_sha256"] == "e3eb66bc51a8627dd139d7fc7014128d7cf4f7ca8eaaa691233e76697885e6ec"
    assert offload["model_sha256"] == "81d6607342e05c28f2f80019bd889d90e2145918b9766f1146f4785c961b401a"
    fields = ("session_id", "sequence", "cohort", "success", "exact_integer", "cached", "path",
              "origin", "backend", "ttft_ms", "tpot_ms", "semantic_timing", "start", "end")
    with (folder / "requests-analysis.jsonl").open("w", encoding="utf-8") as output:
        for row in sorted(rows, key=lambda r: r["sequence"]):
            output.write(json.dumps({key: row[key] for key in fields}, separators=(",", ":")) + "\n")
    lookup = stages["rpc"]["lookup"]
    result = {"configuration": req.load(folder / "reranker-slot-proof.json")["preflight_context"],
              "cuda": offload, "c1_http_ms": c1[1], "correct": full["groups"]["ALL"]["exact_integer"],
              "n": len(rows), "failures": len(rows) - full["groups"]["ALL"]["success"],
              "new_reuse": sum(x["cohort"] == "NEW" and x["cached"] for x in rows),
              "repeat_n": sum(x["cohort"] == "REPEAT" for x in rows),
              "repeat_l3": sum(x["cohort"] == "REPEAT" and x["path"] == "L3" for x in rows),
              "completed_http_ms": lookup["completed_elapsed_ms"], "rpc_statuses": lookup["statuses"],
              "l3_lookup_ms": stages["l3_lookup_ms_integer_log"], "timeouts": stages["timeouts"],
              "go_rerank_work_ms": stages["go_rerank_work_ms"],
              "ttft_ms": full["groups"]["ALL"]["ttft_ms"],
              "rps": full["native"]["request_throughput"]["avg"],
              "native_duration_s": full["native"]["benchmark_duration"]["avg"]}
    base.save(folder / "summary.json", result)
    base.stamp(f"DONE ub{requested} n={len(rows)} RPC_P99={result['completed_http_ms'].get('p99')}")
    return rows, result, c1[0]


def compare_cases(arms):
    left, right = ({row["session_id"]: row for row in arm[0]} for arm in arms)
    ids = left.keys() & right.keys()
    common = [(left[sid], right[sid]) for sid in ids
              if left[sid]["success"] and right[sid]["success"]]
    both_origin = [(a,b) for a,b in common if a["origin"] and b["origin"]
                   and a["tpot_ms"] is not None and b["tpot_ms"] is not None]
    fixed_c1 = list(zip(arms[0][2], arms[1][2], strict=True))
    assert all(a["payload_sha256"] == b["payload_sha256"] for a,b in fixed_c1)
    return {"common_inputs": len(common),
            "common_ttft_ms": [req.stats(pair[i]["ttft_ms"] for pair in common) for i in range(2)],
            "common_l3_ms": [req.stats(pair[i]["semantic_timing"]["l3_ms"] for pair in common) for i in range(2)],
            "common_origin": len(both_origin),
            "common_origin_tpot": [req.stats(pair[i]["tpot_ms"] for pair in both_origin) for i in range(2)],
            "repeat_l3_transitions": {f"{a}->{b}":n for (a,b),n in
                Counter((p["path"],q["path"]) for p,q in common if p["cohort"] == "REPEAT").items()},
            "c1_same_payloads": len(fixed_c1),
            "c1_top_index_changes": sum((a["scores"][0] > a["scores"][1]) !=
                                        (b["scores"][0] > b["scores"][1]) for a,b in fixed_c1),
            "c1_max_abs_score_delta": max(abs(x - y) for a,b in fixed_c1
                                          for x,y in zip(a["scores"], b["scores"], strict=True))}


def seal(out):
    members = ["comparison.json", "engines-before.json", "engines-after.json"]
    for size in LIMITS:
        members.extend(f"ub{size}/G/{name}" for name in (
            "summary.json", "c1.jsonl", "requests-analysis.jsonl", "rpc-lookup.jsonl",
            "reranker-slot-proof.json", "receipt.json",
        ))
    archive = out / "reverse-pair-evidence.tar.gz"
    with tarfile.open(archive, "x:gz") as evidence:
        for member in members:
            evidence.add(out / member, arcname=member, recursive=False)
    return archive


def run(reference, out):
    if out.parent != reference.parent:
        raise ValueError("use a sibling of the reference directory for the new run")
    sys.path.insert(0, str(reference))
    import common as base
    with base.job_lock():
        base.guard()
        base.asset_check()
        startup = base.snapshots(2048)
        out.mkdir(mode=0o700)
        cfg = base.read(reference / "data/gateway.json")
        l3 = cfg["cache"]["l3"]
        assert l3["rerank_candidates"] == 2 and l3["max_concurrent_queries"] == 16
        assert (l3["score"]["threshold"], l3["score"]["margin"]) == (0.92, 0.08)
        cfg["metrics"].setdefault("latency_phases", {})["enabled"] = True
        base.save(out / "gateway.json", cfg)
        labels = {row["session_id"]: row for row in req.rows(reference / "data/labels.jsonl")}
        inputs = {row["session_id"]: row["payload"] for row in req.rows(reference / "data/workload.jsonl")}
        base.save(out / "engines-before.json", startup)
        try:
            arms = [evaluate(base, out, reference, budget, labels, inputs, startup) for budget in LIMITS]
            result = {"scope": "GPU2, G-only C64 60 s, ub256 then ub512",
                      "order": LIMITS, "same_vllm_2048": True, "assets": base.asset_check(),
                      "windows": [arm[1] for arm in arms], "paired": compare_cases(arms)}
            base.save(out / "comparison.json", result)
        finally:
            base.guard()
            final = base.snapshots(2048)
            assert final == startup
            base.save(out / "engines-after.json", final)
            base.stamp("GPU sidecars stopped; four vLLM 2048 origins idle")
        archive = seal(out)
        base.save(out / "verified-replay.json", replay(archive, archive))
        base.stamp("RERANK_EXPERIMENT_FINISHED")


if __name__ == "__main__":
    args = argparse.ArgumentParser()
    args.add_argument("reference", type=Path, help="existing reference root")
    args.add_argument("out", type=Path, help="new sibling result directory")
    values = args.parse_args()
    run(values.reference.resolve(strict=True), values.out.resolve())
