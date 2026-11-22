"""Offline plan assembly only. Never creates volumes, sends HTTP or edits ledger."""
import hashlib
import json
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
EVIDENCE = HERE.parents[1]
SOURCE = EVIDENCE.parent / "routecache-final-engineering-20261106"
OLD = EVIDENCE / "c32-online-execution-v5-20261106/qdrant-plan.json"


def identity(p):
    b = p.read_bytes()
    return {"path": str(p), "bytes": len(b), "sha256": hashlib.sha256(b).hexdigest()}


def write(name, value):
    with (HERE / name).open("x", encoding="utf-8") as f:
        json.dump(value, f, ensure_ascii=False, indent=2)
        f.write("\n")


old = json.loads(OLD.read_text(encoding="utf-8"))
cfg = json.loads((SOURCE / "config/config.final.acceptance.yaml").read_text(encoding="utf-8"))
nonce = str(uuid.uuid5(uuid.NAMESPACE_URL, "routecache/final-executable-prep/20261107/diagnostic-once"))
namespace = uuid.UUID(nonce)
collection = "finaldiag_" + namespace.hex[:16]
semantic_collection = cfg["cache"]["l3"]["vector_store"]["collection"]
keys = old["required_keyword_indexes"]


def request(step_id, phase, service, method, path, body=None, timeout=2, assertions=None, **extra):
    result = {"id": step_id, "phase": phase, "action": "http_request", "timeout_seconds": timeout,
              "max_attempts": 1, "controller_http_min": 1, "controller_http_max": 1,
              "request": {"service": service, "method": method, "path": path, "body": body,
                          "request_uuid": str(uuid.uuid5(namespace, step_id)),
                          "headers": {"Content-Type": "application/json", "X-Request-Id": str(uuid.uuid5(namespace, step_id))}},
              "assertions": assertions or [{"op": "http_status", "value": 200}]}
    result.update(extra)
    return result


original = [request("q-health", "qdrant-original200", "qdrant", "GET", "/healthz")]
base = "/collections/" + collection
original.append(request("q-create", "qdrant-original200", "qdrant", "PUT", base, old["collection_body"], assertions=[{"op": "qdrant_result_true"}]))
for n, key in enumerate(keys):
    original.append(request(f"q-index-{n}", "qdrant-original200", "qdrant", "PUT", base+"/index?wait=true", {"field_name": key, "field_schema": "keyword"}, assertions=[{"op": "qdrant_operation_completed"}]))
for epoch in range(8):
    for chunk in range(8):
        original.append(request(f"q-e{epoch}-upsert-{chunk}", "qdrant-original200", "qdrant", "PUT", base+"/points?wait=true",
                                {"$recipe": "original-contract2-points", "epoch": epoch, "start": chunk*256+1, "count": 256, "keys": keys}, assertions=[{"op": "qdrant_operation_completed"}]))
    payload = {key: f"contract2-epoch{epoch:02d}-updated-k{n}-synthetic" for n, key in enumerate(keys)}
    original.append(request(f"q-e{epoch}-payload", "qdrant-original200", "qdrant", "POST", base+"/points/payload?wait=true", {"payload": payload, "points": list(range(1, 2049))}, assertions=[{"op": "qdrant_operation_completed"}]))
    original.append(request(f"q-e{epoch}-delete", "qdrant-original200", "qdrant", "POST", base+"/points/delete?wait=true", {"points": list(range(1, 1025))}, assertions=[{"op": "qdrant_operation_completed"}], epoch_not_before_seconds=(epoch+1)*6, epoch_clock="first_epoch_start; wait deadline is inside original200"))
for chunk in range(8):
    ids = list(range(1025+chunk*128, 1025+(chunk+1)*128))
    original.append(request(f"q-payload-read-{chunk}", "qdrant-original200", "qdrant", "POST", base+"/points", {"ids": ids, "with_payload": True, "with_vector": False}, assertions=[{"op": "qdrant_exact_ids_payload", "ids": ids, "payload": payload, "diagnostic_synthetic": True}]))
original += [
    request("q-vector-read", "qdrant-original200", "qdrant", "POST", base+"/points", {"ids": list(range(1025, 1057)), "with_payload": False, "with_vector": True}, assertions=[{"op": "qdrant_original_vectors", "epoch": 7, "dimensions": 512, "recipe": "original-contract2-points"}]),
    request("q-count", "qdrant-original200", "qdrant", "POST", base+"/points/count", {"exact": True}, assertions=[{"op": "json_equal", "pointer": "/result/count", "value": 1024}]),
    request("q-info", "qdrant-original200", "qdrant", "GET", base, assertions=[{"op": "qdrant_schema_optimizer_exact", "indexes": keys, "vectors": old["collection_body"]["vectors"], "optimizer": old["optimizer_evidence"]["config"], "status": "green", "optimizer_status": "ok", "reported_points_count": "approximate; never substitutes exact count"}]),
]
assert len(original) == 101

startup = []
for role, path in (("embedding", "/health"), ("reranker", "/health"), ("mock-a", "/health"), ("mock-b", "/health"), ("gateway", "/healthz")):
    startup.append(request("ready-"+role, "remaining-stack180", role, "GET", path,
                           action="ready_owned_role", max_attempts=10, controller_http_min=1, controller_http_max=10,
                           poll_interval_seconds=.5, readiness_non200_preserved=True, business_retry=False,
                           precondition="exact owned PID/listener exists; all roles share one180s deadline"))
startup += [
    request("actual-embedding", "remaining-stack180", "embedding", "POST", "/v1/embeddings", {"model": cfg["cache"]["l3"]["embedding"]["model"], "input": ["RouteCache synthetic acceptance "+nonce]}, timeout=5, assertions=[{"op": "embedding_finite_vector", "dimensions": 512}, {"op": "bound_real_asset_identity", "role": "embedding"}]),
    request("actual-reranker", "remaining-stack180", "reranker", "POST", "/rerank", {"model": cfg["cache"]["l3"]["reranker"]["model"], "query": "第二级缓存的有效期是多少？", "documents": ["第二级缓存有效期为1800秒。", "本次非相关合成记录："+nonce]}, timeout=5, assertions=[{"op": "rerank_finite_scores_exact_indices", "indices": [0, 1]}, {"op": "bound_real_asset_identity", "role": "reranker"}]),
    request("semantic-collection", "remaining-stack180", "qdrant", "PUT", "/collections/"+semantic_collection, old["collection_body"], assertions=[{"op": "qdrant_result_true"}], precondition="before gateway process startup; new independent empty collection"),
]

system = "RouteCache合成验收；隔离编号："+nonce+"。固定配置：第一级缓存TTL为30秒，第二级共享缓存TTL为1800秒，第三级语义缓存TTL为86400秒。"
chat = {"model": "DeepSeek33BV3", "messages": [{"role": "system", "content": system}, {"role": "user", "content": "第二级缓存的有效期是多少？"}], "temperature": 0, "max_tokens": 96, "stream": True}


def chat_step(step_id, body, outcome, layer=None, timeout=10, origins=0, **extra):
    checks = [{"op": "http_status", "value": 200}, {"op": "nonempty_visible_content"}, {"op": "single_complete_sse_done"},
              {"op": "header_equal", "name": "X-Cache-Status", "value": outcome},
              {"op": "physical_mock_execution_count", "server_request_id_ref": step_id, "value": origins},
              {"op": "record_server_request_id_and_bind_client_uuid", "client_uuid_ref": step_id}]
    if layer:
        checks += [{"op": "header_equal", "name": "X-Cache-Layer", "value": layer}, {"op": "visible_payload_equal", "reference": "chat-base-miss"}, {"op": "stored_hit_not_merge_waiter"}]
    return request(step_id, "real-functions120", "gateway", "POST", "/v1/chat/completions", body, timeout,
                   checks, action="gateway_sse", auth_env="FINAL_BUSINESS_KEY", **extra)


functional = [
    request("models", "real-functions120", "gateway", "GET", "/v1/models", assertions=[{"op": "model_ids_contain", "values": ["DeepSeek33BV3", "test-model-b"]}], auth_env="FINAL_BUSINESS_KEY"),
    request("cache-before", "real-functions120", "gateway", "GET", "/debug/cache", auth_env="FINAL_BUSINESS_KEY", assertions=[{"op": "cache_enabled_full_memory_L2"}, {"op": "semantic_failures_timeouts_zero"}]),
    request("mock-a-before", "real-functions120", "mock-a", "GET", "/admin/status"),
    request("mock-b-before", "real-functions120", "mock-b", "GET", "/admin/status"),
    chat_step("chat-base-miss", chat, "MISS", origins=1),
    chat_step("chat-L2", chat, "HIT", "L2", timeout=3, requires=["chat-base-miss.complete"]),
    chat_step("chat-L1", chat, "HIT", "L1", timeout=3, requires=["chat-L2.complete"], admission="min_frequency2; first L2 read promotes; next read L1; all three begin/end within30s TTL"),
]


def wait_stats(step_id, stores, timeout):
    return request(step_id, "real-functions120", "gateway", "GET", "/debug/cache", timeout=2,
                   action="wait_cache_stats", auth_env="FINAL_BUSINESS_KEY", max_attempts=6,
                   controller_http_min=1, controller_http_max=6, shared_deadline_seconds=timeout,
                   poll_interval_seconds=.5, business_retry=False,
                   assertions=[{"op": "json_gte", "pointer": "/semantic_l3/stores", "value": stores},
                               {"op": "json_equal", "pointer": "/semantic_l3/stage1_index/ready", "value": True},
                               {"op": "json_gte", "pointer": "/semantic_l3/stage1_index/entries", "value": stores},
                               {"op": "semantic_failures_timeouts_zero"}],
                   note="successful Put increments stores then synchronous index add; no blind chat repeat, no sleep-only visibility claim; route wrapper must be resolved from final API response contract")


functional.append(wait_stats("wait-first-profile", 1, 12))
variant = json.loads(json.dumps(chat))
variant["messages"][-1]["content"] = "第二层缓存的有效期是多少？"
functional.append(chat_step("chat-L3-rewrite", variant, "HIT", "L3", timeout=8,
                            requires=["wait-first-profile.assertions_pass"],
                            extra_assertions=[{"op": "raw_request_sha_differs", "reference": "chat-base-miss"}, {"op": "semantic_not_exact_backfill"}],
                            semantic_pair_provenance="TestSemanticLookupAcceptsOrdinalCacheLayerAliases; actual models still require real result; no guaranteed performance inference"))
model_b = json.loads(json.dumps(chat));model_b["model"] = "test-model-b"
other_params = json.loads(json.dumps(chat));other_params["max_tokens"] = 64
functional += [chat_step("chat-model-isolation", model_b, "MISS", origins=1), chat_step("chat-parameter-isolation", other_params, "MISS", origins=1)]
nonstream = json.loads(json.dumps(chat));nonstream.update(stream=False, temperature=.7);nonstream["messages"][-1]["content"] = "合成非流式请求 "+nonce
functional.append(request("chat-nonstream", "real-functions120", "gateway", "POST", "/v1/chat/completions", nonstream, timeout=6,
                          auth_env="FINAL_BUSINESS_KEY", assertions=[{"op": "http_status", "value": 200}, {"op": "openai_nonempty_message"}, {"op": "header_equal", "name": "X-Cache-Status", "value": "BYPASS"}, {"op": "physical_mock_execution_count", "value": 1}]))
cancel_body = json.loads(json.dumps(chat));cancel_body["temperature"] = .7;cancel_body["messages"][-1]["content"] = "合成取消请求 "+nonce
functional.append(request("chat-cancel", "real-functions120", "gateway", "POST", "/v1/chat/completions", cancel_body, timeout=6,
                          action="gateway_cancel", auth_env="FINAL_BUSINESS_KEY", cancel_trigger="first_nonempty_visible_content; before observing DONE", first_visible_timeout_seconds=3, drain_timeout_seconds=3,
                          assertions=[{"op": "header_equal", "name": "X-Cache-Status", "value": "BYPASS"}, {"op": "physical_mock_execution_count", "value": 1}, {"op": "mock_executed_units_positive"}, {"op": "mock_terminal_canceled_or_incomplete"}, {"op": "gateway_client_cancel_terminal"}, {"op": "real_work_eventually_zero"}],
                          cancellation_is_successful_test_not_successful_generation=True, require_complete_generation=False))
functional.append(wait_stats("wait-final-profiles", 3, 8))
functional += [
    request("bad-key", "real-functions120", "gateway", "POST", "/v1/chat/completions", chat, assertions=[{"op": "http_status", "value": 401}, {"op": "physical_mock_execution_count", "value": 0}], auth_literal="synthetic-invalid-key"),
    request("instances-after", "real-functions120", "gateway", "GET", "/debug/instances", auth_env="FINAL_BUSINESS_KEY", assertions=[{"op": "all_real_work_zero", "fields": ["inflight", "reserved", "tokens_inflight", "active_decode"]}]),
    request("mock-a-after", "real-functions120", "mock-a", "GET", "/admin/status"),
    request("mock-b-after", "real-functions120", "mock-b", "GET", "/admin/status"),
    request("cache-after", "real-functions120", "gateway", "GET", "/debug/cache", auth_env="FINAL_BUSINESS_KEY", assertions=[{"op": "semantic_failures_timeouts_zero"}, {"op": "three_stored_hits_layers_L2_L1_L3"}, {"op": "no_false_positive_samples"}]),
    request("semantic-scroll", "real-functions120", "qdrant", "POST", "/collections/"+semantic_collection+"/points/scroll", {"limit": 64, "with_payload": True, "with_vector": True}, assertions=[{"op": "semantic_three_scoped_records", "model_ids": ["DeepSeek33BV3", "test-model-b"], "revision": "test-model-a-r1", "generation_constraints": [96, 64], "same_prompt_scope": True}, {"op": "vectors_finite", "dimensions": 512}, {"op": "record_values_visible_payload_equal_origins", "references": ["chat-base-miss", "chat-model-isolation", "chat-parameter-isolation"]}, {"op": "save_exact_point_ids_for_next_read"}]),
    request("semantic-exact-count", "real-functions120", "qdrant", "POST", "/collections/"+semantic_collection+"/points/count", {"exact": True}, assertions=[{"op": "json_equal", "pointer": "/result/count", "value": 3}]),
    request("semantic-retrieve", "real-functions120", "qdrant", "POST", "/collections/"+semantic_collection+"/points", {"ids": {"$ref": "semantic-scroll.exact_point_ids"}, "with_payload": True, "with_vector": True}, assertions=[{"op": "all_selected_ids_payload_vectors_equal_previous_read", "reference": "semantic-scroll"}]),
]

diagnostic = {
    "schema": "routecache_final_real_diagnostic_plan_v1", "status": "DRAFT_OFFLINE_NOT_ADMITTED", "nonce": nonce,
    "charge_seconds": 560,
    "stages": [{"id": "volume-bind10", "seconds": 10}, {"id": "qdrant-original200", "seconds": 200}, {"id": "remaining-stack180", "seconds": 180}, {"id": "real-functions120", "seconds": 120}, {"id": "stop-shared40", "seconds": 40}, {"id": "accounting10", "seconds": 10}],
    "stage_clock": "absolute serial deadlines anchored once; calls/helpers receive min(request_timeout,stage_remaining,group_remaining); no deadline reset or added retry window",
    "volume_bind": {"action": "volume_bind", "actual_API": True, "capacity_caps_bytes": {"data": 268435456, "report": 33554432}, "full_volume_bitmap_single_call": True, "continuous_upper_bound": "only after actual fixed-device/write-confinement proof; bitmap remains point sample", "all_synchronous_OS_calls": "separate exact-owned helper process with shared deadlines; overrun is FAIL and unexited state retained"},
    "qdrant": {"start_count": 1, "startup_and_health_inside_original200": True, "HTTP_total": 101, "HTTP_health": 1, "HTTP_business": 100, "setup": 9, "mutation": 80, "final": 11, "steps": original,
                "body_recipe": "For id i:512 zero floats except[(i-1)%512]=1.0; payload key n is contract2-e{epoch:02d}-p{i:04d}-k{n}-synthetic; diagnostic_synthetic=true. Original vectors/payload/index/optimizer parameters unchanged.", "epochs": 8, "epoch_seconds": 6, "fullscope_samples": 2, "fullscope_each_max_seconds": 45, "fullscope_runs_during_epoch_mutation": True, "no_second_qdrant_restart": True},
    "remaining_roles": {"roles": ["embedding", "reranker", "mock-a", "mock-b", "gateway"], "one_shared_deadline_seconds": 180, "steps": startup, "qdrant_reused_without_restart": True, "local_stack_start_loop_not_accepted": "existing per-role120s unbounded readiness loop must not be called unmodified"},
    "functional_steps": functional,
    "controller_HTTP": {"minimum": sum(x["controller_http_min"] for x in original+startup+functional), "maximum": sum(x["controller_http_max"] for x in original+startup+functional), "original101": 101, "new_fixed28": 28, "extra_stats_wait_min": 2, "extra_stats_wait_max": 12, "readiness_min": 5, "readiness_max": 50, "all_attempts_including_readiness_non200_and_stats_waits_recorded": True, "business_retries": 0},
    "application_internal_HTTP": {"count": "actual variable, recorded separately from controller count", "deadline": "all within same startup/function/workgroup clocks", "max_total": 2048, "includes": ["Gateway startup ProbeSemantic embedding/rerank/Qdrant", "Gateway native eight-index maintenance", "profile writes and local-index metadata/vector refresh", "actual foreground L3 embedding/search/rerank", "health/metrics collector calls"], "unexpected_or_missing_evidence": "FAIL, never infer zero; provenance hook must be ready before real activation"},
    "functional_time_partition_seconds": {"initial_gets": 8, "base_L2_L1": 16, "wait_first_profile": 12, "L3_rewrite": 8, "model_and_parameter_misses": 20, "nonstream": 6, "cancel_and_drain": 6, "wait_remaining_profiles": 8, "terminal_gets": 8, "semantic_readback": 6, "bad_key": 2, "local_assertions_and_evidence_margin": 20},
    "cache_contract": {"L1_min_frequency": 2, "L1_TTL_seconds": 30, "L2_driver": "memory", "L2_TTL_seconds": 1800, "L3_mode": "enforce", "L3_stage1_refresh_ms": 3000, "L3_visibility": "stores counts successful Put, stage1_index.ready and entries observed before rewrite; enqueue accepted is not persistence; no blind sleep/chat resend", "Redis_interoperability": "NOT_TESTED; historic conditional Redis skip remains UNKNOWN"},
    "inference_denominators": {"successful": 7, "canceled": 1, "authentication_rejected": 1, "all_gateway_inference_HTTP": 9, "physical_origin_Do": 5, "stored_HIT": 3, "cancel_actual_units": "positive; no complete-generation requirement", "false_origin_on_three_HIT_or_401": "FAIL"},
    "stop": {"action": "stop_owned_shared", "seconds": 40, "first_error_latched": True, "close_requested_before_waiting_observer": True, "stop_control_sha256": "7e60e49c78893ac92b17115352bbcfd33521986d9a56330c98404c5d1181eb8a", "service_count": 6, "no_waiting_for_fresh_inventory_before_stop": True, "measure": ["failure/cancel signal", "close request", "each signal result", "each originalPID/create_time exit", "forced", "unexited", "actual exit code", "first and secondary errors"], "forced_or_unexited": "FAIL; preserve raw outcome, no success reclassification"},
    "source_refs": [identity(OLD), identity(EVIDENCE / "c32-online-execution-v5-20261106/diagnostic.py"), identity(SOURCE / "config/config.final.acceptance.yaml"), identity(SOURCE / "deploy/final/local_stack.py"), identity(SOURCE / "docs/interfaces/cache.md")],
    "activation_gates": ["approved measurement contract and budget transfer", "230s provisioning completed or explicit externally supplied-volumes alternative", "real fixed backing identity/capacity/ACL/complete write confinement", "full inventory/current memory/storage gates", "all actions/assertion operators executable and dry-run bound", "internal HTTP provenance ready; no missing request origin evidence"],
    "failure_policy": "one fixed attempt; fail/timeout/disk-full/missing-source/uncertain-capacity closes immediately with original error and charge; no second probe/restart/enlarge/rerun",
}
assert diagnostic["controller_HTTP"]["minimum"] == 131
assert diagnostic["controller_HTTP"]["maximum"] == 186
assert sum(diagnostic["functional_time_partition_seconds"].values()) == 120

from provision_contract import build_provision
provision = build_provision()

c64 = {"schema": "routecache_final_C64_short_plan_v1", "status": "DRAFT_OFFLINE_NOT_ADMITTED", "scope": "original-purpose capacity/runtime/integrity short test; not new release numerical gate", "order": ["D", "G"],
       "arm_charge_seconds": 500, "total_charge_seconds": 1000, "uses_only_C64_reserve": True,
       "per_arm_stages": [{"id": "all_owned_startup", "seconds": 180}, {"id": "native_issue", "seconds": 60}, {"id": "native_grace", "seconds": 120}, {"id": "native_export", "seconds": 60}, {"id": "native_close_and_dual_mock_drain", "seconds": 30}, {"id": "all_services_common_stop", "seconds": 40}, {"id": "accounting", "seconds": 10}],
       "profile": {"native": "AIPerf0.13.0", "concurrency": 64, "workers": 8, "record_processors": 4, "issue_seconds": 60, "benchmark_grace_seconds": 120, "request_safety_cap": 6000, "input_rule": "same frozen unique50/50 NEW/REPEAT finite master prefixes; no looping/refill/prefix length equalization", "D": "two same Mock nodes direct multi-URL round_robin; gateway/semantic services absent", "G": "same Mock parameters plus final DG22+P full L1/memoryL2/L3, online_epochs absent", "initialization_requests_per_arm": 4, "initialization_not_in_measurement": True, "fresh_independent_states_each_arm": True},
       "explicit_adapter_change": "Existing portable C32 profile defaults4workers/2processors/48000cap/600s cannot silently be used. New adapter must accept and validate8/4/6000/60 explicitly; original entry source remains untouched.",
       "resource_gates": {"prearm_stable_available_memory_bytes": 14495514624, "stable_seconds": 30, "immediately_pre_native_memory_bytes": 12884901888, "runtime_memory_bytes": 8053063680, "full_scope_inventory_required": True},
       "pass_conditions": ["each full60s native issuance not stopped by6000 cap", "all issued/success/error/cancel/timeout/UUID/SSE markers/record processors and actual concurrency accounted", "zero unexpected request errors/cancellations/timeouts/observer failures", "D never invokes gateway; G complete cache enabled with cache replay/source checks", "both physical Mock nodes actual observed drained before stop", "owned originalPID/create_time closure by the common phase deadline, no forced/unexited closure", "all resource/capacity/HTTP provenance gates pass"],
       "numeric_reporting": {"TTFT_P99_reduction_reference": .40, "all_request_TPOT_mean_reduction_reference": .30, "computed_and_disclosed": True, "release_numerical_gate": False, "release_numeric_gate_scope": "three independent C32 600s pairs only; C64 is predeclared short capacity/runtime/integrity evidence"},
       "C32_unchanged": {"pairs": [["D", "G"], ["G", "D"], ["D", "G"]], "arms": 6, "issue_seconds_each": 600, "charge_each": 1300, "charge_total": 7800, "cleanup_each": 330, "numeric_gate_every_pair": {"TTFT_P99_reduction": .4, "all_request_mean_TPOT_reduction": .3}},
       "all_sync_operations": "exact-owned subprocess helper under absolute deadlines; any overrun/unexited state FAIL and NO_GO, no extension/retry charge", "not_promised_to_pass_on_this_host": True}

ledger = identity(EVIDENCE / "load-ledger.jsonl")
budget = {"schema": "routecache_final_finite_budget_v1", "status": "DRAFT_TRANSFER_REQUIRES_USER_DECISION_NO_LEDGER_WRITE", "ledger": ledger,
          "charged_before": 64912, "total_ceiling": 86400, "unreserved_before": 5848, "protected_before": 14640, "C64_reserved_before": 1000,
          "default_B": {"provision": 230, "real_diagnostic": 605, "C32": 7800, "C64_original_reserve": 1000, "all_new_charge": 9635, "unreserved_needed_excluding_C64": 8635, "minimum_transfer_from_protected": 2787, "protected_after_transfer": 11853, "charged_if_all_activated": 74547, "unreserved_if_all_activated": 0},
          "alternative_A_only_if_external_volumes_explicitly_selected": {"provision": 0, "diagnostic": 605, "C32": 7800, "C64": 1000, "minimum_transfer": 2557, "protected_after_transfer": 12083, "charged_if_all_activated": 74317},
          "old2202_lower_bound": "superseded: assumed250s standalone Qdrant-only procedure; does not include new real integration or controller provisioning", "failure_allowance": "included finite cleanup40 per provision/diagnostic, original330 per C32 arm, C64 native30+services40; not retry/refund/replacement money", "new_reservation": 0, "new_charge": 0}

from prearm_contract import apply_prearm_contract
apply_prearm_contract(diagnostic, c64, budget)

for name, obj in (("diagnostic-plan.json", diagnostic), ("provision-plan.json", provision), ("c64-plan.json", c64), ("budget.json", budget)):
    write(name, obj)

decisions = """# 最终可执行准备：一次性决定草案

状态：仅离线准备；无真实请求、卷操作、服务、计费或预算转拨。

1. 默认B为完整9phase18个独立fixed VHD，身份与逐role容量见provision-plan.json和绑定layout；provision230=180准备+40整组互斥一次deferred异常收尾+10计费。原23归档及恢复映射不变。
2. 每phase唯一库存与RAM>=30秒并行放进45秒共享prearm窗，不重试。native8臂的prearm占原startup180，不能再起完整180；diag初次prearm额外45，原560不变，收费605。预算origin与prearm完成准入锚见prearm_contract.py。
3. 预算起64912/86400；默认新增9635=230+605+7800+1000，未预留5848需转拨2787，累计74547、保护11853、未预留0。无自动转拨，失败不退款。外部管理员明确供全部卷的A仅可减230，转拨2557；不是默认。
4. C32独立DG/GD/DG六臂各600秒issue、1300收费；三pair各过40/30，所有六臂保留。C64各60秒、500收费、8workers/4processors/6000cap；容量/运行/完整性为原用途，40/30只披露。
5. 诊断controller HTTP131..186全分母、原101不变；无业务重试。完整SSE/取消/真实L3/源回放/全部Do与资源/真实停止必须按计划兑现。memory L2不是Redis互操作；旧Redis skip未知；2/3节点单测不是大量节点性能。
6. 批准预算与管理员操作仍不能替代严格24GiB、fresh RAM、真实卷/token/ACL/完整来源及退出门。任何缺证/超期保持NO_GO/NOT_RUN，最终默认源码未通过性能不得发布成验收通过。
"""
with (HERE / "DECISIONS.md").open("x", encoding="utf-8") as f:
    f.write(decisions)
print(json.dumps({"controller_HTTP": diagnostic["controller_HTTP"], "default_transfer": 2787, "projected_charged_total": 74547, "created": ["diagnostic-plan.json", "provision-plan.json", "c64-plan.json", "budget.json", "DECISIONS.md"]}, ensure_ascii=False))
