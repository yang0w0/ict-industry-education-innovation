#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""语义缓存验收数据集生成器（M14 · tools/semantic-dataset）。

本脚本是 `data/semantic-cache/echo32-acceptance.jsonl` 的**唯一来源**：
数据集由 `dataset_source_*.py` 里的结构化内容渲染而成，不要手工编辑 JSONL。
改了内容源之后必须重新生成本文件，`--check` 可以用来确认两者没有漂移。

    python tools/semantic-dataset/build_dataset.py                 # 生成（覆盖）
    python tools/semantic-dataset/build_dataset.py --check         # 只校验是否一致
    python tools/semantic-dataset/build_dataset.py --out <路径>    # 指定输出

数据集同时要满足两份既有消费者的读取约定（两边的解析都只认旧字段，新字段被忽略）：

- `tools/semantic-eval`（Go，M14）：按 `id` / `phase` / `expected_l3_hit` / `messages`
  顺序回放，逐个请求判 L3 命中。
- 仓库外的 `tools/l3/acceptance.py`：先跑完全部 `phase == "seed"`，再跑完其余全部行。

因此**只允许 `seed` 与 `query` 两个 phase 取值**，且负样本只能靠 `expected_l3_hit`
区分，不能新增 phase 值——新 phase 会被上面两个消费者当成 query 处理。
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys

# 内容源是本目录下的同侪模块。import 它们会在仓库里留下 __pycache__，
# 而仓库不该出现构建产物，所以在导入之前先关掉字节码写出。
sys.dont_write_bytecode = True

import dataset_source_a  # noqa: E402
import dataset_source_b  # noqa: E402
import dataset_source_c  # noqa: E402
import dataset_source_plain  # noqa: E402

# 所有样本共用的 system prompt。seed 与 query 必须逐字节相同，否则 L3 的
# 相似度里会混进 system prompt 的差异，而不是纯粹的用户提问差异。
SYSTEM_PROMPT = "请只依据知识库回答，不要推测。"

CALIBRATION = "calibration"
TEST = "test"

# 12 个检验维度，顺序即数据集里的排列顺序。与任务要求的分类一一对应。
CATEGORY_ORDER = [
    "number",
    "amount",
    "date",
    "unit",
    "negation",
    "version",
    "model",
    "tier",
    "entity",
    "cache-layer",
    "product",
    "api",
]

SPLIT_PREFIX = {CALIBRATION: "cal", TEST: "tst"}

# 每行都带同一套字段，值为 null 的字段也保留，这样校验器可以逐行核对字段形状。
ROW_FIELDS = [
    "id",
    "phase",
    "expected_l3_hit",
    "intent_id",
    "pair_id",
    "category",
    "split",
    "variant",
    "slot_key",
    "slots",
    "expected_answer_id",
    "confusable_with",
    "mutation",
    "changed_slots",
    "messages",
]

VARIANT_SEED = "seed"
VARIANT_PARAPHRASE = "paraphrase"
VARIANT_HARD_NEGATIVE = "hard_negative"
VARIANT_PLAIN_NEGATIVE = "plain_negative"


def neg_slot_value(label: str) -> str:
    """hard negative 省略 neg_slots 时，槽位值取 label 去掉 `v` 前缀后的部分。

    内容源里 `("v7", "value", ...)` 的 `v7` 只是 id 命名空间，真正的槽位值是 `7`；
    如果 label 本来就不是 `v<数字>` 形状（例如 `unit-char`），则要求内容源显式
    给出 neg_slots，这里直接把 label 当值返回以便自检报错时能看见原值。
    """
    if label.startswith("v") and len(label) > 1 and label[1].isdigit():
        return label[1:]
    return label


def split_for(category_index: int) -> str:
    """同一类别内按锚点序号交替划分。

    交替而不是整段切分，是为了让校准集与测试集在句式和难度上同分布；
    划分的**粒度是锚点**，同一锚点的 seed / 正样本 / hard negative 永远同一侧，
    否则测试集的 query 会命中校准集写进库里的 profile。
    """
    return CALIBRATION if category_index % 2 == 0 else TEST


def iter_anchors():
    for source in (dataset_source_a, dataset_source_b, dataset_source_c):
        for category, anchors in source.GROUPS:
            for index, anchor in enumerate(anchors):
                yield category, index, anchor


def messages(text: str):
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": text},
    ]


def make_row(
    row_id,
    phase,
    expected_hit,
    intent_id,
    pair_id,
    category,
    split,
    variant,
    slot_key,
    slots,
    answer_id,
    text,
    confusable_with=None,
    mutation=None,
    changed_slots=None,
):
    row = {
        "id": row_id,
        "phase": phase,
        "expected_l3_hit": expected_hit,
        "intent_id": intent_id,
        "pair_id": pair_id,
        "category": category,
        "split": split,
        "variant": variant,
        "slot_key": slot_key,
        "slots": slots,
        "expected_answer_id": answer_id,
        "confusable_with": confusable_with,
        "mutation": mutation,
        "changed_slots": changed_slots,
        "messages": messages(text),
    }
    assert list(row) == ROW_FIELDS, "字段顺序漂移"
    return row


def changed_slot_names(anchor_slots: dict, neg_slots: dict):
    names = sorted(
        key
        for key in set(anchor_slots) | set(neg_slots)
        if anchor_slots.get(key) != neg_slots.get(key)
    )
    return names


def build_rows():
    rows = []
    seen_intents = set()
    seen_texts = {}
    category_anchors = {name: 0 for name in CATEGORY_ORDER}

    for category, index, anchor in iter_anchors():
        intent, slot_key, slots, seed, paraphrases, negatives = anchor

        if category not in category_anchors:
            raise ValueError("未知类别 %r（intent %s）" % (category, intent))
        if intent in seen_intents:
            raise ValueError("锚点 intent 重复：%s" % intent)
        if not intent.startswith(
            {
                "number": "num-",
                "amount": "amt-",
                "date": "date-",
                "unit": "unit-",
                "negation": "neg-",
                "version": "ver-",
                "model": "mdl-",
                "tier": "tier-",
                "entity": "ent-",
                "cache-layer": "cl-",
                "product": "prd-",
                "api": "api-",
            }[category]
        ):
            raise ValueError("intent %s 的前缀与类别 %s 不匹配" % (intent, category))
        seen_intents.add(intent)
        category_anchors[category] += 1
        if slot_key not in slots:
            raise ValueError("锚点 %s 的 slot_key %s 不在 slots 里" % (intent, slot_key))
        if not paraphrases:
            raise ValueError("锚点 %s 没有正样本" % intent)
        if len(negatives) < 2:
            raise ValueError("锚点 %s 的 hard negative 少于 2 条" % intent)

        split = split_for(index)
        prefix = SPLIT_PREFIX[split]

        def claim(text, owner):
            if text in seen_texts:
                raise ValueError(
                    "文本重复：%r 同时出现在 %s 与 %s" % (text, seen_texts[text], owner)
                )
            seen_texts[text] = owner

        # 1) seed：规范问法，在建库阶段写入 profile；它必然 MISS，不进 query 分母。
        claim(seed, intent + ":seed")
        rows.append(
            make_row(
                "%s-%s-seed" % (prefix, intent),
                "seed",
                False,
                intent,
                intent,
                category,
                split,
                VARIANT_SEED,
                slot_key,
                slots,
                "ans-" + intent,
                seed,
            )
        )

        # 2) 正样本：真正的改写，槽位与锚点完全一致；应当命中 L3。
        for number, text in enumerate(paraphrases, 1):
            if text == seed:
                raise ValueError("锚点 %s 的第 %d 条正样本与 seed 逐字相同" % (intent, number))
            claim(text, "%s:p%d" % (intent, number))
            rows.append(
                make_row(
                    "%s-%s-p%d" % (prefix, intent, number),
                    "query",
                    True,
                    intent,
                    intent,
                    category,
                    split,
                    VARIANT_PARAPHRASE,
                    slot_key,
                    slots,
                    "ans-" + intent,
                    text,
                )
            )

        # 3) hard negative：与锚点只差关键 token，槽位必须与锚点不同；不得命中。
        for label, mutation, text, neg_slots in negatives:
            neg_slots = neg_slots if neg_slots is not None else {slot_key: neg_slot_value(label)}
            if text == seed:
                raise ValueError("锚点 %s 的 hard negative %s 与 seed 逐字相同" % (intent, label))
            changed = changed_slot_names(slots, neg_slots)
            if not changed:
                raise ValueError(
                    "锚点 %s 的 hard negative %s 槽位与锚点完全相同，不是 hard negative"
                    % (intent, label)
                )
            neg_intent = "%s--%s" % (intent, label)
            claim(text, neg_intent)
            rows.append(
                make_row(
                    "%s-%s-n-%s" % (prefix, intent, label),
                    "query",
                    False,
                    neg_intent,
                    intent,
                    category,
                    split,
                    VARIANT_HARD_NEGATIVE,
                    slot_key,
                    neg_slots,
                    "ans-" + neg_intent,
                    text,
                    confusable_with=intent,
                    mutation=mutation,
                    changed_slots=changed,
                )
            )

    # 4) 普通负样本：语义与全部锚点明显不同，没有对应的 seed。
    per_category_index = {name: 0 for name in CATEGORY_ORDER}
    for category, text, slots in dataset_source_plain.PLAIN_NEGATIVES:
        if category not in per_category_index:
            raise ValueError("普通负样本出现未知类别 %r" % category)
        per_category_index[category] += 1
        index = per_category_index[category]
        if text in seen_texts:
            raise ValueError("普通负样本文本重复：%r" % text)
        seen_texts[text] = "plain:%s:%d" % (category, index)
        intent = "plain-%s-%d" % (category, index)
        # 普通负样本按类别序号轮转划分，保证两个 split 都有全部 12 类。
        split = CALIBRATION if index % 2 == 1 else TEST
        prefix = SPLIT_PREFIX[split]
        rows.append(
            make_row(
                "%s-%s" % (prefix, intent),
                "query",
                False,
                intent,
                intent,
                category,
                split,
                VARIANT_PLAIN_NEGATIVE,
                None,
                slots,
                "ans-" + intent,
                text,
            )
        )

    # 5) 覆盖性自检：每个类别在两个 split 里都必须有正样本、hard negative 和普通负样本。
    for category in CATEGORY_ORDER:
        for split in (CALIBRATION, TEST):
            buckets = {
                variant: sum(
                    1
                    for row in rows
                    if row["category"] == category
                    and row["split"] == split
                    and row["variant"] == variant
                )
                for variant in (
                    VARIANT_SEED,
                    VARIANT_PARAPHRASE,
                    VARIANT_HARD_NEGATIVE,
                    VARIANT_PLAIN_NEGATIVE,
                )
            }
            for variant, count in buckets.items():
                if count == 0:
                    raise ValueError("类别 %s 的 %s 在 %s 里没有任何样本" % (category, variant, split))
    return rows


def render(rows) -> str:
    lines = [json.dumps(row, ensure_ascii=False, separators=(",", ":")) for row in rows]
    return "\n".join(lines) + "\n"


def default_out_path() -> pathlib.Path:
    root = pathlib.Path(__file__).resolve().parents[2]
    return root / "data" / "semantic-cache" / "echo32-acceptance.jsonl"


def summarize(rows) -> str:
    variants = {}
    splits = {}
    categories = {}
    for row in rows:
        variants[row["variant"]] = variants.get(row["variant"], 0) + 1
        splits[row["split"]] = splits.get(row["split"], 0) + 1
        categories[row["category"]] = categories.get(row["category"], 0) + 1
    out = ["总行数 %d" % len(rows)]
    out.append("  variant : " + ", ".join("%s=%d" % kv for kv in sorted(variants.items())))
    out.append("  split   : " + ", ".join("%s=%d" % kv for kv in sorted(splits.items())))
    out.append("  category: " + ", ".join("%s=%d" % (c, categories[c]) for c in CATEGORY_ORDER))
    return "\n".join(out)


def main() -> int:
    parser = argparse.ArgumentParser(description="生成/校验语义缓存验收数据集")
    parser.add_argument("--out", default="", help="输出路径；默认写入 data/semantic-cache/echo32-acceptance.jsonl")
    parser.add_argument("--check", action="store_true", help="只比对现有文件与生成结果是否一致，不写盘")
    args = parser.parse_args()

    out = pathlib.Path(args.out).resolve() if args.out else default_out_path()
    if not out.is_absolute():
        print("build_dataset: 输出路径必须是绝对路径", file=sys.stderr)
        return 2

    rows = build_rows()
    text = render(rows)
    print(summarize(rows))
    print("输出：%s" % out)

    if args.check:
        if not out.exists():
            print("build_dataset: %s 不存在，无法比对" % out, file=sys.stderr)
            return 1
        current = out.read_text(encoding="utf-8")
        if current == text:
            print("CHECK OK：数据集与内容源一致")
            return 0
        print("CHECK FAILED：数据集与内容源不一致，请重新运行本脚本生成", file=sys.stderr)
        current_rows = [line for line in current.splitlines() if line.strip()]
        new_rows = text.splitlines()
        print("  现有 %d 行，生成 %d 行" % (len(current_rows), len(new_rows)), file=sys.stderr)
        for index, (a, b) in enumerate(zip(current_rows, new_rows), 1):
            if a != b:
                print("  首个差异在第 %d 行" % index, file=sys.stderr)
                break
        return 1

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print("已写入 %d 字节" % out.stat().st_size)
    return 0


if __name__ == "__main__":
    sys.exit(main())
