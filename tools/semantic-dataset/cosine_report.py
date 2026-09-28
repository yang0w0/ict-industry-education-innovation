#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""语义缓存验收数据集 · 正负样本余弦分布分析（M14 · tools/semantic-dataset）。

它回答一个问题：**这份 hard negative 到底有没有检验能力？**

做法是绕过网关，直接用配置里那台 Embedding 服务
（`config/config.dev.yaml` 的 `l3.embedding.endpoint`）对数据集里的每个 query
和每个 seed 算余弦，然后看：

1. 正样本（真正的改写）的余弦落在什么区间；
2. hard negative（只差一个关键 token）的余弦落在什么区间；
3. 两个区间是否重叠——**重叠越深，说明靠阈值排序区分二者越不可能**。

判定口径：一个 query 会命中余弦最高的那个 seed（网关的向量召回也是这个语义）。
所以对每个 query 取的是「与库中全部 seed 的最大余弦」，同时单独记录「与它自己
锚点的余弦」，后者直接度量「只差一个关键 token」到底差了多少。

    python tools/semantic-dataset/cosine_report.py
    python tools/semantic-dataset/cosine_report.py --split calibration --json <路径>
    python tools/semantic-dataset/cosine_report.py --csv <逐对余弦 CSV 路径>

只依赖 Python 标准库。Embedding 服务不可用时**直接报错退出**，不会用估算值顶替。
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys
import urllib.error
import urllib.request

DEFAULT_ENDPOINT = "http://127.0.0.1:18081/v1/embeddings"
DEFAULT_MODEL = "BAAI/bge-small-zh-v1.5"
BATCH = 32

VARIANTS = ("paraphrase", "hard_negative", "plain_negative")


def default_dataset_path() -> pathlib.Path:
    root = pathlib.Path(__file__).resolve().parents[2]
    return root / "data" / "semantic-cache" / "echo32-acceptance.jsonl"


def load_rows(path: pathlib.Path, split: str):
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if split != "all" and row.get("split") != split:
            continue
        rows.append(row)
    return rows


def user_text(row) -> str:
    """取最后一条消息的 content。

    全部 576 行的 system prompt 逐字节相同，把它拼进来只会给每个向量加上同一段
    前缀，不改变正负区间之间的相对关系；这里只取提问本身，让余弦直接反映「用户
    说了什么」的差异。
    """
    return row["messages"][-1]["content"]


def embed(texts, endpoint: str, model: str):
    vectors = []
    for start in range(0, len(texts), BATCH):
        chunk = texts[start : start + BATCH]
        body = json.dumps({"model": model, "input": chunk}, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(
            endpoint,
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, OSError, json.JSONDecodeError) as exc:
            raise SystemExit(
                "cosine_report: 无法访问 Embedding 服务 %s（%s）。"
                "请先启动它；本工具不会用估算值顶替真实向量。" % (endpoint, exc)
            )
        data = sorted(payload["data"], key=lambda item: item["index"])
        if len(data) != len(chunk):
            raise SystemExit(
                "cosine_report: Embedding 服务返回 %d 条，期望 %d 条" % (len(data), len(chunk))
            )
        vectors.extend(item["embedding"] for item in data)
    return vectors


def normalize(vector):
    norm = sum(value * value for value in vector) ** 0.5
    if norm == 0:
        return vector
    return [value / norm for value in vector]


def cosine(left, right) -> float:
    return sum(a * b for a, b in zip(left, right))


def quantile(values, fraction: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    position = fraction * (len(ordered) - 1)
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    weight = position - lower
    return ordered[lower] * (1 - weight) + ordered[upper] * weight


def describe(values):
    return {
        "n": len(values),
        "min": min(values),
        "p05": quantile(values, 0.05),
        "p25": quantile(values, 0.25),
        "median": quantile(values, 0.50),
        "p75": quantile(values, 0.75),
        "p95": quantile(values, 0.95),
        "max": max(values),
        "mean": sum(values) / len(values),
    }


def sweep_thresholds(positives, negatives):
    """在候选阈值上扫一遍，看 recall 与误命中率怎么走。

    候选阈值取全部余弦的排序去重值，保证不会漏掉任何一个「拐点」。
    """
    candidates = sorted(set(positives) | set(negatives))
    curve = []
    for threshold in candidates:
        tp = sum(1 for value in positives if value >= threshold)
        fp = sum(1 for value in negatives if value >= threshold)
        curve.append(
            {
                "threshold": threshold,
                "recall": tp / len(positives) if positives else 0.0,
                "false_hit_rate": fp / len(negatives) if negatives else 0.0,
                "true_positive": tp,
                "false_positive": fp,
            }
        )
    return curve


def best_operating_points(curve):
    """找出曲线上的两个关键点：零误命中下的最高召回、以及召回最高点。"""
    zero_fp = [point for point in curve if point["false_positive"] == 0]
    best_zero_fp = max(zero_fp, key=lambda p: p["recall"]) if zero_fp else None
    best_recall = max(curve, key=lambda p: (p["recall"], -p["false_positive"])) if curve else None
    return best_zero_fp, best_recall


def main() -> int:
    parser = argparse.ArgumentParser(description="统计正负样本的 embedding 余弦分布与重叠")
    parser.add_argument("--dataset", default="", help="数据集路径；默认 data/semantic-cache/echo32-acceptance.jsonl")
    parser.add_argument("--endpoint", default=DEFAULT_ENDPOINT, help="Embedding 服务地址")
    parser.add_argument("--model", default=DEFAULT_MODEL, help="Embedding 模型名")
    parser.add_argument("--split", default="all", choices=("all", "calibration", "test"))
    parser.add_argument("--json", default="", help="把完整结果写到该路径")
    parser.add_argument("--csv", default="", help="把逐对余弦写到该路径")
    args = parser.parse_args()

    path = pathlib.Path(args.dataset).resolve() if args.dataset else default_dataset_path()
    if not path.is_absolute() or not path.exists():
        print("cosine_report: 数据集不存在：%s" % path, file=sys.stderr)
        return 2

    rows = load_rows(path, args.split)
    seeds = [row for row in rows if row["variant"] == "seed"]
    queries = [row for row in rows if row["variant"] in VARIANTS]
    if not seeds or not queries:
        print("cosine_report: 数据集里没有足够的 seed / query 行", file=sys.stderr)
        return 2

    all_rows = seeds + queries
    print("数据集    : %s" % path)
    print("筛选 split: %s（seed %d 行，query %d 行）" % (args.split, len(seeds), len(queries)))
    print("Embedding : %s (%s)" % (args.endpoint, args.model))
    print("正在向量化 %d 条文本 ..." % len(all_rows))
    vectors = embed([user_text(row) for row in all_rows], args.endpoint, args.model)
    seed_vectors = [normalize(vector) for vector in vectors[: len(seeds)]]
    query_vectors = [normalize(vector) for vector in vectors[len(seeds) :]]
    print("向量维度  : %d" % len(vectors[0]))

    seed_by_pair = {(row["split"], row["pair_id"]): index for index, row in enumerate(seeds)}
    # 校准集与测试集是两轮独立运行，各自的向量库里只有本 split 的 seed，
    # 所以「最像的 seed」只能在同 split 内取；跨 split 取会高估干扰。
    seed_indices_by_split = {}
    for position, row in enumerate(seeds):
        seed_indices_by_split.setdefault(row["split"], []).append(position)

    records = []
    for index, row in enumerate(queries):
        vector = query_vectors[index]
        candidates = seed_indices_by_split.get(row["split"], [])
        pairs = [(cosine(vector, seed_vectors[position]), position) for position in candidates]
        best_score, best_position = max(pairs)
        own_position = seed_by_pair.get((row["split"], row["pair_id"]))
        records.append(
            {
                "id": row["id"],
                "variant": row["variant"],
                "split": row["split"],
                "category": row["category"],
                "mutation": row["mutation"],
                "text": user_text(row),
                "weighs": best_score,
                "best_seed_id": seeds[best_position]["id"],
                "best_seed_pair": seeds[best_position]["pair_id"],
                "is_own_anchor": best_position == own_position,
                "own_anchor_score": (
                    cosine(vector, seed_vectors[own_position]) if own_position is not None else None
                ),
            }
        )

    groups = {}
    for variant in VARIANTS:
        values = [record["weighs"] for record in records if record["variant"] == variant]
        if values:
            groups[variant] = describe(values)
    own_values = [record["own_anchor_score"] for record in records if record["own_anchor_score"] is not None]
    groups["paraphrase_and_hard_own_anchor"] = describe(own_values) if own_values else None

    positives = [record["weighs"] for record in records if record["variant"] == "paraphrase"]
    hard = [record["weighs"] for record in records if record["variant"] == "hard_negative"]
    plain = [record["weighs"] for record in records if record["variant"] == "plain_negative"]

    per_split = {}
    for split_name in ("calibration", "test"):
        subset = [record for record in records if record["split"] == split_name]
        if not subset:
            continue
        per_split[split_name] = {
            variant: describe([record["weighs"] for record in subset if record["variant"] == variant])
            for variant in VARIANTS
            if any(record["variant"] == variant for record in subset)
        }

    # 按 12 个检验维度分别看重叠：整体重叠可能被少数极难的类别拉高，
    # 逐类看才能说明「难」是普遍现象还是个别维度的问题。
    per_category = {}
    for category in sorted({record["category"] for record in records if record["category"]}):
        subset = [record for record in records if record["category"] == category]
        pos = [record["weighs"] for record in subset if record["variant"] == "paraphrase"]
        neg = [record["weighs"] for record in subset if record["variant"] == "hard_negative"]
        if not pos or not neg:
            continue
        per_category[category] = {
            "paraphrase": describe(pos),
            "hard_negative": describe(neg),
            "overlap_span": max(0.0, min(max(pos), max(neg)) - max(min(pos), min(neg))),
            "negative_above_positive_min": sum(1 for value in neg if value > min(pos)) / len(neg),
        }

    curve = sweep_thresholds(positives, hard)
    best_zero_fp, best_recall = best_operating_points(curve)

    overlap_low = max(min(positives), min(hard)) if positives and hard else None
    overlap_high = min(max(positives), max(hard)) if positives and hard else None
    overlap_span = (
        max(0.0, overlap_high - overlap_low) if overlap_low is not None and overlap_high is not None else 0.0
    )

    print()
    print("=" * 78)
    print("余弦分布（每个 query 取与库中全部 seed 的最大余弦）")
    print("=" * 78)
    print("  %-16s %5s %8s %8s %8s %8s %8s %8s" % ("group", "n", "min", "p05", "median", "p95", "max", "mean"))
    for name in ("paraphrase", "hard_negative", "plain_negative"):
        if name not in groups:
            continue
        stats = groups[name]
        print(
            "  %-16s %5d %8.4f %8.4f %8.4f %8.4f %8.4f %8.4f"
            % (
                name,
                stats["n"],
                stats["min"],
                stats["p05"],
                stats["median"],
                stats["p95"],
                stats["max"],
                stats["mean"],
            )
        )

    if len(per_split) > 1:
        print()
        print("按划分分别统计（校准集与测试集是两轮独立运行，必须分开看）：")
        for split_name, entry in per_split.items():
            parts = []
            for variant in VARIANTS:
                if variant in entry:
                    parts.append(
                        "%s 中位 %.4f [%.4f, %.4f]"
                        % (variant, entry[variant]["median"], entry[variant]["min"], entry[variant]["max"])
                    )
            print("  %-12s %s" % (split_name, " | ".join(parts)))

    print()
    print("=" * 78)
    print("按检验维度看重叠（12 类分别统计）")
    print("=" * 78)
    print("  %-12s %8s %8s %8s %8s %9s %12s"
          % ("category", "改写中位", "改写最大", "neg中位", "neg最小", "重叠跨度", "neg>改写min"))
    for category, entry in per_category.items():
        print(
            "  %-12s %8.4f %8.4f %8.4f %8.4f %9.4f %11.0f%%"
            % (
                category,
                entry["paraphrase"]["median"],
                entry["paraphrase"]["max"],
                entry["hard_negative"]["median"],
                entry["hard_negative"]["min"],
                entry["overlap_span"],
                100.0 * entry["negative_above_positive_min"],
            )
        )

    print()
    print("=" * 78)
    print("区间重叠（决定 hard negative 是否有检验能力）")
    print("=" * 78)
    if positives and hard:
        print("  真改写区间        : [%.4f, %.4f]  中位数 %.4f" % (min(positives), max(positives), quantile(positives, 0.5)))
        print("  hard negative 区间: [%.4f, %.4f]  中位数 %.4f" % (min(hard), max(hard), quantile(hard, 0.5)))
        print("  重叠区间          : [%.4f, %.4f]  跨度 %.4f" % (overlap_low, overlap_high, overlap_span))
        higher = sum(1 for value in hard if value > min(positives))
        print("  余弦高于「最好的真改写下限」的 hard negative：%d/%d = %.1f%%"
              % (higher, len(hard), 100.0 * higher / len(hard)))
        above_median = sum(1 for value in hard if value > quantile(positives, 0.5))
        print("  余弦高于真改写中位数的 hard negative        ：%d/%d = %.1f%%"
              % (above_median, len(hard), 100.0 * above_median / len(hard)))
        if plain:
            print("  普通负样本区间    : [%.4f, %.4f]" % (min(plain), max(plain)))

    print()
    print("=" * 78)
    print("阈值扫描（把「余弦 >= 阈值」当作命中）")
    print("=" * 78)
    if best_zero_fp:
        print("  误命中为 0 时的最优点：阈值 %.4f → 召回 %d/%d = %.1f%%"
              % (best_zero_fp["threshold"], best_zero_fp["true_positive"], len(positives),
                 100.0 * best_zero_fp["recall"]))
    else:
        print("  不存在误命中为 0 的阈值：任何阈值下都有 hard negative 被误命中")
    if best_recall:
        print("  召回最高的点        ：阈值 %.4f → 召回 %.1f%%，但误命中 %d/%d = %.1f%%"
              % (best_recall["threshold"], 100.0 * best_recall["recall"],
                 best_recall["false_positive"], len(hard), 100.0 * best_recall["false_hit_rate"]))

    print()
    print("  阈值      召回        误命中      说明")
    for target in (0.55, 0.60, 0.65, 0.70, 0.75, 0.80, 0.85, 0.90):
        tp = sum(1 for value in positives if value >= target)
        fp = sum(1 for value in hard if value >= target)
        print(
            "  %.2f      %3d/%-3d %5.1f%%  %3d/%-3d %5.1f%%"
            % (target, tp, len(positives), 100.0 * tp / len(positives),
               fp, len(hard), 100.0 * fp / len(hard))
        )

    own_paraphrase = [r["own_anchor_score"] for r in records if r["variant"] == "paraphrase"]
    own_hard = [r["own_anchor_score"] for r in records if r["variant"] == "hard_negative"]
    print()
    print("=" * 78)
    print("与自身锚点的余弦（直接度量「只差一个关键 token」的代价）")
    print("=" * 78)
    if own_paraphrase:
        print("  正样本   : 中位数 %.4f  最大 %.4f  最小 %.4f"
              % (quantile(own_paraphrase, 0.5), max(own_paraphrase), min(own_paraphrase)))
    if own_hard:
        print("  hard neg : 中位数 %.4f  最大 %.4f  最小 %.4f"
              % (quantile(own_hard, 0.5), max(own_hard), min(own_hard)))
    if own_paraphrase and own_hard:
        print("  差值中位数：%.4f（正样本比 hard negative %s）"
              % (quantile(own_paraphrase, 0.5) - quantile(own_hard, 0.5),
                 "更接近锚点" if quantile(own_paraphrase, 0.5) > quantile(own_hard, 0.5) else "更远离锚点"))

    misrouted = [r for r in records if r["variant"] == "paraphrase" and not r["is_own_anchor"]]
    if misrouted:
        print()
        print("  注意：%d 条正样本的最大余弦并不落在自己的锚点上（例如 %s → %s）"
              % (len(misrouted), misrouted[0]["id"], misrouted[0]["best_seed_id"]))

    result = {
        "dataset": str(path),
        "split": args.split,
        "endpoint": args.endpoint,
        "model": args.model,
        "counts": {"seeds": len(seeds), "queries": len(queries)},
        "groups": groups,
        "per_split": per_split,
        "per_category": per_category,
        "overlap": {
            "paraphrase_range": [min(positives), max(positives)] if positives else None,
            "hard_negative_range": [min(hard), max(hard)] if hard else None,
            "plain_negative_range": [min(plain), max(plain)] if plain else None,
            "overlap_range": [overlap_low, overlap_high] if overlap_low is not None else None,
            "overlap_span": overlap_span,
        },
        "best_zero_false_positive": best_zero_fp,
        "best_recall_point": best_recall,
        "threshold_curve": curve,
        "records": records,
    }

    if args.json:
        out = pathlib.Path(args.json).resolve()
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print("\n[json] -> %s" % out)
    if args.csv:
        out = pathlib.Path(args.csv).resolve()
        lines = ["id,variant,split,category,mutation,score,own_anchor_score,best_seed_id"]
        for record in records:
            lines.append(
                "%s,%s,%s,%s,%s,%.6f,%s,%s"
                % (
                    record["id"],
                    record["variant"],
                    record["split"],
                    record["category"],
                    record["mutation"] or "",
                    record["weighs"],
                    "%.6f" % record["own_anchor_score"] if record["own_anchor_score"] is not None else "",
                    record["best_seed_id"],
                )
            )
        out.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print("[csv] -> %s" % out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
