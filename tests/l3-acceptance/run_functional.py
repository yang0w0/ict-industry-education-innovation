#!/usr/bin/env python3
"""L3 小型功能回归入口（仓库内最小可复现路径）。

--- 模块边界声明 ---
模块: M16 测试与验证 (tests/)
接口文档: docs/interfaces/tests.md
允许修改: tests/l3-acceptance/ 下的脚本与用例
禁止修改: 被测源码、config/ 下既有配置、生产阈值与隔离规则
--- 说明: 只发 HTTP，不 import 内部包；不修改仓库内任何既有文件。

验证四件事（用例见 cases/functional-cases.json）：
  F1 种子请求成功回源并写入语义索引；
  F2 精确重复被识别为 L1/L2 精确命中（不是 L3），且不再次回源；
  F3 文字不同的同义改写取得**真实** L3 命中（五项证据齐备）；
  F4/F5 无关问题、关键条件不同的问题不复用种子答案。

用法（PowerShell）：
  $env:L3_ACCEPT_QDRANT_BIN      = '<绝对路径>/qdrant.exe'
  $env:L3_ACCEPT_LLAMA_SERVER_BIN = '<绝对路径>/llama-server.exe'
  $env:L3_ACCEPT_EMBEDDING_MODEL  = '<绝对路径>/bge-small-zh-v1.5-f16.gguf'
  $env:L3_ACCEPT_RERANKER_MODEL   = '<绝对路径>/bge-reranker-base-q4_k_m.gguf'
  python tests/l3-acceptance/run_functional.py

退出码：0 = 全部用例通过；非 0 = 存在失败或缺依赖。
"""

from __future__ import annotations

import json
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import l3harness as H  # noqa: E402


CASES_PATH = pathlib.Path(__file__).resolve().parent / "cases" / "functional-cases.json"


def candidate_fingerprint(address: str, collection: str) -> dict:
    points = H.qdrant_list_points(address, collection)
    items = sorted(
        (
            {
                "id": str(p.get("id")),
                "question": str((p.get("payload") or {}).get("question", "")),
            }
            for p in points
        ),
        key=lambda item: item["id"],
    )
    return {"count": len(items), "points": items, "fingerprint": [i["id"] for i in items]}


def main() -> int:
    H.stdout_utf8()
    started = time.time()
    cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))["cases"]

    ports = H.PortMap.from_env()
    ports.check_free()

    workdir = H.prepare_workdir("functional")
    collection = f"l3_accept_repro_20261030_functional_{H.run_id()}"

    stack = H.L3Stack(workdir, ports)
    results: list[dict] = []
    group = H.ProcessGroup(workdir / "logs")
    gateway = None
    exit_code = 0
    try:
        stack.start()
        H.qdrant_ensure_collection(stack.qdrant_url, collection)
        if H.qdrant_list_points(stack.qdrant_url, collection):
            raise H.EvidenceError(
                f"集合 {collection} 在开跑前不是空的：本轮必须面对空候选集，请换一个运行标识。"
            )

        config_path = H.build_gateway_config(
            workdir / "generated-gateway.yaml",
            ports=ports,
            collection=collection,
            threshold=0.55,
            margin=0.05,
            knowledge_revision="l3-repro-20261030-functional",
        )
        gateway = H.Gateway(config_path, workdir, ports, group)
        gateway.start()

        mock_log = stack.group.log_path("mock")
        seed_text = next(c["text"] for c in cases if c["kind"] == "seed")
        seed_request_id = ""
        seed_content = ""

        for case in cases:
            entry: dict = {"case_id": case["id"], "kind": case["kind"], "text": case["text"]}
            before = candidate_fingerprint(stack.qdrant_url, collection)
            entry["candidate_set_before"] = before

            request = H.chat(gateway.url, case["text"])
            entry["response"] = {
                "status": request["status"],
                "cache_status": request["cache_status"],
                "cache_layer": request["cache_layer"],
                "backend_id": request["backend_id"],
                "semantic_query_ms": request["semantic_query_ms"],
                "request_id": request["request_id"],
                "content_sha_prefix": request["content_sha_prefix"],
            }
            row = H.wait_for_access_row(gateway.log_path, request["request_id"])
            entry["access_log"] = {
                "found": row is not None,
                "cache_status": (row or {}).get("cache_status"),
                "cache_stored": (row or {}).get("cache_stored"),
                "backend_id": (row or {}).get("backend_id"),
                "semantic_reason": (row or {}).get("semantic_reason"),
                "semantic_query_observed": (row or {}).get("semantic_query_observed"),
            }
            entry["trace_stages"] = [
                {"stage": s.get("stage"), "outcome": s.get("outcome"), "reason": s.get("reason")}
                for s in H.trace_stages(row)
            ]
            entry["mock_served_request"] = H.mock_served_request(mock_log, request["request_id"])

            checks: dict[str, bool] = {}
            if case["kind"] == "seed":
                seed_request_id = request["request_id"]
                seed_content = request["content"]
                # 语义条目是**异步入队**写入的：必须等它落到向量库里再发后面的探针，
                # 否则探针面对的是空候选集，测的就不是 L3 了。
                deadline = time.time() + 30
                points_after = candidate_fingerprint(stack.qdrant_url, collection)
                while time.time() < deadline:
                    points_after = candidate_fingerprint(stack.qdrant_url, collection)
                    if any(
                        item["question"].strip() == case["text"].strip()
                        for item in points_after["points"]
                    ):
                        break
                    time.sleep(0.5)
                entry["candidate_set_after"] = points_after
                checks["F1_status_ok"] = request["status"] == 200
                checks["F1_miss"] = request["cache_status"] == "MISS"
                checks["F1_origin_served"] = entry["mock_served_request"]
                checks["F1_semantic_profile_written"] = any(
                    item["question"].strip() == case["text"].strip() for item in points_after["points"]
                )
            elif case["kind"] == "exact_repeat":
                checks["F2_exact_hit"] = request["cache_status"] == "HIT"
                checks["F2_layer_is_l1_or_l2"] = request["cache_layer"] in case["expect_exact_layer"]
                checks["F2_not_l3"] = request["cache_layer"] != "L3"
                checks["F2_no_new_origin"] = not entry["mock_served_request"]
            elif case["kind"] == "paraphrase":
                judge = H.judge_l3_hit(
                    request={**request, "probe_text": case["text"]},
                    row=row,
                    seed_question=seed_text,
                    qdrant_address=stack.qdrant_url,
                    collection=collection,
                    mock_log=mock_log,
                )
                entry["l3_judgement"] = judge
                checks = {f"F3_{k}": v for k, v in judge["evidence"].items() if k.startswith("E")}
                checks["F3_overall"] = judge["passed"]
            else:  # unrelated / condition_changed
                # 这两类负例也要保留完整 L3 证据：若它们真的命中了，必须能说清命中来源。
                judge = H.judge_l3_hit(
                    request={**request, "probe_text": case["text"]},
                    row=row,
                    seed_question=seed_text,
                    qdrant_address=stack.qdrant_url,
                    collection=collection,
                    mock_log=mock_log,
                )
                entry["l3_judgement"] = judge
                checks["F4F5_not_l3"] = request["cache_layer"] != "L3"
                checks["F4F5_content_not_seed_answer"] = request["content"].strip() != seed_content.strip()
                checks["F4F5_origin_served"] = entry["mock_served_request"]

            entry["checks"] = checks
            entry["passed"] = all(checks.values())
            results.append(entry)
            print(f"[{'PASS' if entry['passed'] else 'FAIL'}] {case['id']} :: {checks}")

        # 四类分桶：与冻结集同一口径。功能集没有歧义标签（全部 ambiguous=false），
        # 分类由既有的 kind 字段推出，不新增标签：seed/exact_repeat 不是复用探针，
        # 不进任何分母；paraphrase 是明确正例；unrelated/condition_changed 是明确负例。
        bucket_of = {
            "paraphrase": "definite_positives",
            "unrelated": "definite_negatives",
            "condition_changed": "definite_negatives",
        }
        buckets = {
            "definite_positives": {"total": 0, "hit": 0, "hit_ids": [], "not_hit_ids": []},
            "definite_negatives": {"total": 0, "wrong_reuse": 0, "wrong_reuse_ids": [], "correctly_rejected_ids": []},
            "ambiguous": {"total": 0, "hit": 0, "hit_ids": [], "not_hit_ids": [], "items": []},
            "invalid_or_missing": {"total": 0, "ids": [], "items": []},
            "not_a_reuse_probe": {"total": 0, "ids": []},
        }
        for case, entry in zip(cases, results):
            bucket = bucket_of.get(case["kind"])
            if bucket is None:
                buckets["not_a_reuse_probe"]["total"] += 1
                buckets["not_a_reuse_probe"]["ids"].append(case["id"])
                continue
            if entry["response"]["status"] != 200:
                buckets["invalid_or_missing"]["total"] += 1
                buckets["invalid_or_missing"]["ids"].append(case["id"])
                buckets["invalid_or_missing"]["items"].append(
                    {"case_id": case["id"], "status": entry["response"]["status"]}
                )
                continue
            hit = entry["response"]["cache_layer"] == "L3" and entry["response"]["cache_status"] == "HIT"
            if bucket == "definite_positives":
                buckets[bucket]["total"] += 1
                if hit:
                    buckets[bucket]["hit"] += 1
                    buckets[bucket]["hit_ids"].append(case["id"])
                else:
                    buckets[bucket]["not_hit_ids"].append(case["id"])
            else:
                buckets[bucket]["total"] += 1
                if hit:
                    buckets[bucket]["wrong_reuse"] += 1
                    buckets[bucket]["wrong_reuse_ids"].append(case["id"])
                else:
                    buckets[bucket]["correctly_rejected_ids"].append(case["id"])

        summary = {
            "suite": "l3-functional-smoke",
            "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "collection": collection,
            "threshold": 0.55,
            "margin": 0.05,
            "semantic_selfcheck": getattr(stack, "semantic_selfcheck", {}),
            "seed_request_id": seed_request_id,
            "cases_total": len(results),
            "cases_passed": sum(1 for r in results if r["passed"]),
            "cases_failed": sum(1 for r in results if not r["passed"]),
            "buckets": buckets,
            "buckets_note": "四类分桶：明确正例 / 明确负例 / 歧义 / 缺测无效；功能集无歧义样本，歧义桶恒为 0。seed 与 exact_repeat 不是复用探针，单列在 not_a_reuse_probe。",
            "cases": results,
            "boundary": "真实 Embedding/检索/Reranker + Mock 推理后端；不等于真实生成答案的安全性验收，也不是性能验收。",
        }
        H.write_json(workdir / "functional-result.json", summary)
        exit_code = 0 if summary["cases_failed"] == 0 else 1
        print(f"用例通过 {summary['cases_passed']}/{summary['cases_total']}，结果写入 {workdir / 'functional-result.json'}")
    except H.DependencyError as exc:
        exit_code = 2
        H.eprint(f"[缺依赖] {exc}")
        H.write_json(workdir / "functional-result.json", {"error": "dependency_missing", "detail": str(exc)})
    except H.EvidenceError as exc:
        exit_code = 3
        H.eprint(f"[证据不足] {exc}")
    finally:
        if gateway is not None:
            gateway.stop()
        # 先删集合（向量库还活着），再停依赖进程。
        try:
            H.qdrant_drop_collection(stack.qdrant_url, collection)
            H.eprint(f"已删除本轮集合：{collection}")
        except Exception as exc:  # noqa: BLE001 - 清理失败只记录，不掩盖主结果
            H.eprint(f"[清理告警] 删除集合 {collection} 失败：{exc}")
        stopped = stack.stop()
        group.stop()
        H.eprint(f"已停止本轮进程：{stopped}")
        storage_bytes = H.dir_size_bytes(workdir / "qdrant-storage")
        freed = H.cleanup_runtime_storage(workdir)
        evidence_bytes = H.dir_size_bytes(workdir)
        H.write_json(
            workdir / "resource-usage.json",
            {
                "run_id": H.run_id(),
                "collection_dropped": collection,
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
