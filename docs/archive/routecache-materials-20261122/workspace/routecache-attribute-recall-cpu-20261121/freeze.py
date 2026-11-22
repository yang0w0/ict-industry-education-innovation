"""Assign whole paraphrase families before the candidate is implemented."""

from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
import json
import re

ROOT = Path(__file__).resolve().parent
RUN = ROOT.parent / "routecache-mixed-semantic-mock-c32-20261121"
INPUT = RUN / "recall-diagnostic/request-pairs.safe.jsonl"
SALT = "routecache-attribute-recall-20261121-v1"
REQUIRED_TRAIN = {
    "重排器单次请求允许的候选数量上限是多少",
    "跨实例共享缓存里的数据默认多久到期",
}


def family(row):
    return re.split(r"[？?]", row["question"], maxsplit=1)[0].rsplit("，", maxsplit=1)[-1]


def uid(*parts):
    return sha256("\0".join((SALT, *map(str, parts))).encode()).hexdigest()


def write_lines(path, rows):
    with path.open("x", encoding="utf-8", newline="\n") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")


with INPUT.open(encoding="utf-8") as source:
    rows = list(map(json.loads, source))
assert [row["ordinal"] for row in rows] == list(range(7150))
families = defaultdict(set)
reserved = set()
for row in rows:
    if row["cohort"] == "semantic" and row["same_prompt_scope"]:
        family_id = uid(row["intent"], family(row))
        families[row["intent"]].add(family_id)
        if family(row) in REQUIRED_TRAIN:
            reserved.add(family_id)
assert len(reserved) == 2 and [len(group) for group in families.values()] == [16] * 4
holdout_counts = {"S1": 3, "S2": 3, "S3": 4, "S4": 3}
held_families = {
    family_id
    for topic, group in families.items()
    for family_id in sorted(group - reserved)[:holdout_counts[topic]]
}
assert len(held_families) == 13 and not held_families.intersection(reserved)
splits, counts = [], Counter()
for row in rows:
    ident = uid(row["intent"], family(row)) if row["cohort"] == "semantic" else ""
    if row["cohort"] == "semantic":
        role = ("cold_control" if not row["same_prompt_scope"] else
                "held_out_positive" if ident in held_families else "training_positive")
    elif not row["same_prompt_scope"]:
        role = "cold_control"
    else:
        role = "held_out_negative" if int(uid(row["ordinal"])[:16], 16) % 5 == 0 else "training_negative"
    splits.append({"ordinal": row["ordinal"], "role": role, "family_sha256": ident})
    counts[role] += 1
path = ROOT / "split.safe.jsonl"
write_lines(path, splits)
with (ROOT / "split-manifest.safe.json").open("x", encoding="utf-8", newline="\n") as f:
    json.dump({"salt": SALT, "training_families": 51, "held_out_families": 13, "counts": counts,
               "source_sha256": sha256(INPUT.read_bytes()).hexdigest(),
               "split_sha256": sha256(path.read_bytes()).hexdigest()}, f, indent=2)
print("Frozen", dict(counts), "13 of 64 families held out")
