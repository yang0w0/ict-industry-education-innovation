import argparse
from collections import Counter
from contextlib import ExitStack
import hashlib
from itertools import product
import json
from pathlib import Path
import random

SEED = 20261121
C = 64
ROWS = 120_000
BLOCK = {"semantic_repeat": 9, "exact_repeat": 1, "new": 10}
ANCHORS = 48
MAX_CONTEXT = 8192
MAX_OUTPUT = 64

PREFIXES = (
    "请核对", "烦请核对", "请帮核对", "麻烦核对", "请帮确认", "烦请确认",
    "请帮查询", "麻烦确认", "请再核对", "请再确认", "请先确认", "能否核对",
)
QUESTIONS = (
    "的缓存保留时间是多少秒", "的缓存保留时长是多少秒", "的缓存保存时间是多少秒",
    "的缓存保存时长是多少秒", "的缓存留存时间是多少秒", "的缓存留存时长是多少秒",
    "的缓存保留期限是多少秒", "的缓存有效时间是多少秒",
)
SUFFIXES = (
    "请返回登记结果。", "请回复登记结果。", "请给出登记结果。", "请提供登记结果。",
    "请输出登记结果。", "请复述登记结果。", "请返回登记原文。", "请回复登记原文。",
    "请给出登记原文。", "请提供登记原文。", "请输出登记原文。", "请复述登记原文。",
)


def encode(record):
    return json.dumps(record, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def digest(text):
    return hashlib.sha256(encode(text).encode("utf-8")).hexdigest()


def file_digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def request(model, answer, question):
    source = ("你在根据一条合成登记记录回答问题。请逐字输出登记回复，保留全部标点，"
              "省略标签和解释。登记回复：" + answer)
    return {
        "model": model,
        "messages": [{"role": "system", "content": source}, {"role": "user", "content": question}],
        "temperature": 0, "max_tokens": MAX_OUTPUT, "stream": True,
        "stream_options": {"include_usage": True},
    }


def seed_record(model, number):
    subject = f"索引 RC{number:03d}"
    answer = f"{subject} 的缓存保留时间为 {3000+number*17} 秒。缓存到期后将重新读取源数据。"
    question = f"请查阅{subject}的缓存保留时间是多少秒？请照录登记结果。"
    payload = request(model, answer, question)
    return subject, payload, answer


def new_record(model, number):
    subject = f"档案 NZ{number:06d}"
    answer = f"{subject} 的校验间隔为 {7000+number} 秒。每次校验将检查归档副本的完整性。"
    question = f"请查询{subject}的校验间隔是多少秒？请照录登记结果。"
    return request(model, answer, question), answer


def write_row(f, record):
    f.write(encode(record) + "\n")


def generate(out, model):
    rng = random.Random(SEED)
    templates = list(product(PREFIXES, QUESTIONS, SUFFIXES))
    orders = [rng.sample(templates, len(templates)) for _ in range(ANCHORS)]
    seeds = [seed_record(model, i) for i in range(1, ANCHORS+1)]
    seed_ids = [f"seed-{i:02d}" for i in range(1, ANCHORS+1)]
    seed_digests = [digest(p) for _, p, _ in seeds]
    seen = set(seed_digests)
    counts = Counter()
    ratios = []
    with ExitStack() as files:
        warmup = files.enter_context((out / "warmup.jsonl").open("x", encoding="utf-8", newline="\n"))
        inputs = files.enter_context((out / "requests.jsonl").open("x", encoding="utf-8", newline="\n"))
        truth = files.enter_context((out / "labels.jsonl").open("x", encoding="utf-8", newline="\n"))
        for anchor, (_, payload, answer), sha in zip(seed_ids, seeds, seed_digests, strict=True):
            write_row(warmup, {"session_id": anchor, "payload": payload})
            write_row(truth, {"session_id": anchor, "kind": "warmup", "payload_sha256": sha, "expected_answer": answer})

        for block_index in range(ROWS // sum(BLOCK.values())):
            roles = [kind for kind, number in BLOCK.items() for _ in range(number)]
            rng.shuffle(roles)
            for position, kind in enumerate(roles):
                count = counts[kind]
                anchor = None
                if kind == "new":
                    payload, answer = new_record(model, count+1)
                else:
                    family = count % ANCHORS
                    subject, seed, answer = seeds[family]
                    anchor = seed_ids[family]
                    payload = seed
                    if kind == "semantic_repeat":
                        start, question, tail = orders[family][count // ANCHORS]
                        text = f"{start}{subject}{question}？{tail}"
                        ratio = len(text) / len(seed["messages"][1]["content"])
                        assert .80 <= ratio <= 1.25
                        ratios.append(ratio)
                        payload = request(model, answer, text)
                sha = digest(payload)
                if kind == "exact_repeat":
                    assert sha == seed_digests[count % ANCHORS]
                else:
                    assert sha not in seen
                    seen.add(sha)
                counts[kind] += 1
                session = f"run-{block_index*sum(BLOCK.values())+position+1:06d}"
                write_row(inputs, {"session_id": session, "payload": payload})
                write_row(truth, {"session_id": session, "kind": kind, "anchor_id": anchor,
                                  "payload_sha256": sha, "expected_answer": answer})

    assert dict(counts) == {"semantic_repeat": 54_000, "exact_repeat": 6_000, "new": 60_000}
    common = [
        "--model", model, "--endpoint-type", "chat", "--streaming",
        "--input-file", "requests.jsonl", "--custom-dataset-type", "mooncake_trace",
        "--no-fixed-schedule", "--dataset-sampling-strategy", "sequential",
        "--concurrency", str(C), "--request-count", str(ROWS),
        "--benchmark-duration", "600", "--benchmark-grace-period", "120",
        "--request-timeout-seconds", "45", "--wait-for-model-timeout", "0",
        "--tokenizer", "builtin", "--use-server-token-count", "--use-legacy-max-tokens",
        "--random-seed", str(SEED), "--workers-max", "4", "--record-processors", "2",
        "--ui", "none", "--no-gpu-telemetry", "--no-server-metrics", "--export-level", "raw",
        "--export-http-trace", "--url-strategy", "round_robin",
    ]
    plan = {
        "model_alias": model, "context_limit": MAX_CONTEXT, "max_output": MAX_OUTPUT,
        "warmup_anchors": ANCHORS, "prepared_requests": ROWS, "requests_per_mix_block": sum(BLOCK.values()),
        "mix_block": BLOCK, "mix_percent": {k: 100*n/sum(BLOCK.values()) for k, n in BLOCK.items()},
        "prepared_counts": dict(counts), "unique_payloads_including_warmup": len(seen),
        "semantic_user_length_ratio": [min(ratios), max(ratios)],
        "seed": SEED,
        "direct": {"backend_count": 4, "url_strategy": "round_robin"},
        "gateway": {"backend_count": 4, "mode": "full", "semantic_online_budget_ms": 25},
        "aiperf": {"version": "0.13.0", "concurrency": C, "dispatch_seconds_per_arm": 600,
                   "drain_seconds": 120, "max_requests_per_arm": ROWS, "argv_common": common},
        "report": ["TTFT P99", "all-request client TPOT mean and P99", "successful requests/s",
                   "per-group exact and semantic cache hits", "response correctness and failures"],
        "tpot": "First-to-last nonempty SSE content interval divided by reported completion tokens minus one",
        "sha256": {name: file_digest(out / name) for name in ("warmup.jsonl", "requests.jsonl", "labels.jsonl")},
    }
    with (out / "plan.json").open("x", encoding="utf-8", newline="\n") as f:
        json.dump(plan, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(json.dumps({"prepared": plan["prepared_counts"], "anchors": ANCHORS, "unique": len(seen),
                      "semantic_length_ratio": plan["semantic_user_length_ratio"]}))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--model", default="routecache-bench")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    generate(args.out, args.model)


if __name__ == "__main__":
    main()
