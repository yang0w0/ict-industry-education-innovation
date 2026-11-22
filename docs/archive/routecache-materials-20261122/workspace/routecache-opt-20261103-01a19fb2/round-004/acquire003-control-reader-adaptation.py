def verify_control_only(root, expected=8192):
    if not OBSERVATION_CONTRACT_READY:
        raise RuntimeError("Current candidate observation contract/freeze is not bound")
    root = Path(root).resolve(strict=True)
    if type(expected) is not int or expected < 2 or expected % 2:
        raise ValueError("Expected request count must be positive and even")
    batches = {role: root / "batches" / ("acquire-" + role) for role in ROLES if role == "control-2ms"}
    closed = {arm: require_closed(batch) for arm, batch in batches.items()}
    audit = Audit()
    protocol = audit.json_file(root / "protocol.json")
    if protocol.get("scope") != SCOPE or protocol.get("requests_per_arm") != expected:
        raise ValueError("MISS diagnostic protocol scope/count mismatch")
    if protocol.get("roles") != ROLES or protocol.get("sequence") != list(ROLES):
        audit.bad("fixed_role_protocol_mismatch")
    if protocol.get("role_stack_names") != ROLE_STACK_NAMES:
        audit.bad("fresh_dependency_stack_mapping_missing")
    if protocol.get("scalar_marker_schema") != SCALAR_SCHEMA:
        audit.bad("frozen_scalar_schema_mismatch")
    if protocol.get("slot_stats_schema") != SLOT_STATS_SCHEMA:
        audit.bad("frozen_slot_stats_schema_mismatch")
    planned, labels = {}, {}
    for number, record in audit.lines(root / "requests.jsonl"):
        identity = record.get("session_id")
        if not identity or identity in planned:
            audit.bad("duplicate_or_missing_planned_id", number)
        planned[identity] = {"ordinal": number - 1, "payload_sha256": payload_digest(record.get("payload") or {})}
    for _, record in audit.lines(root / "labels.jsonl"):
        identity = record.get("session_id")
        if identity in labels:
            audit.bad("duplicate_label_id", identity)
        labels[identity] = record.get("cohort")
    if len(planned) != expected or set(labels) != set(planned) or Counter(labels.values()) != {"NEW": expected // 2, "REPEAT": expected // 2}:
        audit.bad("planned_identity_count_or_ratio_mismatch")
    for name, key in (("requests.jsonl", "workload_sha256"), ("labels.jsonl", "labels_sha256")):
        if protocol.get(key) != audit.inputs[str((root / name).resolve())]["sha256"]:
            audit.bad("frozen_input_hash_mismatch", name)
    result = {"schema": "routecache_acquire_timeout_scalar_analysis_v3", "scope": SCOPE, "expected_requests_per_arm": expected,
              "scalar_schema": SCALAR_SCHEMA, "offline_validation_rules": OFFLINE_RULES,
              "offline_validator_sha256": sha256(Path(__file__).resolve()),
              "score_or_formal_acceptance": False, "arms": {}}
    previous_dependency_identities = set()
    for role, batch in batches.items():
        arm = "l3"
        window, _ = closed[role]
        stack_closure = audit.json_file(root / ROLE_STACK_NAMES[role] / "role-closed.json")
        processes = stack_closure.get("processes", [])
        if (stack_closure.get("role") != role or stack_closure.get("closed") is not True
                or stack_closure.get("surviving_owned_pids") != []
                or Counter(row.get("name") for row in processes) != Counter(("qdrant", "embedding", "reranker", "mock", "gateway"))
                or any(row.get("stopped") is not True for row in processes)):
            audit.bad("fresh_role_dependency_closure_not_complete", role)
        identities = {(row.get("name"), row.get("pid"), row.get("create_time")) for row in processes
                      if row.get("name") in ("qdrant", "embedding", "reranker")}
        if identities & previous_dependency_identities:
            audit.bad("dependency_process_identity_reused_across_roles", role)
        previous_dependency_identities.update(identities)
        policy = workflow_policy(batch, role, audit)
        if window.get("arm") != "l3" or window.get("role") != role or window.get("acquire_timeout_ms") != ROLES[role]:
            audit.bad("fixed_gateway_role_or_policy_mismatch", role)
        audit.json_file(batch / "window.json")
        audit.json_file(batch / "native/closed.json")
        if (window.get("state") != "complete" or type(window.get("exit_code")) is not int or window.get("exit_code") != 0
                or window.get("failure") is not None or window.get("snapshot_failure") is not None
                or window.get("planned_requests") != expected):
            audit.bad("window_incomplete_or_count_mismatch", arm)
        native = audit.json_file(batch / "artifacts/profile_export_aiperf.json")
        if (native.get("is_complete") is not True or native.get("was_cancelled") is not False
                or native.get("error_summary") != [] or metric(native, "request_count") != expected
                or metric(native, "completed_request_count") != expected or metric(native, "request_error_rate") != 0):
            audit.bad("native_complete_count_or_error_mismatch", arm)
        independent = audit.json_file(batch / "independent-verification.json")
        if independent.get("passed") is not True or independent.get("arm") != "l3" or independent.get("expected_count") != expected:
            audit.bad("existing_strict_gateway_window_audit_not_passed", role)
        slot_observations = {}
        for tag in ("before", "after"):
            receipt = audit.json_file(batch / "native" / ("cache-stats-capture-" + tag + ".json"))
            path = batch / "native" / ("cache-stats-" + tag + ".json")
            payload = audit.json_file(path)
            slot_observations[tag], slot_issues = validate_slot_stats(payload)
            for issue in slot_issues:
                audit.bad("selected_slot_stats_schema:" + issue, {"role": role, "tag": tag})
            if (receipt.get("passed") is not True or receipt.get("auth_class") != "owned_private_business_key"
                    or receipt.get("capture_phase") != tag or receipt.get("role") != role
                    or receipt.get("sha256") != audit.inputs[str(path.resolve())]["sha256"]
                    or receipt.get("decoded_bytes") != path.stat().st_size or path.stat().st_size > 8 * 1024**2
                    or type(receipt.get("encoded_bytes")) is not int or not 0 <= receipt["encoded_bytes"] <= 8 * 1024**2):
                audit.bad("bounded_business_cache_stats_capture_invalid", {"role": role, "tag": tag})
        traces, trace_ids, gateway_ids = {}, set(), set()
        for line, record in audit.lines(batch / "artifacts/profile_export.jsonl.gz"):
            meta, trace = record.get("metadata") or {}, record.get("trace_data") or {}
            client, identity = meta.get("x_request_id"), meta.get("conversation_id")
            if not client or client in traces or not identity or identity in trace_ids or identity not in planned:
                audit.bad("trace_identity_missing_duplicate_or_unplanned", {"arm": arm, "line": line})
            trace_ids.add(identity)
            if meta.get("benchmark_phase", "profiling") != "profiling":
                audit.bad("unexpected_trace_phase", arm)
            headers = {str(key).lower(): value for key, value in (trace.get("response_headers") or {}).items()}
            gateway = headers.get("x-request-id")
            if arm == "l3":
                if not gateway or gateway in gateway_ids:
                    audit.bad("gateway_response_id_missing_or_duplicate", line)
                gateway_ids.add(gateway)
            traces[client] = {"id": identity, "line": line, "gateway": gateway, "status": trace.get("response_status_code"),
                              "error": bool(record.get("error")), "cache_status": headers.get("x-cache-status"),
                              "cache_layer": headers.get("x-cache-layer"), "cache_outcome": headers.get("x-cache-outcome")}
        if trace_ids != set(planned) or len(traces) != expected:
            audit.bad("trace_full_identity_set_mismatch", arm)
        access = {}
        if arm == "l3":
            for line, record in audit.lines(batch / "native/gateway.stdout.log.gz", allow_banner=True):
                if not isinstance(record, dict) or record.get("msg") != "request" or record.get("request_id") not in gateway_ids:
                    continue
                identity = record["request_id"]
                if identity in access:
                    audit.bad("duplicate_gateway_access_id", identity)
                gateway, issues = validate_gateway(record)
                semantic, semantic_issues = validate_semantic(record.get("semantic_observation"))
                eligibility = semantic_eligibility(record)
                if semantic is not None:
                    workflow = semantic["workflow"]
                    if workflow is not None:
                        memo = workflow["memo_hit"]
                        expected_limits = (policy["memo_hit_limit"],) if memo is True else (policy["cold_limit"],) if memo is False else (policy["cold_limit"], policy["memo_hit_limit"])
                        if workflow["selected_limit"] not in expected_limits:
                            issues.append("workflow:selected_limit_mismatch_private_config_and_memo_branch")
                    for pool in ("workflow_pool", "rerank_pool"):
                        if semantic[pool] is not None and semantic[pool]["limit"] != 4:
                            issues.append(pool + ":resource_limit_not4")
                empty_missing_slot = (record.get("cache_status") == "MISS" and record.get("semantic_reason") == "missing_slot" and semantic is not None
                                      and not semantic_issues and not semantic_has_facts(semantic)
                                      and all(semantic[name] is None for name in SELECTED_OBJECTS))
                if semantic is None and eligibility.startswith("known_"):
                    issues.append("semantic_observation:missing_on_known_semantic_path")
                elif eligibility.startswith("known_") and not semantic_has_facts(semantic) and not empty_missing_slot:
                    issues.append("semantic_observation:no_observed_facts_on_known_semantic_path")
                if semantic is not None and record.get("semantic_reason") in SEMANTIC_REASONS[:2]:
                    if not semantic["admission"]["site"] or not semantic["admission"]["subgate"]:
                        issues.append("admission_observation:missing_rejection_site_or_subgate")
                segments = _segments(gateway, issues)
                for issue in issues + semantic_issues:
                    audit.bad("scalar_schema:" + issue, identity)
                enter = record.get("handler_enter_unix_ns")
                access[identity] = {"line": line, "handler_enter_unix_ns": enter if type(enter) is int and enter >= 0 else None,
                    "gateway_observation": gateway, "semantic_observation": semantic, "semantic_eligibility": eligibility,
                    "empty_missing_slot_snapshot_allowed": empty_missing_slot,
                    "segments_ns": segments, "schema_valid": not issues and not semantic_issues,
                    **{key: record.get(key) for key in ("status", "cache_status", "cache_layer", "cache_outcome", "semantic_reason")}}
            if set(access) != gateway_ids:
                audit.bad("gateway_access_full_identity_set_mismatch", {"expected": len(gateway_ids), "observed": len(access)})
            if not any(item["semantic_observation"] is not None for item in access.values()):
                audit.bad("semantic_observer_enabled_but_whole_arm_absent")
            elif not any(semantic_has_facts(item["semantic_observation"]) for item in access.values()):
                audit.bad("semantic_observer_snapshots_have_no_observed_facts")
            if not any(item["semantic_observation"] is not None and item["semantic_observation"]["workflow"] is not None for item in access.values()):
                audit.bad("selected_workflow_observation_whole_arm_absent")
        rows, seen_ids, seen_clients = [], set(), set()
        for line, record in audit.lines(batch / "artifacts/profile_export_raw.jsonl.gz"):
            meta = record.get("metadata") or {}
            client, identity = meta.get("x_request_id"), meta.get("conversation_id")
            if not client or client in seen_clients or not identity or identity in seen_ids or identity not in planned:
                audit.bad("raw_identity_missing_duplicate_or_unplanned", {"arm": arm, "line": line})
            seen_ids.add(identity)
            seen_clients.add(client)
            traced, plan = traces.get(client), planned.get(identity, {})
            if traced is None or traced["id"] != identity:
                audit.bad("raw_uuid_trace_identity_join_failed", {"arm": arm, "line": line})
                traced = {}
            if meta.get("benchmark_phase", "profiling") != "profiling":
                audit.bad("unexpected_raw_phase", arm)
            if plan.get("payload_sha256") != payload_digest(record.get("payload") or {}):
                audit.bad("raw_frozen_payload_mismatch", identity)
            decoded = decode_sse(record)
            if decoded["errors"] or traced.get("error") or traced.get("status") != record.get("status"):
                audit.bad("raw_incomplete_or_trace_status_mismatch", {"arm": arm, "line": line, "errors": decoded["errors"]})
            gateway_id = traced.get("gateway")
            logged = access.get(gateway_id) if arm == "l3" else None
            if arm == "l3" and logged is None:
                audit.bad("raw_gateway_access_join_missing", identity)
            if logged:
                for key in ("status", "cache_status", "cache_layer", "cache_outcome"):
                    if (logged.get(key) or "") != (traced.get(key) or ""):
                        audit.bad("header_access_mismatch:" + key, identity)
                if logged["cache_status"] == "HIT" and (logged["cache_layer"] != "L3" or logged["cache_outcome"] != "STORED_HIT"):
                    audit.bad("real_L3_hit_header_contract_invalid", identity)
                if labels.get(identity) == "NEW" and logged["cache_status"] in ("HIT", "MERGED"):
                    audit.bad("NEW_reuse_forbidden", identity)
                if logged["cache_layer"] in ("L1", "L2") or logged["cache_status"] == "MERGED":
                    audit.bad("L1_L2_MERGED_pollution_forbidden", identity)
            if record.get("status") != 200 or decoded["errors"]:
                audit.bad("preregistered_zero_errors_failed", identity)
            row = {"ordinal": plan.get("ordinal"), "session_id": identity, "client_uuid": client,
                "gateway_request_id": gateway_id, "cohort": labels.get(identity), "raw_line": line,
                "trace_line": traced.get("line"), "log_line": logged.get("line") if logged else None,
                "native_http_status": record.get("status"), "raw_complete": not decoded["errors"],
                "client_timing": {key: decoded[key] for key in ("start_ns", "end_ns", "ttft_ms", "tpot_ms", "completion_units")}}
            if logged:
                row.update({key: logged[key] for key in ("handler_enter_unix_ns", "gateway_observation", "semantic_observation",
                    "semantic_eligibility", "empty_missing_slot_snapshot_allowed", "segments_ns", "schema_valid", "cache_status", "cache_layer", "cache_outcome", "semantic_reason")})
            rows.append(row)
        if seen_ids != set(planned) or len(rows) != expected or seen_clients != set(traces):
            audit.bad("raw_trace_full_identity_set_mismatch", arm)
        scalar_rows = [row for row in rows if "gateway_observation" in row]
        result["arms"][role] = {"matched_rows": len(scalar_rows) if arm == "l3" else len(rows), "rows": rows,
                               "coverage": _coverage(scalar_rows) if arm == "l3" else None,
                               "observations": observations(rows), "slot_observations": slot_observations,
                               "slot_stats_coverage": slot_stats_coverage(slot_observations),
                               "workflow_policy": policy,
                               "dependency_closure": stack_closure,
                               "strict_window_audit": independent}
    audit.unchanged()
    for path, binding in audit.inputs.items():
        if sha256(path) != binding.get("sha256"):
            audit.bad("input_changed_during_verification", path)
    result.update(passed=not audit.issues, schema_valid=not any(key.startswith("scalar_schema:") for key in audit.issues),
                  issues=dict(audit.issues), examples=dict(audit.examples), inputs=audit.inputs,
                  unverified=["Cross-process epochs are auxiliary and never form local causal segments.",
                    "Dependency caller/gate/shared/work windows overlap; request reports do not count unique shared workers or RPCs.",
                    "Absent dispatch/visible/terminal events on replay, nonstream or early errors are not invented.",
                    "Flush/write returns do not prove client receipt; finalize is neither EOF nor handler return.",
                    "Unknown semantic eligibility remains unknown; no aggregate P99 subtraction or root-cause assertion."])
    return result
