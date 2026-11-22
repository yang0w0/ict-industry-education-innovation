"""Pure plan assertions/recipes. No I/O, HTTP, callback predicates or app imports.

evaluate_step(step, current, context) -> accepted state, or AssertionFailure.
current: status, headers, raw_response(bytes), raw_request(bytes), complete(bool).
context: steps(previous accepted states), config(verified parsed config),
  tenant_id, gateway_access_rows, mock_stage_rows,
  log_coverage{complete,request_ids,source_sha256}, asset_bindings,
  work_snapshots(derived from actual response, source_sha256 required).
Returned state retains raw synthetic request/response bytes for later assertions;
the caller must persist/redact them under the frozen data caps.
"""
import base64
import hashlib
import json
import math


class AssertionFailure(ValueError):
    pass


def need(value, message):
    if not value:
        raise AssertionFailure(message)


def sha(raw):
    need(isinstance(raw, bytes), "raw evidence must be bytes")
    return hashlib.sha256(raw).hexdigest()


def short(value):
    return hashlib.sha256(value.encode()).hexdigest()[:32]


def strict_json(raw):
    try:
        return json.loads(raw, parse_constant=lambda v: (_ for _ in ()).throw(AssertionFailure("nonfinite JSON")))
    except (UnicodeError, TypeError, json.JSONDecodeError) as exc:
        raise AssertionFailure("invalid JSON evidence") from exc


def pointer(value, path):
    for item in path.split("/")[1:]:
        key = item.replace("~1", "/").replace("~0", "~")
        try:
            value = value[int(key)] if isinstance(value, list) else value[key]
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise AssertionFailure("missing JSON pointer " + path) from exc
    return value


def finite(v):
    return type(v) in (int, float) and math.isfinite(v)


def visible(raw, content_type="text/event-stream"):
    """Compare visible meaning separately from raw SSE/stored JSON byte hashes."""
    if "event-stream" not in content_type:
        doc = strict_json(raw)
        need(isinstance(doc, dict) and isinstance(doc.get("choices"), list), "missing OpenAI choices")
        chunks = [c.get("message", {}).get("content", "") for c in doc["choices"]]
        need(all(isinstance(x, str) for x in chunks), "nontext visible payload")
        return {"text": "".join(chunks), "done_count": None, "finish_reasons": [c.get("finish_reason") for c in doc["choices"]], "usage": doc.get("usage")}
    text = raw.decode("utf-8", errors="strict").replace("\r\n", "\n")
    need(not text or text.endswith("\n\n"), "incomplete SSE event")
    contents, reasons, done, usage = [], [], 0, None
    for block in text.split("\n\n"):
        lines = [line[5:].lstrip(" ") for line in block.split("\n") if line.startswith("data:")]
        if not lines:
            continue
        data = "\n".join(lines)
        if data == "[DONE]":
            done += 1
            continue
        need(done == 0, "SSE payload after DONE")
        doc = strict_json(data)
        need(isinstance(doc, dict) and "error" not in doc, "SSE error payload")
        for choice in doc.get("choices", []):
            part = choice.get("delta", choice.get("message", {})).get("content", "")
            need(isinstance(part, str), "nontext SSE content")
            contents.append(part)
            if choice.get("finish_reason") is not None:
                reasons.append(choice["finish_reason"])
        if doc.get("usage") is not None:
            usage = doc["usage"]
    return {"text": "".join(contents), "done_count": done, "finish_reasons": reasons, "usage": usage}


def points_recipe(recipe):
    need(recipe.get("$recipe") == "original-contract2-points", "unsupported body recipe")
    epoch, start, count, keys = (recipe[k] for k in ("epoch", "start", "count", "keys"))
    need(type(epoch) is int and 0 <= epoch < 8 and type(start) is int and type(count) is int and 1 <= start <= start+count-1 <= 2048 and count <= 256, "points recipe range")
    need(isinstance(keys, list) and len(keys) == 8 and len(set(keys)) == 8, "eight frozen keys required")
    result = []
    for i in range(start, start+count):
        vector = [0.0]*512;vector[(i-1)%512] = 1.0
        payload = {k: f"contract2-e{epoch:02d}-p{i:04d}-k{n}-synthetic" for n, k in enumerate(keys)}
        payload["diagnostic_synthetic"] = True
        result.append({"id": i, "vector": vector, "payload": payload})
    return {"points": result}


def expand_body(value, states):
    if isinstance(value, dict):
        if "$recipe" in value:
            return points_recipe(value)
        if "$ref" in value:
            source, key = value["$ref"].split(".", 1)
            need(source in states and key in states[source], "missing body reference")
            return states[source][key]
        return {k: expand_body(v, states) for k, v in value.items()}
    if isinstance(value, list):
        return [expand_body(v, states) for v in value]
    return value


def state_ref(context, name):
    need(isinstance(context.get("steps"), dict) and name in context["steps"], "missing prior state " + str(name))
    return context["steps"][name]


def inference_rows(context, request_id):
    coverage = context.get("log_coverage")
    need(isinstance(coverage, dict) and coverage.get("complete") is True and request_id in coverage.get("request_ids", []), "no complete log coverage for request")
    need(isinstance(coverage.get("source_sha256"), list) and len(coverage["source_sha256"]) >= 3 and all(isinstance(x, str) and len(x) == 64 for x in coverage["source_sha256"]), "missing actual gateway/two-Mock log identities")
    need(isinstance(context.get("mock_stage_rows"), list) and isinstance(context.get("gateway_access_rows"), list), "missing parsed physical logs")
    return ([r for r in context["mock_stage_rows"] if r.get("request_id") == request_id],
            [r for r in context["gateway_access_rows"] if r.get("request_id") == request_id])


def work_zero(context):
    rows = context.get("work_snapshots")
    need(isinstance(rows, list) and len(rows) >= 2, "missing actual multi-node work snapshot")
    for row in rows:
        need(isinstance(row.get("source_sha256"), str) and len(row["source_sha256"]) == 64, "work snapshot source identity missing")
        need(row.get("instance_id"), "work instance ID missing")
        for key in ("inflight", "reserved", "tokens_inflight", "active_decode"):
            need(type(row.get(key)) is int and row[key] == 0, "work counter missing/nonzero " + key)


def point_rows(doc):
    result = doc.get("result") if isinstance(doc, dict) else None
    if isinstance(result, dict):
        need(result.get("next_page_offset") is None, "semantic scroll truncated")
        result = result.get("points")
    need(isinstance(result, list), "point rows missing")
    return result


def expected_scopes(body, context):
    cfg = context.get("config")
    need(isinstance(cfg, dict) and context.get("config_binding", {}).get("verified") is True and len(context["config_binding"].get("sha256", "")) == 64, "verified actual config required")
    need(context.get("tenant_id") in cfg.get("auth", {}).get("key_tenants", {}).values(), "tenant not bound to configured authentication")
    models = [m for m in cfg["models"] if m["name"] == body["model"]]
    need(len(models) == 1, "model identity not unique")
    model = models[0]
    need(len(body["messages"]) == 2 and body["messages"][0]["role"] == "system", "unsupported prompt shape")
    need(set(body) <= {"model", "messages", "temperature", "max_tokens", "stream"}, "unimplemented generation-scope shape")
    # json.Marshal(GenerationParams): exported Go field order, nil fields retained.
    params = {"Temperature": body.get("temperature"), "TopP": None, "MaxTokens": body.get("max_tokens"), "Stop": None, "PresencePenalty": None, "FrequencyPenalty": None, "Seed": None, "Tools": None, "ResponseFormat": None, "N": None, "Extra": None}
    encode = lambda v: json.dumps(v, ensure_ascii=False, separators=(",", ":"))
    return {"tenant_scope": short(context["tenant_id"]), "model_scope": short(body["model"]), "revision_scope": short(model["cache_revision"]), "knowledge_scope": short(cfg["cache"]["l3"]["knowledge_revision"]), "constraint_scope": short(encode(params)), "extra_scope": short(encode({"max_ctx": str(model["max_context"])})), "prompt_scope": short(body["messages"][0]["content"])}


SUPPORTED = set("http_status json_equal json_gte qdrant_result_true qdrant_operation_completed qdrant_exact_ids_payload qdrant_original_vectors qdrant_schema_optimizer_exact embedding_finite_vector bound_real_asset_identity rerank_finite_scores_exact_indices model_ids_contain cache_enabled_full_memory_L2 semantic_failures_timeouts_zero nonempty_visible_content single_complete_sse_done header_equal physical_mock_execution_count record_server_request_id_and_bind_client_uuid visible_payload_equal stored_hit_not_merge_waiter raw_request_sha_differs semantic_not_exact_backfill openai_nonempty_message mock_executed_units_positive mock_terminal_canceled_or_incomplete gateway_client_cancel_terminal real_work_eventually_zero all_real_work_zero three_stored_hits_layers_L2_L1_L3 no_false_positive_samples semantic_three_scoped_records vectors_finite record_values_visible_payload_equal_origins save_exact_point_ids_for_next_read all_selected_ids_payload_vectors_equal_previous_read".split())
LOG_DEPENDENT_OPS = {"physical_mock_execution_count", "mock_executed_units_positive", "mock_terminal_canceled_or_incomplete", "gateway_client_cancel_terminal", "real_work_eventually_zero"}


def _evaluate_step(step, current, context):
    need(isinstance(current.get("raw_response"), bytes) and isinstance(current.get("raw_request"), bytes), "raw request/response bytes required")
    need(type(current.get("status")) is int and isinstance(current.get("headers"), dict), "actual response status/headers required")
    headers = {k.lower(): v for k, v in current["headers"].items()}
    server_id = headers.get("x-request-id")
    state = {"step_id": step["id"], "server_request_id": server_id, "client_uuid": step["request"]["request_uuid"], "raw_response": current["raw_response"], "raw_request": current["raw_request"], "response_sha256": sha(current["raw_response"]), "request_sha256": sha(current["raw_request"]), "headers": headers, "status": current["status"]}
    doc = None
    vis = None
    def document():
        nonlocal doc
        if doc is None:
            doc = strict_json(current["raw_response"])
        return doc
    def visual():
        nonlocal vis
        if vis is None:
            vis = visible(current["raw_response"], headers.get("content-type", "text/event-stream"))
        return vis
    def logs():
        need(isinstance(server_id, str) and server_id, "server request ID missing")
        return inference_rows(context, server_id)
    results = []
    for rule in step.get("assertions", []) + step.get("extra_assertions", []):
        op = rule.get("op");need(op in SUPPORTED, "unsupported assertion " + str(op))
        if context.get("defer_log_checks") is True and op in LOG_DEPENDENT_OPS:
            state.setdefault("deferred", []).append({"op": op, "assertion": dict(rule), "status": "DEFERRED_NOT_PASS"})
            continue
        if op == "http_status":
            need(current["status"] == rule["value"], "HTTP status mismatch")
        elif op in ("json_equal", "json_gte"):
            value = pointer(document(), rule["pointer"])
            need(type(value) is type(rule["value"]) if op == "json_equal" else finite(value), "JSON type mismatch")
            need(value == rule["value"] if op == "json_equal" else value >= rule["value"], "JSON predicate failed")
        elif op == "header_equal":
            need(headers.get(rule["name"].lower()) == rule["value"], "response header mismatch")
        elif op in ("qdrant_result_true", "qdrant_operation_completed"):
            d = document();need(current["status"] == 200 and d.get("status") == "ok", "Qdrant failure")
            need(d.get("result") is True if op == "qdrant_result_true" else isinstance(d.get("result"), dict) and d["result"].get("status") == "completed", "Qdrant operation incomplete")
        elif op == "qdrant_exact_ids_payload":
            rows = point_rows(document());need(len(rows) == len(rule["ids"]) and {r["id"] for r in rows} == set(rule["ids"]), "readback ID mismatch")
            need(all(r["payload"].get("diagnostic_synthetic") is True and all(r["payload"].get(k) == v for k, v in rule["payload"].items()) for r in rows), "payload mismatch")
        elif op == "qdrant_original_vectors":
            rows = point_rows(document());need(len(rows) == 32 and {r["id"] for r in rows} == set(range(1025, 1057)), "vector readback IDs")
            need(all(r.get("vector") == [1.0 if j == (r["id"]-1)%512 else 0.0 for j in range(512)] for r in rows), "original vector mismatch")
        elif op == "qdrant_schema_optimizer_exact":
            d = document()["result"];need(set(d["payload_schema"]) == set(rule["indexes"]), "Qdrant index set mismatch")
            need(all(x.get("data_type") == "keyword" for x in d["payload_schema"].values()), "Qdrant index type mismatch")
            need(d["config"]["params"]["vectors"] == rule["vectors"] and d["config"]["optimizer_config"] == rule["optimizer"], "Qdrant configuration drift")
            need(d["status"] == rule["status"] and d["optimizer_status"] == rule["optimizer_status"], "Qdrant unhealthy")
        elif op == "embedding_finite_vector":
            vector = document()["data"][0]["embedding"];need(len(vector) == rule["dimensions"] and all(finite(v) for v in vector), "embedding vector invalid")
        elif op == "rerank_finite_scores_exact_indices":
            rows = document()["results"];need(len(rows) == len(rule["indices"]) and {r["index"] for r in rows} == set(rule["indices"]) and all(finite(r.get("relevance_score")) for r in rows), "rerank result invalid")
        elif op == "bound_real_asset_identity":
            binding = context.get("asset_bindings", {}).get(rule["role"]);need(isinstance(binding, dict), "asset binding missing")
            need(binding.get("actual_sha256") == binding.get("expected_sha256") and len(binding.get("actual_sha256", "")) == 64 and type(binding.get("pid")) is int and finite(binding.get("create_time")) and binding.get("listener_owned") is True, "actual asset/process/listener identity mismatch")
        elif op == "model_ids_contain":
            need(set(rule["values"]) <= {x["id"] for x in document()["data"]}, "models missing")
        elif op == "cache_enabled_full_memory_L2":
            cfg = context.get("config", {});need(context.get("config_binding", {}).get("verified") is True, "actual configuration binding missing")
            need(cfg.get("cache", {}).get("enabled") is True and cfg["cache"]["l2"]["driver"] == "memory" and cfg["cache"]["l3"]["enabled"] is True and cfg["cache"]["l3"]["mode"] == "enforce", "full memoryL2 configuration mismatch")
            need(document().get("enabled") is True and document()["semantic_l3"]["enabled"] is True and document()["semantic_l3"]["shadow"] is False, "runtime cache disabled/shadow")
        elif op == "semantic_failures_timeouts_zero":
            s = document()["semantic_l3"];need(s.get("failures") == 0 and s.get("timeouts") == 0 and s.get("dropped_profiles") == 0, "L3 failure/timeout/drop")
        elif op in ("nonempty_visible_content", "openai_nonempty_message"):
            need(bool(visual()["text"]), "empty visible response")
        elif op == "single_complete_sse_done":
            need(current.get("complete") is True and visual()["done_count"] == 1, "SSE terminal missing/duplicate/incomplete")
        elif op == "physical_mock_execution_count":
            physical, gateway = logs();need(len(gateway) == 1 and len(physical) == rule["value"], "physical/gateway request count mismatch")
        elif op == "record_server_request_id_and_bind_client_uuid":
            need(isinstance(server_id, str) and server_id and all(s.get("server_request_id") != server_id for s in context.get("steps", {}).values()), "server request ID missing/duplicate")
        elif op == "visible_payload_equal":
            previous = state_ref(context, rule["reference"]);need(visual()["text"] == previous["visible"]["text"] and bool(visual()["text"]), "visible replay differs from origin")
        elif op == "stored_hit_not_merge_waiter":
            need(headers.get("x-cache-outcome") == "STORED_HIT" and headers.get("x-cache-status") == "HIT", "not stored replay")
        elif op == "raw_request_sha_differs":
            need(state["request_sha256"] != state_ref(context, rule["reference"])["request_sha256"], "rewrite is exact request")
        elif op == "semantic_not_exact_backfill":
            need(headers.get("x-cache-layer") == "L3" and headers.get("x-cache-outcome") == "STORED_HIT", "semantic source is exact/backfill/merge")
        elif op == "mock_executed_units_positive":
            physical, _ = logs();need(len(physical) == 1 and finite(physical[0].get("output_work_units")) and physical[0]["output_work_units"] > 0, "cancel did not execute actual work")
        elif op == "mock_terminal_canceled_or_incomplete":
            physical, _ = logs();need(len(physical) == 1 and physical[0].get("status") == "cancelled_or_incomplete", "Mock generation was not canceled/incomplete")
        elif op == "gateway_client_cancel_terminal":
            _, gateway = logs();need(len(gateway) == 1 and gateway[0].get("terminal") == "client_canceled", "client cancel terminal missing")
        elif op in ("real_work_eventually_zero", "all_real_work_zero"):
            work_zero(context)
        elif op == "three_stored_hits_layers_L2_L1_L3":
            for ref, layer in (("chat-L2", "L2"), ("chat-L1", "L1"), ("chat-L3-rewrite", "L3")):
                h = state_ref(context, ref)["headers"];need(h.get("x-cache-status") == "HIT" and h.get("x-cache-layer") == layer and h.get("x-cache-outcome") == "STORED_HIT", "cache layer evidence missing")
        elif op == "no_false_positive_samples":
            s = document()["semantic_l3"];need(s.get("false_positives") == 0 and not s.get("false_positive_samples"), "false positive detected")
        elif op == "semantic_three_scoped_records":
            rows = point_rows(document());need(len(rows) == 3, "expected three semantic records")
            expected = []
            for ref in ("chat-base-miss", "chat-model-isolation", "chat-parameter-isolation"):
                body = strict_json(state_ref(context, ref)["raw_request"]);expected.append(expected_scopes(body, context))
            actual = []
            for row in rows:
                p = row["payload"];need(p.get("entry_kind") == "routecache_semantic" and p.get("profile_identity_version") == "v2", "unexpected semantic payload format")
                actual.append({k: p.get(k) for k in expected[0]})
            need(sorted(map(lambda x: json.dumps(x, sort_keys=True), actual)) == sorted(map(lambda x: json.dumps(x, sort_keys=True), expected)), "semantic scope hashes mismatch")
        elif op == "vectors_finite":
            need(all(isinstance(r.get("vector"), list) and len(r["vector"]) == rule["dimensions"] and all(finite(v) for v in r["vector"]) for r in point_rows(document())), "readback vectors invalid")
        elif op == "record_values_visible_payload_equal_origins":
            rows = point_rows(document());digests = []
            for ref in rule["references"]:
                previous = state_ref(context, ref);scopes = expected_scopes(strict_json(previous["raw_request"]), context)
                matches = [r for r in rows if all(r["payload"].get(k) == v for k, v in scopes.items())];need(len(matches) == 1, "semantic origin record not unique")
                p = matches[0]["payload"]
                try:
                    raw = base64.b64decode(p["value"], validate=True)
                except Exception as exc:
                    raise AssertionFailure("stored value base64 invalid") from exc
                need(visible(raw, p["content_type"])["text"] == previous["visible"]["text"] and previous["visible"]["text"], "stored visible payload differs from origin")
                digests.append({"point_id": matches[0]["id"], "stored_value_sha256": sha(raw), "origin_SSE_raw_sha256": previous["response_sha256"], "compared": "visible payload, not equal raw hashes"})
            state["stored_value_evidence"] = digests
        elif op == "save_exact_point_ids_for_next_read":
            rows = point_rows(document());ids = [r["id"] for r in rows];need(len(ids) == len(set(ids)), "duplicate point IDs")
            state["exact_point_ids"], state["point_rows"] = ids, rows
        elif op == "all_selected_ids_payload_vectors_equal_previous_read":
            previous = state_ref(context, rule["reference"]);a = {str(r["id"]): {k: r[k] for k in ("id", "payload", "vector")} for r in point_rows(document())};b = {str(r["id"]): {k: r[k] for k in ("id", "payload", "vector")} for r in previous["point_rows"]}
            need(a == b, "readback ID/payload/vector changed")
        results.append({"op": op, "passed": True})
    if vis is not None:
        state["visible"] = vis
    state["assertions"] = results
    return state


def evaluate_step(step, current, context):
    try:
        return _evaluate_step(step, current, context)
    except AssertionFailure:
        raise
    except (KeyError, IndexError, TypeError, ValueError, UnicodeError) as exc:
        raise AssertionFailure("missing/malformed assertion context: " + type(exc).__name__) from exc


def _worker_evidence(step_id, response, context):
    raw = response.get("raw_response", response.get("body_bytes"))
    need(isinstance(raw, bytes), "worker must retain raw body_bytes")
    request_raw = response.get("raw_request", response.get("request_body_bytes"))
    if request_raw is None:
        # Accept a reconstruction only when its bytes match the recorded actual
        # request SHA; never label an unverified serialization as raw evidence.
        need(step_id in context.get("request_bodies", {}) and response.get("request_body_sha256"), "actual request bytes/SHA missing")
        body = context["request_bodies"][step_id]
        candidates = [b""] if body is None else [json.dumps(body, **options).encode() for options in ({}, {"ensure_ascii": False}, {"ensure_ascii": False, "separators": (",", ":")}, {"separators": (",", ":")})]
        matches = [b for b in candidates if sha(b) == response["request_body_sha256"]]
        need(bool(matches), "actual request serialization SHA mismatch")
        request_raw = matches[0]
    return {"raw_response": raw, "raw_request": request_raw, "headers": response["headers"], "status": response["status"], "complete": response.get("complete", response.get("response_complete"))}


def check(assertion, current, context):
    """Compatibility entry for phase_worker, strict and side-effect free.

    context.current_step is the full planned step, not just its ID.
    responses/mock_rows/gateway_rows/bound_assets/request_bodies are accepted.
    Asset booleans and absent log coverage are deliberately insufficient.
    Returns evidence/state fields; callers retain these in responses[stepid].
    """
    try:
        step = context["current_step"]
        need(isinstance(step, dict) and "request" in step, "current_step must be planned step object")
        sid = step["id"]
        normalized = _worker_evidence(sid, current, context)
        previous = {}
        for key, value in context.get("responses", {}).items():
            if key == sid:
                continue
            item = dict(value)
            raw = _worker_evidence(key, value, context)
            item.update(raw)
            item["headers"] = {k.lower(): v for k, v in raw["headers"].items()}
            item["request_sha256"] = sha(raw["raw_request"])
            item["response_sha256"] = sha(raw["raw_response"])
            item["server_request_id"] = item["headers"].get("x-request-id")
            if "visible" not in item and raw["complete"] is True and raw["status"] == 200:
                content_type = item["headers"].get("content-type", "")
                if "event-stream" in content_type or ("json" in content_type and "choices" in strict_json(raw["raw_response"])):
                    item["visible"] = visible(raw["raw_response"], content_type)
            previous[key] = item
        converted = dict(context)
        converted.update(steps=previous, mock_stage_rows=context.get("mock_rows"), gateway_access_rows=context.get("gateway_rows"), asset_bindings=context.get("bound_assets"))
        one = dict(step, assertions=[assertion], extra_assertions=[])
        return evaluate_step(one, normalized, converted)
    except AssertionFailure:
        raise
    except (KeyError, TypeError, ValueError, IndexError, UnicodeError) as exc:
        raise AssertionFailure("worker context missing/malformed: " + type(exc).__name__) from exc


DEFERRED_OPS = LOG_DEPENDENT_OPS


def deferred_assertion(step_id, rule):
    need(rule.get("op") in DEFERRED_OPS, "only declared physical/terminal evidence may be deferred")
    return {"step_id": step_id, "assertion": dict(rule), "status": "DEFERRED_NOT_PASS"}


def finalize_deferred(records, context):
    need(isinstance(records, list), "deferred registry missing")
    results = []
    for entry in records:
        need(entry.get("status") == "DEFERRED_NOT_PASS", "deferred state invalid")
        sid = entry["step_id"]
        need(sid in context.get("responses", {}) and sid in context.get("plan_steps", {}), "deferred request evidence missing")
        local = dict(context, current_step=context["plan_steps"][sid])
        result = check(entry["assertion"], context["responses"][sid], local)
        results.append({"step_id": sid, "op": entry["assertion"]["op"], "status": "PASS", "evidence": result})
    return results


def materialize_body(step_or_body, context):
    """Materialize only declared recipes/refs, from retained real responses."""
    body = step_or_body["request"]["body"] if isinstance(step_or_body, dict) and "request" in step_or_body else step_or_body
    states = dict(context.get("steps", {}))
    for key, item in context.get("responses", {}).items():
        state = dict(states.get(key, {}))
        state.update(item)
        raw = item.get("raw_response", item.get("body_bytes"))
        if raw is not None and key == "semantic-scroll" and "exact_point_ids" not in state:
            rows = point_rows(strict_json(raw))
            ids = [r["id"] for r in rows]
            need(len(ids) == len(set(ids)) and len(ids) > 0, "dynamic point IDs missing/duplicate")
            state["exact_point_ids"] = ids
        states[key] = state
    return expand_body(body, states)


def parse_state(step, current):
    """Parse retained bytes without upgrading them to accepted test evidence."""
    state = evaluate_step(dict(step, assertions=[], extra_assertions=[]), current, {})
    content_type = state["headers"].get("content-type", "")
    if current.get("complete") is True and current["status"] == 200:
        if "event-stream" in content_type or ("json" in content_type and "choices" in strict_json(current["raw_response"])):
            state["visible"] = visible(current["raw_response"], content_type)
    state["acceptance"] = "NOT_EVALUATED"
    return state
