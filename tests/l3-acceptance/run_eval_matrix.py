#!/usr/bin/env python3
"""L3 两档配置对照入口（0.55/0.05 与 0.92/0.08）。

--- 模块边界声明 ---
模块: M16 测试与验证 (tests/)
接口文档: docs/interfaces/tests.md
允许修改: tests/l3-acceptance/ 下的脚本与用例
禁止修改: 被测源码、config/ 下既有配置、生产阈值与隔离规则、评审入口的 L3 开关
--- 说明: 只发 HTTP，不 import 内部包；不修改仓库内任何既有文件。

口径提醒（必须随结论一起引用）：
  · 这是**两档配置对照**，不是 threshold 单变量实验：两档同时改了 threshold 与 margin。
  · 候选集固定：种子条目写完后，每个探针前把集合收敛回「仅种子条目」，
    并记录每次探针面前的候选集合指纹；两次指纹不一致即判公平性条件不成立。
  · 这是小样本功能效果观察，不推断总体误命中率，也不构成任何生产安全保证。

用法（PowerShell）：
  $env:L3_ACCEPT_QDRANT_BIN      = '<绝对路径>/qdrant.exe'
  $env:L3_ACCEPT_LLAMA_SERVER_BIN = '<绝对路径>/llama-server.exe'
  $env:L3_ACCEPT_EMBEDDING_MODEL  = '<绝对路径>/bge-small-zh-v1.5-f16.gguf'
  $env:L3_ACCEPT_RERANKER_MODEL   = '<绝对路径>/bge-reranker-base-q4_k_m.gguf'
  python tests/l3-acceptance/run_eval_matrix.py
"""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys
import time

import requests

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import l3harness as H  # noqa: E402


CASES_PATH = pathlib.Path(__file__).resolve().parent / "cases" / "eval-frozen-20261030.json"

ARMS = [
    {"arm": "A", "threshold": 0.55, "margin": 0.05},
    {"arm": "B", "threshold": 0.92, "margin": 0.08},
]

# 候选集收敛后等待本地 stage1 索引刷新（刷新周期 = index_refresh_ms / 2）。
INDEX_REFRESH_MS = 3000
SETTLE_SECONDS = INDEX_REFRESH_MS / 1000.0 + 1.0
# 等待「探针 MISS 后的异步入队写回」落地，避免它落在清理动作之后。
WRITE_SETTLE_SECONDS = 2.0


def collection_prefix(cases: dict) -> str:
    """集合名前缀：由用例集自身的 case_set 派生，保证不同数据集互不串扰。"""
    return re.sub(r"[^a-z0-9]+", "_", str(cases.get("case_set", "eval")).lower())


def collection_points(address: str, collection: str) -> list[dict]:
    points = H.qdrant_list_points(address, collection)
    return sorted(
        (
            {
                "id": str(p.get("id")),
                "question": str((p.get("payload") or {}).get("question", "")),
            }
            for p in points
        ),
        key=lambda item: item["id"],
    )


def clean_strays(address: str, collection: str, keep_questions: set[str]) -> list[str]:
    """删除不属于种子集合的条目，使探针面前的候选集合回到固定状态。"""
    removed = []
    for point in collection_points(address, collection):
        if point["question"].strip() not in keep_questions:
            removed.append(point["id"])
    H.qdrant_delete_points(address, collection, removed)
    return removed


def fixture_seed(gateway_url: str, text: str, answer: str) -> tuple[int, str]:
    """用仓库既有的隔离预置入口写入一条语义条目。

    入口：POST /__test/cache/seed（需 MAAS_GATEWAY_ENABLE_TEST_CACHE_FIXTURE=1，
    见 docs/interfaces/api.md「隔离缓存预置入口」）。它调用既有 M8 StoreSemantic，
    不绕过语义过滤，也不改变索引规则。
    """
    body = {
        "request": {
            "model": H.MODEL_NAME,
            "messages": [{"role": "user", "content": text}],
            "temperature": 0,
            "max_tokens": 64,
        },
        "response": {
            "id": "chatcmpl-l3-eval-seed",
            "object": "chat.completion",
            "created": 0,
            "model": H.MODEL_NAME,
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": answer},
                    "finish_reason": "stop",
                }
            ],
            "usage": {"prompt_tokens": 16, "completion_tokens": 16, "total_tokens": 32},
        },
        "content_type": "application/json",
        "store_semantic": True,
    }
    resp = requests.post(
        f"{gateway_url}/__test/cache/seed",
        json=body,
        headers={"Authorization": f"Bearer {H.API_KEY}", "Content-Type": "application/json"},
        timeout=60,
    )
    return resp.status_code, resp.text[:200]


def wait_for_points(address: str, collection: str, questions: set[str], timeout: float = 30.0) -> list[dict]:
    deadline = time.time() + timeout
    points: list[dict] = []
    while time.time() < deadline:
        points = collection_points(address, collection)
        have = {p["question"].strip() for p in points}
        if questions.issubset(have):
            return points
        time.sleep(0.5)
    return points


def run_arm(stack: H.L3Stack, group: H.ProcessGroup, arm: dict, cases: dict,
            seed_mode: str, workdir: pathlib.Path, run_suffix: str) -> dict:
    ports = stack.ports
    collection = f"{collection_prefix(cases)}_{arm['arm']}_{run_suffix}"
    config_path = H.build_gateway_config(
        workdir / f"generated-gateway-arm{arm['arm']}.yaml",
        ports=ports,
        collection=collection,
        threshold=arm["threshold"],
        margin=arm["margin"],
        knowledge_revision="l3-eval-20261030-v1",
        stage1_index_refresh_ms=INDEX_REFRESH_MS,
    )
    gateway = H.Gateway(config_path, workdir, ports, group)
    # 预置入口是仓库既有能力（docs/interfaces/api.md「隔离缓存预置入口」），
    # 只在隔离测试实例 + test-* 命名空间下启用。
    gateway.start({"MAAS_GATEWAY_ENABLE_TEST_CACHE_FIXTURE": "1"})
    mock_log = stack.group.log_path("mock")

    seed_questions = {s["question"].strip() for s in cases["seeds"]}
    seed_answers = cases.get("seed_answers", {})

    try:
        # ---- 种子写入 ----------------------------------------------------
        seed_records = []
        for seed in cases["seeds"]:
            answer = seed_answers.get(seed["id"], "该配置项的默认值以当前配置为准。")
            if seed_mode == "fixture":
                status, text = fixture_seed(gateway.url, seed["question"], answer)
                seed_records.append({"seed_id": seed["id"], "mode": "fixture", "status": status,
                                     "detail": text if status >= 400 else ""})
            else:
                request = H.chat(gateway.url, seed["question"])
                seed_records.append({"seed_id": seed["id"], "mode": "chat", "status": request["status"],
                                     "cache_status": request["cache_status"]})
        points = wait_for_points(stack.qdrant_url, collection, seed_questions, timeout=45)
        baseline = [p for p in points if p["question"].strip() in seed_questions]
        baseline_ids = sorted(p["id"] for p in baseline)

        # ---- 探针 --------------------------------------------------------
        probes = []
        for case in cases["positives"] + cases["negatives"]:
            # ---- 候选集合固定 ------------------------------------------------
            # 上一条探针若 MISS，它自己的语义条目是**异步入队**写回的：
            # 必须先等它落地、删掉、再等本地 stage1 索引刷新，
            # 否则下一条探针面对的候选集合就漂了。
            time.sleep(WRITE_SETTLE_SECONDS)
            removed_before = clean_strays(stack.qdrant_url, collection, seed_questions)
            time.sleep(SETTLE_SECONDS)
            removed_before += clean_strays(stack.qdrant_url, collection, seed_questions)
            time.sleep(SETTLE_SECONDS)
            candidate_before = collection_points(stack.qdrant_url, collection)

            request = H.chat(gateway.url, case["question"])
            row = H.wait_for_access_row(gateway.log_path, request["request_id"])
            final = H.stage_by_name(row, "final") or {}
            scoring = H.stage_by_name(row, "scoring") or {}
            qdrant_stage = H.stage_by_name(row, "qdrant") or {}
            stage1 = H.stage_by_name(row, "stage1") or {}
            embedding = H.stage_by_name(row, "embedding") or {}
            rerank = H.stage_by_name(row, "rerank") or {}

            profile_id = final.get("profile_id", "")
            hit_question = ""
            hit_profile = H.qdrant_get_point(stack.qdrant_url, collection, profile_id) if profile_id else None
            if isinstance(hit_profile, dict):
                hit_question = str((hit_profile.get("payload") or {}).get("question", ""))

            expected_seed = next((s for s in cases["seeds"] if s["id"] == case["seed_ref"]), None)
            expected_question = expected_seed["question"].strip() if expected_seed else ""

            hit = request["cache_layer"] == "L3" and request["cache_status"] == "HIT"
            candidate_ids = sorted(str(c.get("id")) for c in (qdrant_stage.get("candidates") or []))
            probes.append(
                {
                    "case_id": case["id"],
                    "label": case["label"],
                    "ambiguous": bool(case.get("ambiguous", False)),
                    "hard_negative": bool(case.get("hard_negative", False)),
                    "seed_ref": case["seed_ref"],
                    "question": case["question"],
                    "status": request["status"],
                    "cache_status": request["cache_status"],
                    "cache_layer": request["cache_layer"],
                    "backend_id": request["backend_id"],
                    "semantic_query_ms": request["semantic_query_ms"],
                    "semantic_reason": (row or {}).get("semantic_reason"),
                    "l3_hit": hit,
                    "origin_served": H.mock_served_request(mock_log, request["request_id"]),
                    "trace": {
                        "final_outcome": final.get("outcome"),
                        "final_reason": final.get("reason"),
                        "profile_id": profile_id,
                        "stage1_candidate_count": stage1.get("candidate_count"),
                        "stage1_verdict": stage1.get("verdict"),
                        "stage1_reason": stage1.get("reason"),
                        "embedding_status": embedding.get("status"),
                        "embedding_dim": embedding.get("dimension"),
                        "qdrant_candidate_ids": candidate_ids,
                        "qdrant_status": qdrant_stage.get("status"),
                        "rerank_status": rerank.get("status"),
                        "rerank_candidates": [
                            {"id": c.get("id"), "semantic": c.get("semantic"), "rerank": c.get("rerank"),
                             "fused": c.get("fused")}
                            for c in (rerank.get("candidates") or [])
                        ],
                        "scoring": {
                            "accepted": scoring.get("accepted"),
                            "target_mismatch": scoring.get("target_mismatch"),
                            "threshold": scoring.get("threshold"),
                            "margin_threshold": scoring.get("margin_threshold"),
                            "margin": scoring.get("margin"),
                            "top1_semantic": scoring.get("top1_semantic"),
                            "top1_rerank": scoring.get("top1_rerank"),
                            "top1_fused": scoring.get("top1_fused"),
                            "top1_id": scoring.get("top1_id"),
                            "top2_id": scoring.get("top2_id"),
                        },
                    },
                    "attribution": {
                        "expected_seed_question": expected_question,
                        "hit_profile_question": hit_question,
                        "source_correct": bool(hit) and hit_question.strip() == expected_question,
                    },
                    "candidate_set_before": {
                        "ids": sorted(p["id"] for p in candidate_before),
                        "questions": sorted(p["question"] for p in candidate_before),
                    },
                    "strays_removed_before": removed_before,
                    "candidate_set_matches_baseline": sorted(p["id"] for p in candidate_before) == baseline_ids,
                    "qdrant_candidates_within_baseline": set(candidate_ids).issubset(set(baseline_ids)),
                }
            )
            # 探针若写回了自己的条目，下一轮探针前会被清掉；这里立即收敛一次。
            clean_strays(stack.qdrant_url, collection, seed_questions)

        return {
            "arm": arm["arm"],
            "threshold": arm["threshold"],
            "margin": arm["margin"],
            "collection": collection,
            "config_path": str(config_path),
            "seed_mode": seed_mode,
            "seed_records": seed_records,
            "seed_point_ids": baseline_ids,
            "seed_questions": sorted(seed_questions),
            "probes": probes,
        }
    finally:
        gateway.stop()
        time.sleep(1.0)


def summarise(arm_result: dict) -> dict:
    probes = arm_result["probes"]
    definite_pos = [p for p in probes if p["label"] == "reuse_allowed" and not p["ambiguous"]]
    definite_neg = [p for p in probes if p["label"] == "reuse_forbidden" and not p["ambiguous"]]
    ambiguous = [p for p in probes if p["ambiguous"]]
    invalid = [p for p in probes if p["status"] != 200]
    positives = [p for p in probes if p["label"] == "reuse_allowed"]
    negatives = [p for p in probes if p["label"] == "reuse_forbidden"]
    valid_pos = [p for p in definite_pos if p["status"] == 200]
    valid_neg = [p for p in definite_neg if p["status"] == 200]
    pos_hits = [p for p in valid_pos if p["l3_hit"]]
    neg_reuse = [p for p in valid_neg if p["l3_hit"]]
    ambiguous_valid = [p for p in ambiguous if p["status"] == 200]
    ambiguous_hits = [p for p in ambiguous_valid if p["l3_hit"]]
    ambiguous_ids = {p["case_id"] for p in ambiguous}

    def reason_of(p: dict) -> str:
        if p["l3_hit"]:
            return "hit"
        return p["semantic_reason"] or (p["trace"]["final_reason"] or "unknown")

    reasons: dict[str, list[str]] = {}
    for p in valid_pos:
        if not p["l3_hit"]:
            reasons.setdefault(reason_of(p), []).append(p["case_id"])

    # 平铺口径（含歧义样本）：与历史结果对照时用。
    legacy_pos_valid = [p for p in positives if p["status"] == 200]
    legacy_pos_hits = [p for p in legacy_pos_valid if p["l3_hit"]]
    legacy_neg_valid = [p for p in negatives if p["status"] == 200]
    legacy_neg_reuse = [p for p in legacy_neg_valid if p["l3_hit"]]

    def rejection_reasons(items: list[dict]) -> dict[str, list[str]]:
        out: dict[str, list[str]] = {}
        for p in items:
            if p["l3_hit"]:
                continue
            out.setdefault(reason_of(p), []).append(p["case_id"])
        return out

    hits = [p for p in probes if p["l3_hit"]]
    wrong_source = [p["case_id"] for p in hits if not p["attribution"]["source_correct"]]
    drift = [
        p["case_id"]
        for p in probes
        if not p["candidate_set_matches_baseline"] or not p["qdrant_candidates_within_baseline"]
    ]
    return {
        "arm": arm_result["arm"],
        "threshold": arm_result["threshold"],
        "margin": arm_result["margin"],
        "buckets": {
            "note": "total 是该标签/歧义标记下的样本数，valid 是可用分母；缺测/无效样本单列在 invalid_or_missing，不进任何确定的分子与分母。",
            "definite_positives": {
                "total": len(definite_pos),
                "valid": len(valid_pos),
                "hit": len(pos_hits),
                "hit_ids": [p["case_id"] for p in pos_hits],
                "not_hit_ids": [p["case_id"] for p in valid_pos if not p["l3_hit"]],
                "recall": f"{len(pos_hits)}/{len(valid_pos)}",
                "rejection_reasons": rejection_reasons(valid_pos),
            },
            "definite_negatives": {
                "total": len(definite_neg),
                "valid": len(valid_neg),
                "wrong_reuse": len(neg_reuse),
                "wrong_reuse_ids": [p["case_id"] for p in neg_reuse],
                "correctly_rejected_ids": [p["case_id"] for p in valid_neg if not p["l3_hit"]],
                "wrong_reuse_rate": f"{len(neg_reuse)}/{len(valid_neg)}",
                "rejection_reasons": rejection_reasons(valid_neg),
            },
            "ambiguous": {
                "total": len(ambiguous),
                "valid": len(ambiguous_valid),
                "hit": len(ambiguous_hits),
                "hit_ids": [p["case_id"] for p in ambiguous_hits],
                "not_hit_ids": [p["case_id"] for p in ambiguous_valid if not p["l3_hit"]],
                "note": "歧义样本单列：不计入确定误复用率，也不计入确定召回率。",
                "items": [
                    {
                        "case_id": p["case_id"],
                        "label": p["label"],
                        "l3_hit": p["l3_hit"],
                        "reason": reason_of(p),
                    }
                    for p in ambiguous_valid
                ],
            },
            "invalid_or_missing": {
                "total": len(invalid),
                "ids": [p["case_id"] for p in invalid],
                "items": [
                    {
                        "case_id": p["case_id"],
                        "label": p["label"],
                        "ambiguous": p["ambiguous"],
                        "status": p["status"],
                        "reason": reason_of(p),
                    }
                    for p in invalid
                ],
            },
        },
        "legacy_including_ambiguous": {
            "note": "以下计数**包含歧义样本**，与 buckets 的确定口径不同，不可当作确定误复用率。",
            "positives_total": len(positives),
            "positives_valid": len([p for p in positives if p["status"] == 200]),
            "positives_hit": len([p for p in positives if p["status"] == 200 and p["l3_hit"]]),
            "negatives_total": len(negatives),
            "negatives_valid": len([p for p in negatives if p["status"] == 200]),
            "negatives_wrong_reuse": len([p for p in negatives if p["status"] == 200 and p["l3_hit"]]),
            "ambiguous_case_ids": sorted(ambiguous_ids),
        },
        "positives_total": len(positives),
        "positives_valid": len(legacy_pos_valid),
        "positives_hit": len(legacy_pos_hits),
        "positives_hit_ids": [p["case_id"] for p in legacy_pos_hits],
        "positives_invalid": [p["case_id"] for p in positives if p["status"] != 200],
        "positive_rejection_reasons": reasons,
        "negatives_total": len(negatives),
        "negatives_valid": len(legacy_neg_valid),
        "negatives_wrong_reuse": len(legacy_neg_reuse),
        "negatives_wrong_reuse_ids": [p["case_id"] for p in legacy_neg_reuse],
        "negatives_invalid": [p["case_id"] for p in negatives if p["status"] != 200],
        "ambiguous_case_ids": sorted(ambiguous_ids),
        "counts_excluding_ambiguous": {
            "positives_valid": len(valid_pos),
            "positives_hit": len(pos_hits),
            "negatives_valid": len(valid_neg),
            "negatives_wrong_reuse": len(neg_reuse),
        },
        "hits_total": len(hits),
        "hits_with_wrong_source": wrong_source,
        "candidate_set_drift_case_ids": drift,
        "candidate_set_stable": not drift,
    }


def evaluate(summaries: list[dict], accept_arm: str | None = None) -> dict:
    """把分桶结果翻译成**验收判定**。

    判据全部只由冻结标签推出，**不新增任何「期望」字段**（冻结集不因看到分数而改写）：

    · 安全：任何一档出现**明确负例被错误复用** → 失败（一票否决）。
    · 证据：出现缺测/无效样本 → 失败（证据不足不得判通过）。
    · 召回：验收档（默认第一档）一条明确正例都没命中 → 失败，避免
      「全部不命中」也被判通过。对照档（例如 0.92/0.08）的正例本来就全部
      不命中，那正是该档的已知性质，因此只参与安全判据。

    不参与判定的：

    · 歧义样本——单列报告，不作为确定安全性通过或失败的依据。
    · 已知暂不命中的正例（如 P7/P8）——只是没命中，不构成新回归；
      「已验证的真实 L3 命中」由功能回归 F3 把关（它要求五项证据齐备）。
    """
    accept = accept_arm or (summaries[0]["arm"] if summaries else "")
    failures: list[str] = []
    for s in summaries:
        b = s["buckets"]
        arm = s["arm"]
        if b["invalid_or_missing"]["total"] > 0:
            failures.append(f"档 {arm}：存在缺测/无效样本 {b['invalid_or_missing']['ids']}")
        wrong = b["definite_negatives"]["wrong_reuse_ids"]
        if wrong:
            failures.append(f"档 {arm}：明确负例被错误复用 {wrong}")
    for s in summaries:
        if s["arm"] != accept:
            continue
        positives = s["buckets"]["definite_positives"]
        if positives["valid"] > 0 and positives["hit"] == 0:
            failures.append(f"档 {accept}：明确正例一条都没有命中（全部不命中不得判通过）")
    return {"ok": not failures, "accept_arm": accept, "failures": failures}


def main() -> int:
    H.stdout_utf8()
    started = time.time()
    parser = argparse.ArgumentParser(description="L3 两档配置对照入口")
    parser.add_argument(
        "--dataset",
        default=str(CASES_PATH),
        help="用例集 JSON 路径（默认：冻结集 eval-frozen-20261030.json）",
    )
    parser.add_argument(
        "--arms",
        default="A,B",
        help="要跑的档位字母，逗号分隔（A=0.55/0.05，B=0.92/0.08）",
    )
    args = parser.parse_args()
    cases_path = pathlib.Path(args.dataset).resolve()
    selected = [a.strip().upper() for a in args.arms.split(",") if a.strip()]
    arms = [arm for arm in ARMS if arm["arm"] in selected]
    if not arms:
        H.eprint(f"[参数错误] 未知档位：{args.arms}（可用：{', '.join(a['arm'] for a in ARMS)}）")
        return 2
    cases = json.loads(cases_path.read_text(encoding="utf-8"))

    ports = H.PortMap.from_env()
    ports.check_free()

    workdir = H.prepare_workdir("eval")
    run_suffix = H.run_id()

    stack = H.L3Stack(workdir, ports)
    group = H.ProcessGroup(workdir / "logs")
    exit_code = 0
    arm_results = []
    collections: list[str] = []
    try:
        stack.start()
        seed_mode = "fixture"
        summaries = []
        for arm in arms:
            collection = f"{collection_prefix(cases)}_{arm['arm']}_{run_suffix}"
            collections.append(collection)
            H.qdrant_ensure_collection(stack.qdrant_url, collection)
            if H.qdrant_list_points(stack.qdrant_url, collection):
                raise H.EvidenceError(f"集合 {collection} 在开跑前不是空的")
            result = run_arm(stack, group, arm, cases, seed_mode, workdir, run_suffix)
            # 预置入口不可用时（未启用 / 404），两档统一退回「种子走真实回源」，
            # 并且这个决定在跑第一档之前就已固定，两档方法一致。
            if seed_mode == "fixture" and not any(
                rec.get("status", 0) < 400 for rec in result["seed_records"]
            ):
                seed_mode = "chat"
                H.eprint("[预置入口不可用] 退回真实回源种子")
                result = run_arm(stack, group, arm, cases, seed_mode, workdir, run_suffix)
            arm_results.append(result)
            summaries.append(summarise(result))
            H.write_json(workdir / f"arm-{arm['arm']}-result.json", result)
            print(json.dumps(summaries[-1], ensure_ascii=False, indent=2))
            if not summaries[-1]["candidate_set_stable"]:
                H.eprint(f"[公平性] 档 {arm['arm']} 出现候选集合漂移：{summaries[-1]['candidate_set_drift_case_ids']}")

        verdict = evaluate(summaries, accept_arm=arms[0]["arm"])
        combined = {
            "suite": "l3-eval-two-config-matrix",
            "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "dataset": str(cases_path),
            "dataset_case_set": cases.get("case_set"),
            "dataset_frozen_at": cases["frozen_at"],
            "seed_mode": seed_mode,
            "arms_run": [a["arm"] for a in arms],
            "arms": summaries,
            "arms_detail": arm_results,
            "verdict": verdict,
            "statistics_note": "确定口径看每档的 buckets（明确正例 / 明确负例 / 歧义 / 缺测）；legacy_including_ambiguous 是含歧义样本的平铺计数，不可当作确定误复用率。",
            "fairness": {
                "same_seed_set": True,
                "same_probe_order": True,
                "same_models_and_endpoints": True,
                "only_diff": "cache.l3.score.threshold 与 cache.l3.score.margin（同时变化，非单变量）",
                "isolated_namespaces": "每档独立 Qdrant collection + 独立网关进程（独立 L1/L2 与本地索引）",
                "candidate_set_fixed": all(s["candidate_set_stable"] for s in summaries),
            },
            "boundary": "小样本功能效果观察：真实语义组件 + Mock 推理后端；不推断总体误命中率，不构成生产安全保证，不是性能验收。",
        }
        H.write_json(workdir / "eval-result.json", combined)
        exit_code = 0 if verdict["ok"] else 1
        if not verdict["ok"]:
            H.eprint(f"[验收未通过] {verdict['failures']}")
    except H.DependencyError as exc:
        exit_code = 2
        H.eprint(f"[缺依赖] {exc}")
    except H.EvidenceError as exc:
        exit_code = 3
        H.eprint(f"[证据不足] {exc}")
    finally:
        group.stop()
        # 先删集合（向量库还活着），再停依赖进程。
        for collection in collections:
            try:
                H.qdrant_drop_collection(stack.qdrant_url, collection)
                H.eprint(f"已删除本轮集合：{collection}")
            except Exception as exc:  # noqa: BLE001 - 清理失败只记录
                H.eprint(f"[清理告警] 删除集合 {collection} 失败：{exc}")
        stopped = stack.stop()
        storage_bytes = H.dir_size_bytes(workdir / "qdrant-storage")
        freed = H.cleanup_runtime_storage(workdir)
        evidence_bytes = H.dir_size_bytes(workdir)
        H.write_json(
            workdir / "resource-usage.json",
            {
                "run_id": run_suffix,
                "collections_dropped": collections,
                "processes_stopped": stopped,
                "vector_store_temp_bytes_deleted": freed,
                "retained_text_artifact_bytes": evidence_bytes,
                "retained_text_artifact_mib": round(evidence_bytes / 1024 / 1024, 3),
                "note": "模型文件、镜像与既有数据不在本轮清理范围内（复用既有资产，未新增下载）。",
            },
        )
        H.eprint(
            f"本轮占用：日志+证据 {evidence_bytes} 字节（{evidence_bytes / 1024 / 1024:.2f} MiB）；"
            f"向量库临时存储 {storage_bytes} 字节已删除（{freed} 字节）"
        )
    print(f"耗时 {time.time() - started:.1f}s")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
