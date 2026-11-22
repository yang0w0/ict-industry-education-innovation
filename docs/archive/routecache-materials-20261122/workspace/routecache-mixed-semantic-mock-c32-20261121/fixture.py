"""Rebuild a balanced mixed workload with genuine paraphrases and novel answers."""

from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
from itertools import islice
import json
from pathlib import Path
import random


ROOT = Path(__file__).resolve().parent
WORK = ROOT.parent
PREVIOUS = json.loads((WORK / "routecache-mixed-c32-full-20261121" / "workload.safe.json").read_bytes())
LABELS = WORK / "routecache-l3-fast-design-20261116-01" / "long-round-06" / "labels.jsonl"
PRIMES = WORK / "routecache-full-vs-baseline-20261115-01" / "primes.json"
MODEL = "Qwen3.8-27B"
SEED = int(PREVIOUS["seed"])
LENGTH_WEIGHTS = {int(length): weight for length, weight in PREVIOUS["length_weights"].items()}
O = tuple(PREVIOUS["output_tokens"])
MODES = tuple(PREVIOUS["prefix_localities"])
REQUEST_LIMIT = 57_600
USER_WIDTH = 144
FACTS = {
    "S1": ("1800秒", "二级缓存的 TTL", "秒"),
    "S2": ("512维", "嵌入集合的向量维度", "维"),
    "S3": ("2条", "单次重排的候选数上限", "条"),
    "S4": ("10000条", "一级缓存条目上限", "条"),
}


@dataclass(frozen=True)
class Case:
    ordinal: int
    length: int
    output: int
    locality: str
    scope: str
    kind: str
    intent: str
    question: str
    answer: str

    @property
    def repeat(self):
        return self.kind == "semantic"

    def request(self):
        if len(self.question) > USER_WIDTH:
            raise ValueError(f"Question exceeds the frozen user width: {self.ordinal}")
        user = self.question.ljust(USER_WIDTH)
        messages = [{"role": "system", "content": system(self.length, self.scope)},
                    {"role": "user", "content": user}]
        assert (sum(len(item["content"]) + 4 for item in messages) // 2 + 1) == self.length
        return {"model": MODEL, "messages": messages, "temperature": 0, "max_tokens": self.output,
                "stream": True, "stream_options": {"include_usage": True}}


@lru_cache(maxsize=512)
def system(length, scope):
    head = f"请按当前 RouteCache 配置回答。背景编号 {scope}。除问题明确覆盖的字段外，背景不改变配置。"
    width = 2 * (length - 1) - USER_WIDTH - 8
    assert width > len(head)
    filler = (" a" * (width - len(head)))[:width - len(head)]
    return head + filler


def dump_bytes(value, *, sorted_keys=False):
    return json.dumps(value, ensure_ascii=False, sort_keys=sorted_keys, separators=(",", ":")).encode("utf-8")


def fixture_key(body):
    core = {k: v for k, v in body.items() if k not in ("stream", "stream_options")}
    text = dump_bytes(core, sorted_keys=True)
    for literal, escaped in ((b"&", b"\\u0026"), (b"<", b"\\u003c"), (b">", b"\\u003e"),
                             ("\u2028".encode(), b"\\u2028"), ("\u2029".encode(), b"\\u2029")):
        text = text.replace(literal, escaped)
    return sha256(text).hexdigest()


def corpus():
    examples = {tag: [] for tag in FACTS}
    canary_question = controls()[1].question
    with LABELS.open(encoding="utf-8") as source:
        for line in source:
            row = json.loads(line)
            if row["cohort"] == "REPEAT":
                question = row["prompt"].strip()
                if len(question) <= USER_WIDTH and question != canary_question:
                    examples[row["intent_id"]].append(question)
    assert all(len(positives) == len(set(positives)) >= 9000 for positives in examples.values())
    return examples


def seed_roles():
    archive = {row["intent_id"]: row["prompt"] for row in json.loads(PRIMES.read_bytes())}
    out = []
    for length in LENGTH_WEIGHTS:
        for count, mode in ((1, "single"), (4, "uniform4"), (16, "zipf16")):
            for rank in range(count):
                scope = f"{mode}-{rank:02d}"
                for output in O:
                    tag = fact_for(length, output, mode, rank)
                    out.append(Case(-1-len(out), length, output, mode, scope, "seed", tag,
                                    archive[tag], FACTS[tag][0]))
    return out


def fact_for(length, output, mode, rank):
    return tuple(FACTS)[(list(LENGTH_WEIGHTS).index(length) + O.index(output) + MODES.index(mode) + rank) % 4]


def schedule(examples):
    rng = random.Random(SEED)
    deck = [(length, output, mode) for length, weight in LENGTH_WEIGHTS.items()
            for output in O for mode in MODES for _ in range(weight)]
    iterator = {tag: iter(questions) for tag, questions in examples.items()}
    zipf = [rank ** -1.15 for rank in range(1, 17)]
    pair = 0
    while True:
        block = deck.copy()
        rng.shuffle(block)
        for length, output, mode in block:
            rank = (rng.randrange(4) if mode == "uniform4" else
                    rng.choices(range(16), zipf, k=1)[0] if mode == "zipf16" else 0)
            tag = fact_for(length, output, mode, rank)
            shared = f"{mode}-{rank:02d}"
            positive_scope = f"cold-pos-{pair:06d}" if mode == "cold" else shared
            new_scope = f"cold-new-{pair:06d}" if mode == "cold" else shared
            positive = next(iterator[tag])
            answer, name, unit = FACTS[tag]
            yield Case(pair * 2, length, output, mode, positive_scope, "semantic", tag, positive, answer)
            value = 20001 + pair * 7
            if pair % 2 == 0:
                question = f"本次工单把{name}临时改为{value}{unit}。仅按本次覆盖值回答，{name}是多少？带单位。"
                kind, gold = "near_negative", f"{value}{unit}"
            else:
                question = f"请计算整数{value}与800000000的和，只返回精确整数结果。"
                kind, gold = "new_fact", str(value + 800000000)
            yield Case(pair * 2 + 1, length, output, mode, new_scope, kind, tag, question, gold)
            pair += 1


def controls():
    seed = next(x for x in seed_roles() if x.length == 128 and x.output == 16 and x.locality == "single")
    positive = Case(-1001, seed.length, seed.output, seed.locality, seed.scope, "canary_semantic", seed.intent,
                    "想确认一下，按当前这套服务的配置，跨副本共享缓存中的条目默认能保留多久？", "1800秒")
    assert seed.intent == positive.intent
    negative = Case(-1002, seed.length, seed.output, seed.locality, seed.scope, "canary_negative", seed.intent,
                    "当前工单把二级缓存 TTL 改为 3901 秒。只按当前工单回答，新 TTL 是多少秒？", "3901秒")
    return seed, positive, negative


def materialize():
    examples = corpus()
    fingerprints = set()
    counts = Counter()
    manifest = {"length_weights": LENGTH_WEIGHTS, "output_tokens": O, "prefix_modes": MODES,
                "seed": SEED, "pool_request_limit": REQUEST_LIMIT, "user_rune_width": USER_WIDTH,
                "source_labels_sha256": sha256(LABELS.read_bytes()).hexdigest()}
    case_file, answer_file = ROOT / "frozen-inputs.safe.jsonl", ROOT / "answers.safe.json"
    with case_file.open("xb") as cases, answer_file.open("xb") as fixture:
        fixture.write(b'{"schema":"routecache-mock-answer-digests-v2","entries":[')
        first = True
        _, positive, negative = controls()

        def add(row, timed):
            nonlocal first
            body = row.request()
            key = fixture_key(body)
            assert key not in fingerprints
            fingerprints.add(key)
            if not first:
                fixture.write(b",")
            first = False
            fixture.write(dump_bytes({"request_sha256": key, "answer": row.answer}))
            if timed:
                counts[row.kind] += 1
                cases.write(dump_bytes(vars(row) | {"body_sha256": sha256(dump_bytes(body)).hexdigest(),
                                                     "fixture_key": key}) + b"\n")

        for case in (*seed_roles(), positive, negative):
            add(case, False)
        for case in islice(schedule(examples), REQUEST_LIMIT):
            add(case, True)
        fixture.write(b"]}\n")
    assert counts == {"semantic": 28800, "near_negative": 14400, "new_fact": 14400}
    manifest.update(counts=counts, seed_requests=len(seed_roles()), shape_count=72,
                    answers_sha256=sha256(answer_file.read_bytes()).hexdigest(),
                    frozen_sha256=sha256(case_file.read_bytes()).hexdigest())
    (ROOT / "workload.safe.json").write_bytes(dump_bytes(manifest) + b"\n")
    print("Frozen", dict(counts), "seeds", manifest["seed_requests"], flush=True)


if __name__ == "__main__":
    materialize()
