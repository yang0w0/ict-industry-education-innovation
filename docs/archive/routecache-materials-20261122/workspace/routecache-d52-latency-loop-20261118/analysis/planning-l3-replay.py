"""Replay the frozen planning contract and its observed source timeline on private C64 artifacts."""

import argparse
from collections import Counter, defaultdict
import gzip
import hashlib
import json
import os
import re
from pathlib import Path
from pathlib import PureWindowsPath
import subprocess
import tempfile

from answer_guard_archive_replay import B216_SHA, INPUT_SHA, LABEL_SHA, REUSED, payload_hash, records, require, sha, visible_events


HERE = Path(__file__).resolve().parent
CANDIDATE = HERE.parent / "candidate"
VERIFIED = CANDIDATE / "verified-planning-l3"
BASE = CANDIDATE / "steady-pack" / "src"
F312_SHA = "f31291d9054d11616ed547fdb804385b4e19c13035299bfbce9edcbff559680d"
SEALED_V2_REPLAY_SHA = "6211bd857f1c6ab68641afd586a9da4552e9a6c2b90d796cd393e563001033d3"
SEALED_V2_CONFIG_SHA = "6713207d2e7cc951aa355f80ce79b236be10f70430606027cd4c768e0a75a80c"
SEED_INPUT_SHA = "38913d4b710b9eb94e796955801483846268ec959a785fc016243f4fb7b0a782"
SEED_LABEL_SHA = "1e7f417a18d44d4d3daaf9c0c115c1785f2202b7de2adb985e02d61a3ff1480e"
POINT_FIELDS = ("point_id", "version", "source_request", "source_prompt", "source_context", "scope",
                "stored_ns", "expires_ns", "answer_sha256", "answer_id", "answer_model")
EVENTS = {"hybrid", "origin_collector", "qdrant_ack", "stage1_publish", "confirm", "lookup_return"}
EVENT_SCHEMAS = {1, 2}
DEADLINE_FIELDS = {"deadline_present", "deadline_ns", "budget_ns", "deadline_elapsed", "context_err"}
ORIGINAL_FIELDS = ("ok", "cache_status", "cache_layer", "oracle_ok", "semantic_reason", "finish_reasons", "truncated")


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def is_digest(value):
    return isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


def build(go, binary, native):
    receipt = json.loads((VERIFIED / "receipt.json").read_bytes())
    require(receipt["parent_sha256"] == B216_SHA and receipt["candidate_sha256"] == F312_SHA
            and sha(VERIFIED / "gateway-verified-planning") == F312_SHA, "Frozen candidate identity differs")
    for name, expected in receipt["files_sha256"].items():
        require(sha(VERIFIED / name) == expected, "Frozen candidate receipt input differs")
    parent_source = CANDIDATE / "corroboration-query-close" / ".build" / "semantic.go"
    require(sha(parent_source) == "124eba096235d0119388edfc5f8dcaef93ee259936d2de7566a60effa95b2805",
            "Frozen baseline lookup differs")
    overlay_path = VERIFIED / ".build" / "candidate.json"
    require(sha(overlay_path) == "da62843d2ea65df1238bf796aae843df4978f3fcbd0343c3a64b7f5b6d755bf7"
            and sha(VERIFIED / ".build" / "semantic.go") == "a239f2dcf46a3b805382d62eb9ae7a3d6e8be910b3145de8cab18b6edfe110c1",
            "Frozen planning lookup overlay differs")
    # Relocate the sealed Windows overlay under the current project directory.
    def relocate(raw):
        parts = PureWindowsPath(raw).parts
        return CANDIDATE.joinpath(*parts[parts.index("candidate") + 1:])

    overlay = {str(relocate(key)): str(relocate(value)) for key, value in
               json.loads(overlay_path.read_bytes())["Replace"].items()}
    require(all(Path(value).is_file() for value in overlay.values()), "Frozen candidate overlay is incomplete")
    binary = binary.resolve()
    require(not binary.exists(), "Replay bridge output must be new")
    env = dict(os.environ, GOENV="off", GOWORK="off", GOTOOLCHAIN="go1.27.4", GOFLAGS="", GOTELEMETRY="off",
               GOOS=("windows" if os.name == "nt" else "linux") if native else "linux",
               GOARCH="amd64", GOAMD64="v1", CGO_ENABLED="0")
    version = subprocess.check_output([go, "version"], cwd=BASE, env=env, text=True).split()
    require(version[2] == "go1.27.4", "Replay bridge requires Go 1.27.4")
    with tempfile.TemporaryDirectory(prefix="rc-planning-replay-") as temporary:
        work = Path(temporary)
        for package, name in (("cache", "planning_l3_replay_cache.go"), ("api", "planning_l3_replay_api_test.go")):
            source = work / name
            source.write_bytes((HERE / (name + ".txt")).read_bytes())
            overlay[str(BASE / "internal" / package / name)] = str(source)
        spec = work / "overlay.json"
        spec.write_text(json.dumps({"Replace": overlay}), encoding="utf-8")
        subprocess.run([go, "test", "-c", "-mod=readonly", "-trimpath", "-overlay", spec, "-o", binary,
                        "./internal/api"], cwd=BASE, env=env, check=True)
    return {"candidate_sha256": F312_SHA, "bridge_sha256": sha(binary), "target": env["GOOS"] + "/amd64"}


def first_pass(audited_path, count):
    audited = {}
    request_ids = set()
    for row in records(audited_path):
        index = row.get("session_num")
        if type(index) is not int or not 0 <= index < count:
            continue
        require(index not in audited, "First-pass audited session is ambiguous")
        request_id = row.get("request_id")
        require(not request_id or request_id not in request_ids, "Gateway request identity is ambiguous")
        if request_id:
            request_ids.add(request_id)
        audited[index] = row
    require(len(audited) == count, "First-pass audited input coverage differs")
    return audited


def private_archives(case, audited, labels):
    artifacts = case / "native" / "artifacts"
    paths = sorted(artifacts.rglob("profile_export_raw.jsonl")) or sorted(artifacts.rglob("raw_records_*.jsonl"))
    seen = set()
    for path in paths:
        for raw in records(path):
            meta = raw.get("metadata") or {}
            index = meta.get("session_num")
            if meta.get("benchmark_phase") != "profiling" or index not in audited:
                continue
            require(index not in seen, "Private native first-pass session is ambiguous")
            seen.add(index)
            row = audited[index]
            if (raw.get("status") != 200 or row.get("ok") is not True or not row.get("client_request_id")
                    or meta.get("x_request_id") != row.get("client_request_id")):
                continue
            require(payload_hash(raw["payload"]) == labels[index]["payload_sha256"],
                    "Private native payload differs from sealed input")
            try:
                events, answer, finish, done = visible_events(raw)
            except (ValueError, AttributeError, TypeError):
                continue
            if digest(answer) != row.get("answer_sha256") or finish != row.get("finish_reasons"):
                continue
            yield index, events, answer, finish == ["stop"] and done == 1


def archive_seeds(case, input_path):
    response_path = case / "cache-seeds.json"
    if not response_path.is_file():
        return [], {}
    seed_input = input_path.with_name("seed.jsonl")
    seed_labels = input_path.with_name("seed.labels.jsonl")
    if not seed_input.is_file() or not seed_labels.is_file():
        return [], {"archive_available": True, "workload_available": False}
    files = {"input_sha256": sha(seed_input), "labels_sha256": sha(seed_labels), "archive_sha256": sha(response_path)}
    responses, inputs, labels = json.loads(response_path.read_bytes()), list(records(seed_input)), list(records(seed_labels))
    if sha(input_path) == INPUT_SHA:
        require((files["input_sha256"], files["labels_sha256"], len(labels)) == (SEED_INPUT_SHA, SEED_LABEL_SHA, 64),
                "Historical seed input binding differs")
    require(len(responses) == len(inputs) == len(labels), "Seed archive response coverage differs")
    seeds = []
    for index, (response, payload, label) in enumerate(zip(responses, inputs, labels)):
        require(label.get("index") == index and payload_hash(payload) == label.get("payload_sha256")
                and label.get("intent_id") == response.get("intent_id")
                and type(label.get("answer")) is int and label["answer"] == response.get("expected"),
                "Seed archive and workload identity differ")
        if (response.get("status") == 200 and response.get("done") is True and response.get("oracle_ok") is True
                and response.get("finish_reasons") == ["stop"] and isinstance(response.get("raw_sse"), str)
                and isinstance(response.get("answer"), str)):
            seeds.append((index, payload, label["answer"], response["raw_sse"], digest(response["answer"])))
    return seeds, files


def bridge_checks(binary, payloads, policy, case, audited, labels, seeds=()):
    checked, ordinary = {}, set()
    private = private_archives(case, audited, labels)
    with subprocess.Popen([binary.resolve(strict=True), "-test.run", "^TestPlanningL3ArchiveReplay$"],
                          env=dict(os.environ, ROUTECACHE_ARCHIVE_REPLAY="1"), stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as process:
        def check(index, request, expected, events=None, raw_sse=""):
            wire = {"index": index, "request": request, "events": events, "raw_sse": raw_sse,
                    "policy": policy, "expected": expected}
            process.stdin.write((json.dumps(wire, ensure_ascii=False) + "\n").encode())
            process.stdin.flush()
            response = process.stdout.readline()
            require(response.startswith(b"{"), "Planning replay bridge failed")
            item = json.loads(response)
            require(item["index"] == index, "Planning replay bridge reply identity differs")
            checked[index] = item

        try:
            for index, events, answer, stopped in private:
                if not is_origin(audited[index]) or not stopped:
                    continue
                try:
                    parsed = json.loads(answer)
                    correct = (isinstance(parsed, dict) and type(parsed.get("result")) is int
                               and parsed["result"] == labels[index]["answer"])
                except ValueError:
                    correct = False
                require(correct == audited[index].get("oracle_ok"), "Private response differs from independent oracle")
                if correct:
                    ordinary.add(index)
                check(index, payloads[index], labels[index]["answer"], events)
            for index in audited:
                if index not in checked and labels[index]["kind"] == "semantic":
                    check(index, payloads[index], labels[index]["answer"])
            for index, request, expected, raw_sse, _ in seeds:
                check(-index - 1, request, expected, raw_sse=raw_sse)
            process.stdin.close()
            require(process.stdout.read().strip() == b"PASS" and process.wait() == 0, "Planning replay bridge failed")
        finally:
            if process.poll() is None:
                process.kill()
    return checked, ordinary


def seed_witnesses(seeds, checked):
    witnesses = defaultdict(list)
    for index, _, _, _, expected_sha in seeds:
        contract = checked[-index - 1]
        for parser, archive in (contract.get("answers") or {}).items():
            if archive.get("valid") is True and archive["answer_sha256"] == expected_sha:
                key = (parser, contract["prompt"], contract["context"], expected_sha, archive["answer_id"], archive["answer_model"])
                witnesses[key].append((contract, archive))
    return witnesses


def is_origin(row):
    return row.get("ok") is True and bool(row.get("cache_status")) and row["cache_status"] not in REUSED


def is_correct_l3(row):
    return (row.get("ok") is True and row.get("oracle_ok") is True and row.get("truncated") is False
            and row.get("cache_status") == "HIT" and row.get("cache_layer") == "L3")


def point_key(point):
    if (not isinstance(point, dict) or not isinstance(point.get("point_id"), str) or not point["point_id"]
            or any(not is_digest(point.get(field)) for field in POINT_FIELDS[1:] if not field.endswith("_ns"))
            or any(type(point.get(field)) is not int or point[field] <= 0 for field in ("stored_ns", "expires_ns"))):
        return None
    return tuple(point[field] for field in POINT_FIELDS)


def traces(path):
    by_request, publications = defaultdict(lambda: defaultdict(list)), defaultdict(list)
    sequences = set()
    schemas = set()
    start, end = [], []
    if path is None:
        return by_request, publications, {"complete": False, "known_events": 0}
    for event in records(path):
        if event.get("kind") == "run_start":
            start.append(event)
            continue
        if event.get("kind") == "run_end":
            end.append(event)
            continue
        if event.get("kind") not in EVENTS:
            continue
        seq, ns, rid = event.get("seq"), event.get("ns"), event.get("lookup_id")
        schema = event.get("schema")
        require(type(schema) is int and schema in EVENT_SCHEMAS and type(seq) is int and type(ns) is int and seq > 0 and ns > 0
                and isinstance(rid, str) and rid and seq not in sequences, "Ambiguous planning event framing")
        schemas.add(schema)
        sequences.add(seq)
        by_request[rid][event["kind"]].append(event)
        if event["kind"] == "stage1_publish":
            key = point_key(event.get("point"))
            if key is not None:
                publications[key].append(event)
    header, footer = (start[0] if len(start) == 1 else {}), (end[0] if len(end) == 1 else {})
    total = len(sequences)
    schema = header.get("schema")
    complete = (type(schema) is int and schema in EVENT_SCHEMAS and type(footer.get("schema")) is int
                and footer["schema"] == schema and schemas <= {schema} and header.get("seq") == 0
                and footer.get("seq") == total + 1 and footer.get("seen") == footer.get("written") == total
                and footer.get("dropped") == 0 and (not sequences or max(sequences) == total))
    policy = header.get("policy_sha256")
    dropped = footer.get("dropped")
    return by_request, publications, {"complete": complete, "known_events": total,
                                        "dropped": dropped if type(dropped) is int else None,
                                        "event_schema": schema if type(schema) is int and schema in EVENT_SCHEMAS else None,
                                        "policy_sha256": policy if is_digest(policy) else None}


def single(group, kind):
    events = group.get(kind, [])
    return events[0] if len(events) == 1 else {}


def before(first, second):
    return first["seq"] < second["seq"] and first["ns"] <= second["ns"]


def deadline_rejection(hybrid, confirm, *, sealed_v2_no_deadline=False):
    remaining = hybrid.get("budget_ns")
    if hybrid["schema"] == 1:
        # The old probe wrote zero both for absent deadlines and at the boundary.
        if type(remaining) is not int:
            return "planning_deadline_evidence_missing"
        if remaining == 0:
            return None if sealed_v2_no_deadline else "legacy_zero_budget_ambiguous"
        if remaining < 0 or confirm["ns"] - hybrid["ns"] >= remaining:
            return "planning_deadline_expired"
        return None
    for event in (hybrid, confirm):
        if not DEADLINE_FIELDS <= event.keys():
            return "planning_deadline_evidence_missing"
        present, deadline, budget, elapsed, error = (event[key] for key in
            ("deadline_present", "deadline_ns", "budget_ns", "deadline_elapsed", "context_err"))
        if type(present) is not bool or type(elapsed) is not bool or error not in ("none", "canceled", "deadline_exceeded", "other"):
            return "planning_deadline_evidence_invalid"
        if present:
            if type(deadline) is not int or deadline <= 0 or type(budget) is not int:
                return "planning_deadline_evidence_invalid"
        elif deadline is not None or budget is not None or elapsed:
            return "planning_deadline_evidence_invalid"
        if error == "canceled":
            return "planning_context_canceled"
        if error == "deadline_exceeded" or (present and (elapsed or budget <= 0)):
            return "planning_deadline_expired"
        if error != "none":
            return "planning_context_error"
    if (hybrid["deadline_present"] is not confirm["deadline_present"] or hybrid["deadline_ns"] != confirm["deadline_ns"]
            or (hybrid["deadline_present"] and confirm["budget_ns"] > remaining)):
        return "planning_deadline_evidence_inconsistent"
    return None


def source_proof(point, query, hybrid, by_request, publications, audited_by_id, checked, seeds):
    key = point_key(point)
    matches = publications.get(key, [])
    if len(matches) != 1:
        return "publication_unknown", None
    published = matches[0]
    rid = published["lookup_id"]
    source = audited_by_id.get(rid)
    group = by_request[rid]
    final = single(group, "lookup_return")
    origin = single(group, "origin_collector")
    acks = [event for event in group.get("qdrant_ack", []) if point_key(event.get("point")) == key]
    if not final or final.get("hit") is not False or (source is not None and not is_origin(source)):
        return "prior_miss_unproved_or_reused", None
    if not origin or origin.get("strict") is not True or origin.get("raw_terminal") is not True:
        return "original_stop_unproved", None
    if len(acks) != 1 or acks[0].get("acknowledged") is not True or acks[0].get("truncated") is True:
        return "qdrant_ack_unproved", None
    ack = acks[0]
    if (not before(final, origin) or not before(origin, ack) or not before(ack, published)
            or not before(published, hybrid) or published["ns"] >= hybrid["stage1_ns"]):
        return "publication_order_unproved", None
    if not (ack.get("collection") == published.get("collection") == hybrid["collection"]
            and point["scope"] == hybrid["scope"]):
        return "isolation_scope_mismatch", None
    parser = origin.get("parser")
    if source is None:
        seed_key = (parser, point["source_prompt"], point["source_context"], point["answer_sha256"],
                    point["answer_id"], point["answer_model"])
        matches = seeds.get(seed_key, [])
        if len(matches) != 1:
            return "private_seed_or_first_pass_origin_unproved", None
        contract, archive = matches[0]
    else:
        contract = checked.get(source["session_num"], {})
        archive = (contract.get("answers") or {}).get(parser, {})
    if (not contract.get("recognized") or not contract.get("oracle_match") or contract["task"] != query["task"]
            or contract["prompt"] != point["source_prompt"] or contract["context"] != point["source_context"]
            or query["context"] != point["source_context"]):
        return "source_contract_unproved", None
    if (archive.get("valid") is not True or (source is not None and
            (source.get("oracle_ok") is not True or source.get("truncated") is not False))):
        return "source_reason_or_result_unproved", None
    if (archive["answer_sha256"] != point["answer_sha256"] or origin.get("answer_sha256") != point["answer_sha256"]
            or (source is not None and source.get("answer_sha256") != point["answer_sha256"])
            or archive["answer_id"] != point["answer_id"] or origin.get("answer_id") != point["answer_id"]
            or origin.get("answer_model") != point["answer_model"]
            or archive["answer_model"] != point["answer_model"]):
        return "origin_answer_identity_mismatch", None
    return "verified", rid


def prove(row, query, by_request, publications, audited_by_id, checked, seeds, *, sealed_v2_no_deadline=False):
    group = by_request.get(row.get("request_id"), {})
    hybrid, final = single(group, "hybrid"), single(group, "lookup_return")
    planning_confirms = [event for event in group.get("confirm", []) if event.get("path") == "planning"]
    if not group:
        return "lookup_timeline_unavailable"
    if not hybrid and not planning_confirms and final and final.get("hit") is False:
        return "observed_original_path"
    if not hybrid or not final:
        return "lookup_timeline_incomplete"
    if not query.get("recognized") or not query.get("oracle_match"):
        return "planning_contract_rejected"
    if hybrid.get("planning") is not True:
        return "planning_gate_inactive"
    candidates = hybrid.get("candidates")
    if (hybrid.get("truncated") is not False or not isinstance(candidates, list)
            or type(hybrid.get("candidate_count")) is not int or hybrid["candidate_count"] != len(candidates)):
        return "ordered_candidates_incomplete"
    if not planning_confirms and final.get("reason") != "verified_planning":
        return "observed_original_path"
    if len(planning_confirms) != 1:
        return "planning_reread_unavailable"
    confirm = planning_confirms[0]
    if confirm.get("accepted") is False:
        if hybrid["schema"] == 2 and before(hybrid, confirm) and before(confirm, final):
            rejected = deadline_rejection(hybrid, confirm)
            if rejected:
                return rejected
        return "planning_reread_rejected"
    if (confirm.get("accepted") is not True or confirm.get("truncated") is not False
            or final.get("hit") is not True or final.get("reason") != "verified_planning"
            or not before(hybrid, confirm) or not before(confirm, final)
            or type(confirm.get("elapsed_ns")) is not int or confirm["elapsed_ns"] < 0
            or hybrid.get("stage1_enabled") is not True or type(hybrid.get("stage1_ns")) is not int
            or not 0 < hybrid["stage1_ns"] <= hybrid["ns"]
            or not hybrid.get("collection") or hybrid["collection"] != confirm.get("collection")):
        return "planning_timeline_unproved"
    rejected = deadline_rejection(hybrid, confirm, sealed_v2_no_deadline=sealed_v2_no_deadline)
    if rejected:
        return rejected
    selected, reread = confirm.get("selected"), confirm.get("reread")
    if not isinstance(selected, list) or not isinstance(reread, list) or len(selected) != 2 or len(reread) != 2:
        return "reread_points_incomplete"
    keys = [point_key(point) for point in selected]
    if None in keys:
        return "selected_point_fields_unknown"
    candidate_keys = [point_key(point) for point in candidates]
    if any(candidate_keys.count(key) != 1 for key in keys) or candidate_keys.index(keys[0]) >= candidate_keys.index(keys[1]):
        return "selected_points_not_in_ordered_candidates"
    if Counter(map(point_key, reread)) != Counter(keys):
        return "reread_version_changed"
    first, second = selected
    if (any(first[field] == second[field] for field in ("point_id", "source_request", "source_prompt", "answer_id"))
            or first["answer_model"] != second["answer_model"]):
        return "source_independence_rejected"
    sources = set()
    for point in selected:
        if point["stored_ns"] > hybrid["ns"] or point["expires_ns"] <= confirm["ns"]:
            return "source_stale_or_future"
        reason, rid = source_proof(point, query, hybrid, by_request, publications, audited_by_id, checked, seeds)
        if reason != "verified":
            return reason
        sources.add(rid)
    if len(sources) != 2:
        return "source_independence_rejected"
    if not is_correct_l3(row) or row.get("answer_sha256") != first["answer_sha256"]:
        return "delivered_answer_unproved"
    return "verified"


def original_reasons(path, audited):
    if not path.exists():
        return set()
    by_id = {row["request_id"]: row for row in audited.values() if row.get("request_id")}
    id_counts = Counter(row.get("request_id") for row in audited.values())
    found, complete = {}, set()
    with path.open("rb") as stream:
        for raw in stream:
            if b'"request"' not in raw:
                continue
            try:
                event = json.loads(raw)
            except ValueError:
                continue
            if not isinstance(event, dict):
                continue
            rid = event.get("request_id")
            if rid in by_id and event.get("msg") == "request":
                budget = event.get("semantic_performance_budget_ms")
                if (rid not in found and id_counts[rid] == 1 and event.get("path") == "/v1/chat/completions"
                        and event.get("semantic_query_observed") is True and event.get("semantic_complete_lookup") is True
                        and type(budget) is int and budget == 0 and event.get("semantic_reason") == "verified_planning"
                        and event.get("semantic_timeout") is not True and event.get("semantic_failure_open") is not True):
                    complete.add(rid)
                else:
                    complete.discard(rid)
                found[rid] = event.get("semantic_reason") if rid not in found else None
    for rid, reason in found.items():
        by_id[rid]["semantic_reason"] = reason
    return complete


def legacy_v2_witnesses(args, seal, trace, access_witnesses, bindings, seed_receipt):
    if seal is None:
        return set(), None
    require(sha(seal) == SEALED_V2_REPLAY_SHA, "Legacy recovery applies only to the exact sealed v2 replay")
    frozen = json.loads(seal.read_bytes())
    require(trace.get("complete") is True and trace.get("event_schema") == 1
            and args.expected_requests == frozen["first_pass_count"]
            and all(frozen[key] == value for key, value in bindings.items())
            and all(frozen["seed_archive"][key] == seed_receipt.get(key)
                    for key in ("input_sha256", "labels_sha256", "archive_sha256")),
            "Legacy recovery archive does not match the v2 seal")
    root_config = args.case.parent / "active.yaml"
    config = args.case / "gateway.yaml"
    access = args.case / "gateway.log"
    enabled, root_digest = False, None
    if root_config.is_file() and config.is_file():
        import yaml

        try:
            root = yaml.safe_load(root_config.read_bytes())
            root_digest = digest(json.dumps(root, sort_keys=True, separators=(",", ":")))
            effective = yaml.safe_load(config.read_bytes())
            enabled = (root_digest == SEALED_V2_CONFIG_SHA
                       and root["cache"]["l3"]["complete_lookup"] is True
                       and effective["cache"]["l3"]["complete_lookup"] is True)
        except (KeyError, TypeError, ValueError, yaml.YAMLError):
            pass
    # In this exact binary the HTTP request root has no deadline. Complete
    # lookup adds none on the caller, sync or query path. Accepted confirm
    # checks the same context's Err after the real two-point read.
    witnesses = access_witnesses if enabled else set()
    return witnesses, {"source_replay_sha256": SEALED_V2_REPLAY_SHA, "normalized_config_sha256": root_digest,
                       "config_sha256": sha(config) if config.is_file() else None,
                       "gateway_log_sha256": sha(access) if access.is_file() else None, "config_complete_lookup": enabled,
                       "unique_access_witnesses": len(witnesses)}


def retrospective_pool(audited, labels, checked, ordinary):
    prior = defaultdict(set)
    counts = Counter()
    sources = sorted((row["end_ns"], index) for index in ordinary for row in (audited[index],)
                     if type(row.get("end_ns")) is int and checked[index].get("oracle_match"))
    cursor = 0
    requests = sorted((row["start_ns"], index) for index, row in audited.items()
                      if type(row.get("start_ns")) is int and labels[index]["kind"] == "semantic")
    for start, index in requests:
        while cursor < len(sources) and sources[cursor][0] < start:
            source = checked[sources[cursor][1]]
            prior[source["task"], source["context"]].add(source["prompt"])
            cursor += 1
        if audited[index].get("semantic_reason") != "low_margin":
            continue
        counts["low_margin_with_issue_time"] += 1
        query = checked[index]
        if query.get("oracle_match"):
            counts["low_margin_planning_contract"] += 1
            if len(prior[query["task"], query["context"]]) >= 2:
                counts["low_margin_with_two_earlier_correct_stop_origins"] += 1
    return {"oracle_correct_original_stop_origins": len(ordinary), **dict(counts)}


def load_baseline(rows_path, summary_path, input_sha, count):
    if rows_path is None:
        return {}
    summary = json.loads(summary_path.read_bytes())
    if summary.get("schema") == "b216-planning-l3-safe-history-v1":
        require(summary.get("planning_contract", {}).get("workload_sha256") == input_sha
                and summary.get("observed_b216", {}).get("first_pass") == count
                and summary.get("ledger_sha256") == sha(rows_path), "b216 baseline evidence binding differs")
        with gzip.open(rows_path, "rt", encoding="utf-8") as stream:
            rows = [json.loads(line) for line in stream if line.strip()]
    else:
        require(summary.get("input_sha256") == input_sha and summary.get("first_pass_count") == count
                and summary.get("rows_sha256") == sha(rows_path), "Baseline evidence arm binding differs")
        rows = list(records(rows_path))
    baseline = {row["index"]: row["original"] for row in rows}
    require(len(baseline) == len(rows), "Baseline evidence index is ambiguous")
    return baseline


def comparison(previous, current, verdict, covered, observed_original=False):
    if not covered:
        return "unknown"
    if is_correct_l3(current) and verdict == "verified":
        return "proven_retained" if is_correct_l3(previous) else "proven_added"
    if is_correct_l3(previous) and not is_correct_l3(current) and current.get("ok") is True:
        return "proven_degraded"
    if observed_original or verdict == "observed_original_path":
        if is_correct_l3(previous) and is_correct_l3(current):
            return "proven_retained"
        if not is_correct_l3(previous) and not is_correct_l3(current):
            return "observed_unchanged"
    return "unknown"


def safe_original(row):
    original = {key: row.get(key) for key in ORIGINAL_FIELDS}
    for key in ("cache_status", "cache_layer", "semantic_reason"):
        value = original[key]
        if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", value):
            original[key] = None
    for key in ("ok", "oracle_ok", "truncated"):
        if type(original[key]) is not bool:
            original[key] = None
    value = original["finish_reasons"]
    original["finish_reasons"] = [item for item in value if isinstance(item, str) and item in {
        "stop", "length", "tool_calls", "function_call", "content_filter", "error"}] if isinstance(value, list) else None
    return original


def replay(args):
    manifest_path = args.case / "manifest.json"
    try:
        manifest = json.loads(manifest_path.read_bytes())
    except OSError:
        raise ValueError("Arm manifest is unavailable") from None
    audited_path = args.case / "requests-audited.jsonl"
    input_sha, label_sha = sha(args.input), sha(args.input_labels)
    gateway_sha = manifest.get("gateway_sha256")
    require(manifest.get("role") == "G" and manifest.get("concurrency") == 64 and is_digest(gateway_sha)
            and manifest.get("input_sha256") == input_sha, "Private arm manifest binding differs")
    if gateway_sha == B216_SHA:
        require((input_sha, label_sha) == (INPUT_SHA, LABEL_SHA), "Frozen b216 workload binding differs")
    require(is_digest(args.policy_sha256), "A reviewed policy SHA256 is required")
    labels, payloads = list(records(args.input_labels)), list(records(args.input))
    count = args.expected_requests
    require(0 < count <= len(labels) == len(payloads) and all(
        label.get("index") == index and label.get("kind") in {"semantic", "new"}
        and type(label.get("answer")) is int and label.get("payload_sha256") == payload_hash(payloads[index])
        for index, label in enumerate(labels)), "Input label coverage or payload digest differs")
    require(len({label["payload_sha256"] for label in labels[:count]}) == count, "First-pass payloads are not unique")
    baseline = load_baseline(args.baseline_rows, args.baseline_summary, input_sha, count)
    audited = first_pass(audited_path, count)
    for index, row in audited.items():
        require(row.get("kind") == labels[index]["kind"] and row.get("payload_sha256") == labels[index]["payload_sha256"],
                "Audited workload identity differs")
    access_witnesses = original_reasons(args.case / "gateway.log", audited)
    archived_seeds, seed_receipt = archive_seeds(args.case, args.input)
    checked, ordinary = bridge_checks(args.bridge, payloads, args.policy_sha256, args.case, audited, labels, archived_seeds)
    seeds = seed_witnesses(archived_seeds, checked)
    by_request, publications, trace = traces(args.events)
    bindings = {"gateway_sha256": gateway_sha, "input_sha256": input_sha, "input_labels_sha256": label_sha,
                "policy_sha256": args.policy_sha256, "audited_sha256": sha(audited_path), "manifest_sha256": sha(manifest_path),
                "events_sha256": sha(args.events) if args.events is not None else None, "bridge_sha256": sha(args.bridge)}
    legacy_witnesses, legacy_receipt = legacy_v2_witnesses(args, getattr(args, "legacy_v2_seal", None), trace,
                                                          access_witnesses, bindings, seed_receipt)
    matches_policy = trace.get("policy_sha256") == args.policy_sha256
    audited_by_id = {row["request_id"]: row for row in audited.values() if row.get("request_id")}
    rows, totals, reasons, parsers, deadline_sources = [], Counter(), Counter(), Counter(), Counter()
    for index, row in sorted(audited.items()):
        if labels[index]["kind"] != "semantic":
            continue
        if args.events is None:
            verdict = "historical_timeline_unavailable"
        elif not trace["complete"]:
            verdict = "diagnostic_timeline_incomplete"
        elif not matches_policy:
            verdict = "planning_policy_inactive_or_mismatched"
        else:
            verdict = prove(row, checked[index], by_request, publications, audited_by_id, checked, seeds,
                            sealed_v2_no_deadline=row.get("request_id") in legacy_witnesses)
        original = safe_original(row)
        final = single(by_request.get(row.get("request_id"), {}), "lookup_return")
        observed_original = (bool(final.get("reason")) and final.get("reason") != "verified_planning"
                             and final.get("hit") is is_correct_l3(original))
        classification = comparison(baseline.get(index), original, verdict,
                                    index in baseline and trace["complete"] and matches_policy, observed_original)
        item = {"index": index, "original": original, "classification": classification, "reason": verdict,
                "strict_sources_proven": verdict == "verified"}
        if verdict == "verified":
            group = by_request[row["request_id"]]
            hybrid = single(group, "hybrid")
            confirm = next(event for event in group["confirm"] if event.get("path") == "planning")
            item["candidate_count"] = hybrid["candidate_count"]
            if hybrid["schema"] == 2:
                deadline_source = "explicit_context"
            elif hybrid["budget_ns"] == 0:
                deadline_source = "sealed_v2_complete_lookup"
            else:
                deadline_source = "legacy_positive_budget"
            deadline_sources[deadline_source] += 1
            item["deadline_source"] = deadline_source
            item["remaining_budget_ns"] = hybrid["budget_ns"] if deadline_source != "sealed_v2_complete_lookup" else None
            item["deadline_present"] = hybrid["deadline_present"] if hybrid["schema"] == 2 else hybrid["budget_ns"] > 0
            item["confirm_elapsed_ns"] = confirm["elapsed_ns"]
            item["source_parsers"] = []
            for point in confirm["selected"]:
                source_id = publications[point_key(point)][0]["lookup_id"]
                parser = single(by_request[source_id], "origin_collector")["parser"]
                item["source_parsers"].append(parser)
                parsers[parser] += 1
        rows.append(item)
        totals[classification] += 1
        reasons[verdict] += 1
    if count == 20_000:
        require(len(rows) == 10_000, "Full first-pass semantic denominator differs")
    require(args.rows.resolve() != args.output.resolve() and not args.rows.exists() and not args.output.exists(),
            "Choose two new safe output paths")
    with args.rows.open("x", encoding="utf-8", newline="\n") as output:
        for row in rows:
            output.write(json.dumps(row, separators=(",", ":")) + "\n")
    result = {
        "schema": "planning-l3-private-replay-v1", "candidate_sha256": F312_SHA, **bindings,
        "rows_sha256": sha(args.rows), "trace": trace, "first_pass_count": count, "semantic_count": len(rows),
        "seed_archive": {**seed_receipt, "quality_eligible": len(archived_seeds),
                         "unique_parser_witnesses": sum(len(matches) == 1 for matches in seeds.values())},
        "observed_correct_l3": sum(is_correct_l3(row["original"]) for row in rows),
        "strict_sources_proven": reasons["verified"], "classification_counts": dict(totals), "reason_counts": dict(reasons),
        "verified_source_parsers": dict(parsers),
        "verified_deadline_sources": dict(deadline_sources),
        "legacy_deadline_recovery": legacy_receipt,
        "strict_archive_shape_passed": sum("strict" in (item.get("answers") or {}) for item in checked.values()),
        "origin_metadata_shape_passed": sum("origin_metadata" in (item.get("answers") or {}) for item in checked.values()),
        "historical_opportunities": retrospective_pool(audited, labels, checked, ordinary),
    }
    if gateway_sha == B216_SHA:
        result["historical_opportunities"]["reported_low_margin_parseable_two_earlier_correct_origins"] = 7159
    with args.output.open("x", encoding="utf-8", newline="\n") as output:
        output.write(json.dumps(result, indent=2) + "\n")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    compile_parser = commands.add_parser("build")
    compile_parser.add_argument("--go", default="go")
    compile_parser.add_argument("--binary", type=Path, required=True)
    compile_parser.add_argument("--native", action="store_true")
    play_parser = commands.add_parser("replay")
    for name in ("case", "input", "input-labels", "bridge", "rows", "output"):
        play_parser.add_argument(f"--{name}", type=Path, required=True)
    for name in ("events", "baseline-summary", "baseline-rows"):
        play_parser.add_argument(f"--{name}", type=Path)
    play_parser.add_argument("--legacy-v2-seal", type=Path, help="Original sealed v2 replay summary for conditional recovery")
    play_parser.add_argument("--policy-sha256", required=True)
    play_parser.add_argument("--expected-requests", type=int, default=20_000)
    args = parser.parse_args()
    if args.command == "build":
        result = build(args.go, args.binary, args.native)
    else:
        require((args.baseline_rows is None) == (args.baseline_summary is None), "Baseline rows and summary must be paired")
        result = replay(args)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
