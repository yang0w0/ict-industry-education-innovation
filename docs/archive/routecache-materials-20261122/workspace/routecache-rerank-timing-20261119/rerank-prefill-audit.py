
from pathlib import Path
import json
import math
import re
import runpy

HERE = Path(__file__).resolve().parent
ARCHIVE = HERE.parent


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def launch_receipt():
    current = load(HERE / "phase-results.json")["cuda"]
    reference_dir = ARCHIVE / "routecache-gateway-c64-embedding-p99-20261119-123953/off/G"
    reference = load(reference_dir / "reranker-cuda.json")
    for key in ("binary_sha256", "model_sha256"):
        assert current[key] == reference[key]
    wrapper = ARCHIVE / "routecache-gateway-c64-embed-batch-20261119-122050/cuda_reranker.py"
    command = runpy.run_path(str(wrapper))["reranker_command"]
    argv = command(Path("llama-server"), Path("bge-reranker.gguf"), 19482, verbosity=3)
    log = (reference_dir / "reranker.log").read_text(encoding="utf-8")
    requested = re.search(r"n_batch \((\d+)\) > n_ubatch \((\d+)\)", log)
    effective = re.search(r"setting n_batch = n_ubatch = (\d+)", log)
    runtime = re.search(r"n_slots = (\d+), n_ctx_slot = (\d+)", log)
    assert requested and effective and runtime
    assert int(argv[argv.index("-np") + 1]) == int(runtime[1])
    assert int(argv[argv.index("-c") + 1]) == int(runtime[1]) * int(runtime[2])
    return {
        "argv": argv,
        "default_n_batch": int(requested[1]),
        "default_n_ubatch": int(requested[2]),
        "effective_n_batch": int(effective[1]),
        "effective_n_ubatch": int(effective[1]),
        "slots": int(runtime[1]),
        "context_per_slot": int(runtime[2]),
        "matched_binary_sha256": current["binary_sha256"],
        "runtime_evidence": reference_dir.relative_to(ARCHIVE).as_posix() + "/reranker.log",
        "scope": "Archived startup with the same launcher and pinned binary/model hashes as the latest C64 window.",
    }


def buckets(path):
    result = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("vllm:iteration_tokens_total_bucket{"):
            edge = float(re.search(r'\ble="([^"]+)"', line)[1])
            if edge in result:
                raise ValueError(f"multiple engine or model series in {path.name}")
            result[edge] = int(float(line.rsplit(" ", 1)[1]))
    if math.inf not in result:
        raise ValueError(f"missing terminal histogram bucket in {path.name}")
    return result


def histogram_delta(before, after):
    start, finish = buckets(before), buckets(after)
    if start.keys() != finish.keys():
        raise ValueError("iteration histogram schema changed within measurement")
    cumulative = {edge: finish[edge] - start[edge] for edge in sorted(start)}
    counts = list(cumulative.values())
    if counts[0] < 0 or counts != sorted(counts):
        raise ValueError("iteration histogram reset or invalid delta")
    return cumulative


def token_bins(cumulative):
    cuts = (128, 256, 512, 1024, math.inf)
    steps = [cumulative[cut] for cut in cuts]
    labels = ("at_most_128", "129_to_256", "257_to_512", "513_to_1024", "above_1024")
    return {
        "steps": steps[-1],
        "bins": {label: high-low for label, low, high in zip(labels, [0]+steps[:-1], steps)},
        "steps_above_512": steps[-1]-steps[2],
        "steps_above_1024": steps[-1]-steps[3],
        "fraction_above_512": (steps[-1]-steps[2])/steps[-1],
    }


def prefill_receipt():
    path = ARCHIVE / "routecache-prefill-placement-20261119-124602"
    reports = load(path / "origin-phases.json")
    c1 = load(path / "c1/summary.json")
    arms = {}
    total = None
    for arm in ("gpu2", "gpu0"):
        replicas = {}
        for gpu in range(4):
            engine = f"gpu{gpu}"
            g = path / arm / "G"
            delta = histogram_delta(g / "before" / (engine+".prom"), g / "after" / (engine+".prom"))
            if total is None:
                total = dict.fromkeys(delta, 0)
            if total.keys() != delta.keys():
                raise ValueError("iteration token bucket boundaries differ between GPUs")
            for edge, count in delta.items():
                total[edge] += count
            replica = reports[arm]["replicas"][engine]["engine_stages"]["request_prefill_time_seconds"]
            replicas[engine] = token_bins(delta) | {"prefill_count": replica["count"], "mean_prefill_ms": replica["mean_ms"]}
        arms["reranker_on_" + arm] = replicas
    c1_prefill = c1["engine_stages"]["request_prefill_time_seconds"]["mean_ms"]
    c64_prefill = arms["reranker_on_gpu2"]["gpu0"]["mean_prefill_ms"]
    return {
        "scope": "Two fixed C64 windows. Per-engine-step token total includes prefill and decode. Archive contains no per-request scheduler-step mapping.",
        "by_arm_and_replica": arms,
        "pooled": token_bins(total),
        "gpu0_prefill_ms": {"c1": c1_prefill, "c64_with_reranker_on_gpu2": c64_prefill, "difference": c64_prefill-c1_prefill},
    }


def probability(logit):
    e = math.exp(-abs(logit))
    return 1 / (1 + e) if logit >= 0 else e / (1 + e)


def score_signature(logits):
    order = sorted(range(len(logits)), key=lambda i: (-logits[i], i))
    scores = [probability(score) for score in logits]
    top = order[0]
    accepted = []
    for mask in range(1 << len(logits)):
        rival = next((i for i in order[1:] if mask & (1 << i)), None)
        accepted.append(scores[top] >= .92 and (rival is None or scores[top] - scores[rival] >= .08))
    return order, accepted


def score_replay():
    path = ARCHIVE / "routecache-d52-latency-loop-20261118/results/c64-reranker-ubh1/ubh1-disjoint-parity-recheck.safe.json"
    archive = load(path)
    groups = archive["between_raw_scores"]
    distinct = set()
    order_changes = set()
    top_changes = set()
    gate_changes = set()
    tied = set()
    worst_delta = 0.0
    comparisons = 0
    for group in groups.values():
        for row in group["probes"]:
            scores_a = row["responses"]["A"]["by_index"]
            scores_b = row["responses"]["B"]["by_index"]
            assert len(scores_a) == len(scores_b) and scores_a
            payload = row["payload_sha256"]
            distinct.add(payload)
            comparisons += 1
            worst_delta = max(worst_delta, max(abs(a-b) for a,b in zip(scores_a,scores_b)))
            if len(set(scores_a)) != len(scores_a) or len(set(scores_b)) != len(scores_b):
                tied.add(payload)
            order_a, gate_a = score_signature(scores_a)
            order_b, gate_b = score_signature(scores_b)
            if order_a != order_b:
                order_changes.add(payload)
            if order_a[0] != order_b[0]:
                top_changes.add(payload)
            if gate_a != gate_b:
                gate_changes.add(payload)
    return {
        "scope": "D52 512/1024 paired logits. Replay the score and margin gates for each allowed subset of rival candidates.",
        "threshold": .92,
        "margin": .08,
        "distinct_payloads": len(distinct),
        "comparisons_including_repeats": comparisons,
        "max_absolute_logit_delta": worst_delta,
        "payloads_with_order_change": sorted(order_changes),
        "payloads_with_top_change": sorted(top_changes),
        "payloads_with_score_gate_change": sorted(gate_changes),
        "payloads_with_logit_ties": sorted(tied),
        "limit": "Answer-identity and NEW truth are absent from the scored-probe archive. Score replay coverage is limited to these payloads.",
        "source": path.relative_to(ARCHIVE).as_posix(),
    }


if __name__ == "__main__":
    result = {"reranker_launch": launch_receipt(), "prefill_step_token_bins": prefill_receipt(), "ubatch_score_replay": score_replay()}
    (HERE/"follow-up-audit.json").write_text(json.dumps(result, indent=2, ensure_ascii=False)+"\n", encoding="utf-8")
    print(json.dumps({
        "prefill_steps": result["prefill_step_token_bins"]["pooled"],
        "score_replay": {key: value for key, value in result["ubatch_score_replay"].items()
                         if key.startswith(("distinct", "comparisons", "max_absolute", "payloads"))},
    }))
