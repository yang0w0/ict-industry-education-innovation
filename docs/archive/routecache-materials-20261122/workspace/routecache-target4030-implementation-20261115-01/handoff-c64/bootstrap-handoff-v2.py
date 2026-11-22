"""PRE-C64 bootstrap v2; --selftest reads closed metadata only and writes no ledger."""
import argparse
import collections
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import socket
import sys
import time

sys.dont_write_bytecode = True
from ledger_helper import NM, canonical, comparisons, event, metric_template, render_history, seal, selftest, sha

ROOT = Path(__file__).resolve().parent.parent
AUTH_TEXT_SHA = "3337d3b860bc61ec69b68eec00757ca0123654de96f4a4e21ca5bdc624e4fa89"
CANDIDATE_SHA = "3a05ad8e10d4e9f3867066ac8cc242d8ea350f8a0af08ff3e3a06a37a9268bad"
REVISION_SHA = "39e2c984272786ffae0e72806f032c8326e071b743aaa75e2cc890e44a7dbda0"
PORTS = [19401, 19402, 19403, 19404, 19490, 19491, 19433, 19434, 19481, 19482]
V1_SHA = "6192d6db216a5a47a419fa6442c1d14ada2dd2c0f65beb0fb18ce1216277aebf"
LEGACY_SOURCE_TURN = "01a1de0b-69ed-7501-9b5d-7e633ff7a5e7"


def read(path, required=True):
    if not Path(path).exists() and not required:
        return None
    return json.loads(Path(path).read_text("utf-8-sig"))


def evidence(*paths):
    return [dict(path=str(Path(p).resolve()), sha256=sha(p)) for p in paths if Path(p).exists()]


def timestamp(value):
    return datetime.fromtimestamp(value, timezone.utc).isoformat() if isinstance(value, (int, float)) else value or NM


def ready_gate(root):
    workspace = root.parent
    lock = workspace / "routecache-performance-runtime.lock.json"
    if lock.exists():
        raise RuntimeError("global runtime is still owned; bootstrap refused")
    sockets = []
    try:
        for port in PORTS:
            sock = socket.socket()
            sockets.append(sock)
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            sock.bind(("127.0.0.1", port))
    except OSError as error:
        raise RuntimeError("benchmark ports are not all free; external processes untouched") from error
    finally:
        for sock in sockets:
            sock.close()
    perf = workspace / "rc4030-perf"
    for name in ["cache02", "cpu01", "slots01", "diag01", "affinity01", "affinity02", "affinity03"]:
        folder = perf / name
        if (folder / "runtime.lock.json").exists():
            raise RuntimeError("local runtime still owned: " + name)
        ended = read(folder / "runtime-ended.json")
        if set(ended.get("ports_free", [])) != set(PORTS):
            raise RuntimeError("missing final runtime/port closure evidence: " + name)
        # Read no live log. At bootstrap all process ledgers must be closed.
        for process_file in (folder / "runs").glob("*/processes.json"):
            processes, closures = read(process_file), read(process_file.parent / "closures.json")
            opened = collections.Counter((p["name"], p["pid"]) for p in processes)
            closed = collections.Counter((p["name"], p["pid"]) for p in closures)
            if opened != closed or any("cleanup_error" in c for c in closures):
                raise RuntimeError("owned process ledger not closed: " + str(process_file.parent))
    return dict(checked_unix=time.time(), all_ports_free=PORTS, global_lock_absent=True,
                campaign_process_ledgers_closed=True, runtime=None, remote_physical_stop="UNKNOWN")


def window_metrics(arm):
    raw = arm.get("raw_wire_ttft_ms", {})
    paths=arm.get("cache_paths")
    hits=sum(n for k,n in paths.items() if k.split("/")[0] in ("HIT","MERGED") or k.split("/")[-1] in ("L1","L2","L3")) if isinstance(paths,dict) else NM
    repeat=arm.get("cohort_counts",{}).get("REPEAT",NM)
    new_reuse=arm.get("audit",{}).get("new_reused",arm.get("new_reuse",NM))
    return dict(name=arm.get("name"), concurrency=arm.get("concurrency"), scenario=arm.get("scenario"), setting=arm.get("setting", NM),
        arm=arm.get("arm"), requests=arm.get("requests", NM), p99_ms=raw.get("p99", arm.get("ttft_p99", NM)),
        p95_ms=raw.get("p95", arm.get("ttft_p95", NM)), p55_ms=raw.get("p55", arm.get("ttft_p55", NM)),
        tpot_all=arm.get("all", {}).get("tpot_ms", {}).get("mean", arm.get("tpot_all", NM)),
        tpot_origin=arm.get("origin", {}).get("tpot_ms", {}).get("mean", arm.get("tpot_origin", NM)),
        rps=arm.get("native_request_rps", arm.get("rps", NM)), errors=arm.get("errors", NM),
        new_reuse=new_reuse,cached_hits=hits,repeat_denominator=repeat,
        repeat_hits=hits-new_reuse if isinstance(hits,int) and isinstance(new_reuse,int) else NM,
        quality=arm.get("status", arm.get("quality", NM)))


def import_campaign(root, folder, label=None, legacy=False, chat="UNKNOWN"):
    manifest = read(folder / "manifest.json")
    ended, closed = read(folder / "runtime-ended.json", False) or {}, read(folder / "closed.json", False) or {}
    ledger = read(folder / "ledger.json", False) or {}
    if legacy:
        summary = read(folder / "summary.json")
        measured = [window_metrics(a) for a in summary.get("arms", [])]
        pooled = (read(folder / "paired-analysis.json").get("cells", []))
    else:
        measured = [window_metrics(read(folder/"runs"/w["name"]/"analysis.json",False) or w) for w in ledger.get("windows", [])]
        pooled = ledger.get("pooled", [])
    receipts = [read(p) for p in (folder / "runs").glob("*/receipt.json")]
    # Startup failures can have a failed receipt but no analysis/ledger row.
    planned = manifest.get("arms", [])
    recorded = {w["name"] for w in measured}
    for receipt in receipts:
        if receipt.get("name") not in recorded:
            measured.append(dict(name=receipt.get("name"), state=receipt.get("state"), requests=NM, **metric_template()))
    finished = read(folder / "finished.json", False) or {} if legacy else {}
    if legacy:
        complete = (finished.get("status") == "COMPLETE" and finished.get("evidence_status") == "PASS"
            and finished.get("all_ports_free") is True and finished.get("groups") == len(planned) == 72
            and collections.Counter(r.get("name") for r in receipts) == collections.Counter(a.get("name") for a in planned)
            and all(r.get("state") == "complete" for r in receipts))
    else:
        complete = ended.get("complete") is True and closed.get("all_ports_free") is True
    failure = read(folder / "runtime-failure.json", False)
    status = "COMPLETE_HISTORICAL_ONLY" if complete else "FAILED_OR_PARTIAL_PRESERVED" if receipts or failure else "PREPARED_NOT_STARTED"
    pair_metrics = read(folder / "paired-analysis.json", False) if legacy else ledger.get("paired", [])
    name = label or folder.name
    candidate_path = manifest.get("gateway_binary") or next((a.get("gateway_binary") for a in planned if a.get("gateway_binary")), NM)
    candidate_hash = manifest.get("candidate_sha256") or manifest.get("artifacts", {}).get(candidate_path, NM)
    cfg_hashes = manifest.get("config_sha256", {})
    flags = {flag: sorted({bool(a.get("semantic_flags", {}).get(flag, False)) for a in planned})
             for flag in ("coalesce_profiles", "canonical_rerank_order")}
    elapsed = ended.get("elapsed_seconds", closed.get("elapsed_seconds", NM))
    if legacy:
        elapsed = finished.get("elapsed_seconds", elapsed)
    return event("IMPORT/"+name, name, chat=chat, started_at=timestamp(manifest.get("created_unix")),
        ended_at=timestamp(max((r.get("finished_unix", 0) for r in receipts), default=0)) if receipts else NM,
        elapsed_seconds=elapsed, starting_version=manifest.get("original_gateway_sha256", candidate_hash),
        candidate_version=dict(binary=candidate_path, sha256=candidate_hash, settings=flags),
        control="direct RR baseline for legacy OVERALL; per-cell controls remain distinct" if legacy else "original campaign controls; cache OFF is gateway control, not C64 direct baseline",
        hashes=dict(input=manifest.get("inputs_sha256", NM), labels=manifest.get("labels_sha256", NM), primes=manifest.get("prime_sha256", NM),
                    config=cfg_hashes, binary=candidate_hash, source=manifest.get("source_snapshot_sha256", NM), manifest=sha(folder/"manifest.json")),
        requests=sum(w["requests"] for w in measured if isinstance(w.get("requests"), int)), metrics=dict(scope="HISTORICAL_NON_C64", windows=measured, pooled=pooled),
        hit_denominator=[{k:w.get(k,NM) for k in ["name","concurrency","scenario","setting","arm","cached_hits","repeat_denominator","repeat_hits","new_reuse"]} for w in measured],
        new_reuse=sum(w["new_reuse"] for w in measured if isinstance(w.get("new_reuse"), int)),
        errors=sum(w["errors"] for w in measured if isinstance(w.get("errors"), int)), repeated_windows=dict(planned=len(planned), observed=len(receipts), completed=sum(r.get("state")=="complete" for r in receipts)),
        confidence_intervals=pair_metrics if complete else NM, status=status,
        adoption="NO_C64_WINNER; 16/16 anchor only; retain all successful/failed windows; never cross-attempt pair",
        evidence=evidence(folder/"manifest.json",folder/"ledger.json",folder/"summary.json",folder/"paired-analysis.json",folder/"runtime-ended.json",folder/"runtime-failure.json",folder/"closed.json",folder/"finished.json",*(folder/"runs").glob("*/analysis.json")),
        raw_runtime_failure=failure, semantic_flags=flags,
        import_note="Original campaign, not a historical chat round. Incomplete windows are retained but no complete pair/benefit is invented.")


def metadata_event(root, record_id, path, kind="VALIDATION_IMPORT", **fields):
    value = read(path)
    return event(record_id, str(path.relative_to(root)) if path.is_relative_to(root) else path.name,
        kind=kind, started_at=value.get("timestamp", value.get("at_utc", NM)), elapsed_seconds=value.get("elapsed_seconds", NM),
        status=value.get("status", "PASS" if value.get("exit_code") == 0 or value.get("pass") is True else "FAIL" if value.get("exit_code") is not None or value.get("pass") is False else "OBSERVED"),
        evidence=evidence(path), observed_metadata=value, **fields)


def diagnostic_requests(closed, summary):
    count = closed.get("business_requests")
    if isinstance(count, int):
        return count
    counts = [a.get("requests") for a in summary.get("arms", [])]
    return sum(counts) if counts and all(isinstance(n, int) for n in counts) else NM


def import_legacy_diagnostics(root, folder, chat):
    closed, summary = read(folder/"closed.json"), read(folder/"summary.json")
    return metadata_event(root, "IMPORT/legacy-observer-diagnostics", folder/"closed.json", kind="HISTORICAL_DIAGNOSTIC_IMPORT", chat=chat,
        requests=diagnostic_requests(closed, summary), metrics={"scope":"DIAGNOSTIC_EXCLUDED_FROM_PRIMARY","summary":summary},
        repeated_windows=4, adoption="DIAGNOSTIC_ONLY_NO_C64_ADOPTION")


def import_path_diagnostic(root, name, chat):
    folder = root/"checks"/name
    row = metadata_event(root, "IMPORT/"+name, folder/"receipt.json", kind="INFRA_DIAGNOSTIC_IMPORT", chat=chat,
        adoption="INFRA_CORRECTION_ONLY; path01 JSON-config misuse; path02 long500/short200; no performance gain claim")
    cases = row["observed_metadata"].get("cases", [])
    if name == "qdrant-path01":
        log = (folder/"long.log").read_text("utf-8-sig", errors="replace")
        proved = (len(cases) == 1 and cases[0].get("state") == "starting" and "create" not in cases[0]
            and "Config file via --config-path is not found:" in log and "long.json" in log
            and "Qdrant HTTP listening on 6333" in log)
        row["status"] = "FAILED_CONFIG_EXTENSION_READINESS" if proved else "UNKNOWN"
        row["evidence"] += evidence(folder/"long.log", folder/"long.json")
    else:
        observed = {c.get("case"): c for c in cases}
        proved = (set(observed) == {"long", "short"} and all(c.get("state") == "observed" for c in cases)
            and observed["long"].get("create", {}).get("status") == 500
            and "os error 3" in observed["long"].get("create", {}).get("body", "")
            and observed["short"].get("create", {}).get("status") == 200 and row["observed_metadata"].get("ports_free") is True)
        row["status"] = "INFRA_PATH_DIAGNOSTIC_COMPLETED" if proved else "UNKNOWN"
        row["evidence"] += evidence(folder/"long.yaml", folder/"short.yaml")
    if cases and all(isinstance(c.get("elapsed_seconds"), (int, float)) for c in cases):
        row["elapsed_seconds"] = sum(c["elapsed_seconds"] for c in cases)
        row["elapsed_measurement_scope"] = "SUM_OF_RECORDED_CASE_RUNTIME_SECONDS; NOT_FULL_DIAGNOSTIC_WALL"
    return row


def parent_start_evidence(root):
    contract_start = read(root/"contract-freeze-v1.json")["started_at"]
    path = root/"handoff-c64/predecessor-turn-metadata.json"
    metadata = read(path,False)
    if metadata:
        auth = read(root/"handoff-c64/AUTHORIZATION.json")["full"]
        if (metadata.get("thread_id") != auth["thread_id"] or metadata.get("turn_id") != auth["turn_id"]
                or metadata.get("source") != "mcp__codex_app__read_thread" or not isinstance(metadata.get("started_at_unix"),(int,float))):
            raise RuntimeError("parent turn metadata source mismatch")
        return timestamp(metadata["started_at_unix"]), dict(scope="ACTUAL_PARENT_TURN_START_TO_CLOSEOUT",evidence=evidence(path),source_freeze_started_at=contract_start)
    return contract_start, dict(scope="CONTRACT_FREEZE_TO_CLOSEOUT_ONLY; EARLIER_PARENT_TIME_UNKNOWN",evidence=evidence(root/"contract-freeze-v1.json"),source_freeze_started_at=contract_start)


def parent_wall(start, end):
    start_time = datetime.fromisoformat(start)
    end_time = datetime.fromisoformat(end)
    if start_time.tzinfo is None or end_time.tzinfo is None or end_time < start_time:
        raise ValueError("invalid parent closeout time bounds")
    return (end_time-start_time).total_seconds()


def time_accounting(root, rows, parent_start, parent_end):
    scopes = []
    for name, folder in [("legacy-72-receipt-span", root.parent/"routecache-rigorous-vector16-20261115-01"),
                         ("legacy-observer-4-receipt-span", root.parent/"routecache-rigorous-vector16-20261115-01/diagnostics-v2")]:
        receipts = [read(p) for p in (folder/"runs").glob("*/receipt.json")]
        starts = [r["started_unix"] for r in receipts if isinstance(r.get("started_unix"), (int,float))]
        ends = [r["finished_unix"] for r in receipts if isinstance(r.get("finished_unix"), (int,float))]
        if starts and ends:
            scopes.append(dict(scope=name, start_unix=min(starts), end_unix=max(ends),
                coverage="RECORDED_FIRST_START_TO_LAST_END_ONLY; OUTSIDE_RECEIPT_SPAN_UNKNOWN"))
    _,start_evidence = parent_start_evidence(root)
    scopes.append(dict(scope=start_evidence["scope"], start_unix=datetime.fromisoformat(parent_start).timestamp(),
        end_unix=datetime.fromisoformat(parent_end).timestamp(), coverage="PARENT_WALL_INCLUDES_CHILD_STAGES_AND_IDLE; CHILD_DURATIONS_NOT_ADDED"))
    intervals = sorted((s["start_unix"],s["end_unix"]) for s in scopes)
    merged = []
    for start,end in intervals:
        if end < start: raise ValueError("invalid recorded wall interval")
        if merged and start <= merged[-1][1]: merged[-1][1] = max(merged[-1][1],end)
        else: merged.append([start,end])
    return dict(known_active_stage_seconds=sum(r["elapsed_seconds"] for r in rows
            if r["kind"] in ("HISTORICAL_STAGE_IMPORT","HISTORICAL_DIAGNOSTIC_IMPORT","INFRA_DIAGNOSTIC_IMPORT") and isinstance(r["elapsed_seconds"],(int,float))),
        known_active_stage_measurement_scope="SUM_OF_RECORDED_STAGE_ELAPSED; MAY_OVERLAP; NOT_TOTAL_WALL; NO_CHILD_PLUS_PARENT_SUM",
        parent_round_wall_seconds=parent_wall(parent_start,parent_end), parent_round_wall_start=parent_start, parent_round_wall_end=parent_end,
        parent_round_start_evidence=start_evidence, source_freeze_started_at=start_evidence["source_freeze_started_at"],
        known_non_overlapping_wall_seconds=sum(end-start for start,end in merged), known_wall_scopes=scopes,
        known_wall_merged_intervals=merged, known_wall_measurement_scope="UNION_OF_PRIOR_LEGACY_RECEIPT_SPANS_AND_PARENT_WALL_ONLY; UNOBSERVED_GAPS_EXCLUDED",
        historical_whole_wall_seconds="UNKNOWN_UNOBSERVED_GAPS", c64_elapsed_seconds=0)


def file_only_selftest(root):
    selftest()
    if sha(root/"handoff-c64/bootstrap_handoff.py") != V1_SHA: raise AssertionError("v1 changed")
    full,_ = authorization(root)
    parent_chat = dict(host=full["host"],thread_id=full["thread_id"],title=full["thread_title"])
    legacy_chat = dict(parent_chat,verified_source="PARENT_MCP_VERIFIED_SAME_THREAD",source_turn_id=LEGACY_SOURCE_TURN)
    rigorous = root.parent/"routecache-rigorous-vector16-20261115-01"
    old = import_campaign(root,rigorous,legacy=True,chat=legacy_chat)
    diag = import_legacy_diagnostics(root,rigorous/"diagnostics-v2",legacy_chat)
    assert old["status"] == "COMPLETE_HISTORICAL_ONLY" and old["repeated_windows"]["completed"] == 72
    assert old["requests"] == 91947 and old["confidence_intervals"] != NM and old["elapsed_seconds"] == 7603.371374699986
    assert diag["requests"] == diagnostic_requests({},read(rigorous/"diagnostics-v2/summary.json")) == 5208
    paths = [import_path_diagnostic(root,n,parent_chat) for n in ("qdrant-path01","qdrant-path02")]
    assert [p["status"] for p in paths] == ["FAILED_CONFIG_EXTENSION_READINESS","INFRA_PATH_DIAGNOSTIC_COMPLETED"]
    current = import_campaign(root,root.parent/"rc4030-perf/cache02",chat=parent_chat)
    assert current["chat"] == parent_chat and old["chat"]["source_turn_id"] == LEGACY_SOURCE_TURN
    start,start_evidence = parent_start_evidence(root)
    assert datetime.fromisoformat(start).timestamp() == 1794738829 and start_evidence["scope"] == "ACTUAL_PARENT_TURN_START_TO_CLOSEOUT"
    end = datetime.now(timezone.utc).isoformat()
    timing = time_accounting(root,[old,diag,current]+paths,start,end)
    assert timing["parent_round_wall_seconds"] > 0 and timing["known_non_overlapping_wall_seconds"] >= timing["parent_round_wall_seconds"]
    assert timing["historical_whole_wall_seconds"] == "UNKNOWN_UNOBSERVED_GAPS"
    return dict(status="PASS_FILE_ONLY_NO_LEDGER_WRITTEN",legacy_requests=old["requests"],legacy_windows=72,legacy_ci_imported=True,
        legacy_diagnostic_requests=diag["requests"],path_statuses=[p["status"] for p in paths],known_chat_verified=True,
        time_measurement_scopes=timing["known_wall_measurement_scope"],v1_sha256=V1_SHA)


def import_all(root, parent_chat):
    workspace = root.parent
    rigorous = workspace / "routecache-rigorous-vector16-20261115-01"
    legacy_chat = dict(parent_chat, verified_source="PARENT_MCP_VERIFIED_SAME_THREAD", source_turn_id=LEGACY_SOURCE_TURN)
    rows = [import_campaign(root, rigorous, legacy=True, chat=legacy_chat)]
    old_diag = rigorous / "diagnostics-v2"
    # Observer windows stay separate from the 72 primary windows.
    rows.append(import_legacy_diagnostics(root, old_diag, legacy_chat))
    if (rigorous/"diagnostics/failure.json").exists():
        rows.append(metadata_event(root,"FAIL/legacy-diagnostic-preflight",rigorous/"diagnostics/failure.json",kind="FAILURE_IMPORT",chat=legacy_chat,adoption="FAILED_PREFLIGHT_PRESERVED"))
    rows.append(import_campaign(root, root/"perf/campaigns/cache-recheck-01", chat=parent_chat))
    for n in ("qdrant-path01", "qdrant-path02"):
        rows.append(import_path_diagnostic(root, n, parent_chat))
    for name in ("cache02", "cpu01", "slots01", "diag01", "affinity01", "affinity02", "affinity03"):
        rows.append(import_campaign(root, workspace/"rc4030-perf"/name, chat=parent_chat))
    rows.append(metadata_event(root,"VALIDATION/affinity03-actual-CPU",root/"affinity03-final-audit.json",kind="CPU_AFFINITY_AUDIT_IMPORT",chat=parent_chat,
        adoption="Actual CPU audit separate from 4444 evidence checks; sampling UNKNOWN remains UNKNOWN; W3 has6HIT, total6, not all zero"))
    rows.append(metadata_event(root,"FREEZE/affinity03-marker",root/"affinity03-handoff-marker.json",kind="FREEZE_MARKER_IMPORT",chat=parent_chat,
        adoption="Final published audit/marker, not an earlier PASS_PREPARED_NOT_STARTED receipt"))
    rows.append(metadata_event(root,"CLOSEOUT/predecessor-source-runtime",root/"handoff-c64/predecessor-source-runtime-closeout.json",kind="PREDECESSOR_CLOSURE_IMPORT",chat=parent_chat,
        adoption="Final predecessor source/runtime closure only; historical closeout report is not a C64 performance report"))
    for path in sorted((root/"logs").glob("*-receipt.json")):
        rows.append(metadata_event(root,"VALIDATION/"+path.stem,path,chat=parent_chat))
    rows.append(metadata_event(root,"VALIDATION/source-build-numeric",root/"checks/build-and-numeric-audit.json",chat=parent_chat))
    rows.append(metadata_event(root,"VALIDATION/4442-evidence-checks",root/"artifact/verify-focused-01/receipt.json",chat=parent_chat,
        adoption="PASS_EVIDENCE_ONLY_NOT_PERFORMANCE_ACCEPTANCE"))
    final_verify=root/"artifact/verify-focused-final-01/receipt.json"
    rows.append(metadata_event(root,"VALIDATION/4444-final-evidence-checks",final_verify,chat=parent_chat,
        adoption="EVIDENCE_INTEGRITY_ONLY; diagnostic excluded; not actual CPU affinity coverage"))
    go_counts=collections.Counter()
    for line in (root/"logs/repository-tests.log").read_text("utf-8-sig",errors="replace").splitlines():
        try: item=json.loads(line)
        except ValueError: continue
        if item.get("Test") and item.get("Action") in ("pass","skip","fail"):
            go_counts[item["Action"]]+=1
    rows.append(event("VALIDATION/Go-test-event-counts","repository-tests",kind="VALIDATION_IMPORT",chat=parent_chat,
        status="PASS" if go_counts["fail"]==0 else "FAIL", observed_test_events=dict(go_counts),
        evidence=evidence(root/"logs/repository-tests.log",root/"logs/repository-tests-receipt.json"),
        adoption="Go pass events include parent/subtests; skip Redis/external dependencies retained, not independent product acceptances"))
    numeric=read(root/"checks/build-and-numeric-audit.json")["numerical_audit"]
    numeric_path=root/"minimax-numeric-audit/report.md"
    if sha(numeric_path)!=numeric["report_sha256"]:raise RuntimeError("historical numeric report hash changed")
    numeric_counts={k:int(v) for k,v in re.findall(r"^\|\s*(PASS|FAIL|UNKNOWN|校验项总数)\s*\|\s*(\d+)\s*\|",numeric_path.read_text("utf-8-sig"),re.M)}
    rows.append(event("VALIDATION/numeric-target-audit","minimax-numeric-audit",kind="VALIDATION_IMPORT",chat=parent_chat,
        status="PASS" if numeric.get("exit_code")==0 and numeric_counts.get("FAIL")==0 else "FAIL",
        numerical_audit_checks=numeric_counts,evidence=evidence(numeric_path,root/"checks/build-and-numeric-audit.json"),
        adoption="Historical C32/C128 arithmetic audit only; no C64 metric inferred"))
    fact_path = root/"config-fact-audit/facts-returns-01/report.json"
    fact = read(fact_path)
    counters = collections.Counter()
    for window in fact["captured_repeat_returns"]["windows"]:
        counters.update(window["counters"])
    rows.append(event("CORRECTION/factual-return-quality", "config-fact-audit/facts-returns-01",kind="CORRECTION",chat=parent_chat,
        corrects_record_ids=["IMPORT/cache02"], started_at=fact.get("at_utc",NM),ended_at=fact.get("at_utc",NM),
        requests=counters["actual_repeat_captured"], hit_denominator=dict(REPEAT=counters["actual_repeat_captured"], HIT_L3=counters["complete_l3_hit_repeat"]),
        correctness=dict(mock_performance="SEPARATE_FIXED_MOCK_EVIDENCE",config_factual_answer=fact["status"],
            actual_repeat_factual_failures=counters["ANSWER_NOT_FACTUAL"], l3_hit_factual_failures=counters["l3_hit_repeat_ANSWER_NOT_FACTUAL"],
            cache_match="UNKNOWN_NO_NATIVE_POINT_ID_BINDING",real_generation_model="NOT_RUN"),
        status=fact["status"], adoption="FACTUAL_ACCEPTANCE_FAIL; NOT_CACHE_MISMATCH_RATE; no expected_answer_id retrofit",
        evidence=evidence(fact_path,fact_path.parent/"DELIVERY.json"),
        changes=["Append factual failure correction; preserve original UNKNOWN observations and old source reports unchanged."],
        distinction="5289 captured cache02 REPEAT and 290 HIT/L3 are observed factual-answer failures, not a cache mismatch denominator or rate. S1–S4 config facts are now evidenced; do not pretend this directly audited every diagnostic or C64 return."))
    return rows


def authorization(root):
    path = root/"handoff-c64/AUTHORIZATION.json"
    full = read(path)["full"]
    text = full["authorization_text"]
    text_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
    if full.get("role") != "human_user" or text_hash != AUTH_TEXT_SHA:
        raise RuntimeError("original human authorization identity/text changed; reverify through the source chat")
    original_path=path.parent/"authorization-original-message.txt"
    instruction_path=path.parent/"authorization-full-instruction.txt"
    wrapper_sha=hashlib.sha256(full["exact_message_text"].encode("utf-8")).hexdigest()
    if sha(original_path)!=wrapper_sha or sha(instruction_path)!=text_hash:
        raise RuntimeError("saved original message/full instruction bytes differ from the captured human message")
    return full, dict(path=str(path),file_sha256=sha(path),authorization_text_sha256=text_hash,
        host=full["host"],thread_id=full["thread_id"],turn_id=full["turn_id"],message_id=full["message_id"],
        item_index_at_capture=full["item_index"],role="human_user",read_tool=full["read_tool"],
        original_message_file=str(original_path),original_message_sha256=wrapper_sha,
        full_instruction_file=str(instruction_path),full_instruction_file_sha256=sha(instruction_path))


def charter(auth, revision, baseline, raw_authorization):
    return "\n".join(["# C64任务宪章", "", "最终目标：同一完整候选版本，在64并发相对同环境同负载固定基线，TTFT P99降低≥40%、全请求平均TPOT降低≥30%；通过约定质量检查后整条任务才能完成。3小时仅checkpoint。", "",
        "## 原人类授权", "", "```json", json.dumps(auth,ensure_ascii=False,indent=2), "```", "",
        "后继必须用原聊天/turn/message核验human原文和文本SHA，先检查后续停止/变更指令；文件副本不是对后续新指令的替代。", "",
        "## 固定基线与测量", "", "A必须沿用既有baseline.exe的四Mock后端RR直连代理，不能用gateway cacheOFF替代。", "```json",json.dumps(baseline,ensure_ascii=False,indent=2),"```", "",
        "C64基线必须新实测，绝不从C32/C128插值。保持两快两慢、完整输入/输出工作量、预热排除、60秒dispatch与既有TPOT口径。P99/P95/P55由原始成功请求nearest-rank重算，不平均窗口分位数；TPOT含回放零值，同时报回源均值和RPS。", "",
        "最终至少预声明8对同批A/B窗口（顺序受控、全保留）；窗口是重复单位。使用95%窗口配对百分比改善Student-t区间、df=pair_count-1，在看结果前冻结具体实现、执行顺序和停止判据；不能把请求当重复。合并成绩须同时达40/30，且两项配对CI下界达到目标；区间跨目标不算稳定，不选择有利窗口。累计收益仅从可比基线与当前数据重算，百分比禁止相加，跨批次只能描述。", "",
        "## 质量和边界", "", "保持0.92/0.08及完整请求约束。不删Mock节点标记、回显原题等内容合并不同答案，不修改冻结输出/labels/分母，不补expected_answer_id追认正确命中。修改缓存接受逻辑必须有独立正负样本。Mock性能、配置事实答案质量、缓存匹配正确性、真实模型性能分别验收。已测5289 REPEAT/290 HIT-L3事实质量FAIL，不是错配率；缓存来源匹配仍UNKNOWN。", "",
        "## 自动唯一后继及双向接管", "", "每轮须含实质实现/实验/排除方案的验证。封存所有历史后，当前唯一owner查询正确本地项目/源码并只create_thread一次；异步结果未知时不能重试create。初始消息含本原授权全文、绝对交接路径、SHA、全部历史摘要和下一轮具体任务。", "",
        "后继先核原human授权、STATE/HISTORY哈希、代码和运行状态，写ACK；前任核对唯一真实successor及ACK后写反向确认并原子移交owner，前任停止写代码/发压，然后可结束，无需等后继整轮。禁止双owner、并行发压、新worktree、切branch或换模型；原chat不归档/删除。元数据/创建操作由root执行，脚本不创建聊天。", "",
        "工具或权限阻断保存交接包并报告BLOCKED，不能伪称已交接或任务完成。用户后续停止/变更优先，不得换chat绕平台预算/权限。最终正式验收通过才停止创建后继。", "",
        "## 新目标修订记录", "", "```json",json.dumps(revision,ensure_ascii=False,indent=2),"```", "",
        "## 原始授权全文", "", raw_authorization, ""])


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",type=Path,default=ROOT)
    parser.add_argument("--selftest",action="store_true")
    args=parser.parse_args()
    if args.selftest:
        print(json.dumps(file_only_selftest(args.root.resolve()),ensure_ascii=False));return
    root=args.root.resolve(); directory=root/"handoff-c64"
    targets=[directory/n for n in ["CHARTER.md","STATE.json","HISTORY.jsonl","HISTORY.md","BEST.md","bootstrap-receipt.json"]]
    if any(p.exists() for p in targets) or (directory/"rounds/C64-R001").exists():
        raise FileExistsError("ledger already initialized; append corrections/events, never overwrite or rebootstrap")
    if sha(root/"handoff-c64/bootstrap_handoff.py") != V1_SHA: raise RuntimeError("original bootstrap v1 changed")
    full,auth=authorization(root)
    revision_path=root/"target-revision-c64-v1.json"
    revision=read(revision_path)
    if sha(revision_path)!=REVISION_SHA or revision.get("goal",{}).get("concurrency")!=64 or revision["goal"].get("ttft_p99_reduction_min_percent")!=40 or revision["goal"].get("mean_tpot_reduction_min_percent")!=30:
        raise RuntimeError("C64 target revision missing")
    closure=ready_gate(root)  # No affinity03 content is read before this gate.
    source_seal=read(root/"source-seal/receipt.json")
    source_audit=read(root/"checks/build-and-numeric-audit.json")
    if sha(root/"bin/gateway.exe")!=CANDIDATE_SHA or sha(root/"source-seal/receipt.json")!=source_audit["source_seal_sha256"]:
        raise RuntimeError("candidate/source binding changed; trace new build instead of reusing old scores")
    parent_chat={"host":full["host"],"thread_id":full["thread_id"],"title":full["thread_title"]}
    legacy=read(root.parent/"routecache-rigorous-vector16-20261115-01/manifest.json")
    baseline_path=next(p for p in legacy["artifacts"] if Path(p).name=="baseline.exe")
    baseline=dict(binary=baseline_path,sha256=legacy["artifacts"][baseline_path],implementation="existing four-backend RR direct proxy",
        source=revision["baseline"]["source"],source_sha256=revision["baseline"]["source_sha256"],
        source_binding_manifest=revision["baseline"]["source_binding_manifest"],source_binding_manifest_sha256=revision["baseline"]["source_binding_manifest_sha256"],
        concurrency=64,measurement=NM,p99_ms=NM,tpot_all=NM,tpot_origin=NM,substitute_gateway_cache_off_allowed=False)
    if sha(baseline_path)!=baseline["sha256"]:
        raise RuntimeError("fixed direct baseline binary changed")
    if sha(baseline["source"])!=baseline["source_sha256"] or sha(baseline["source_binding_manifest"])!=baseline["source_binding_manifest_sha256"]:
        raise RuntimeError("direct baseline source/build binding changed")
    current=dict(binary=str(root/"bin/gateway.exe"),binary_sha256=CANDIDATE_SHA,
        source_receipt=str(root/"source-seal/receipt.json"),source_receipt_sha256=sha(root/"source-seal/receipt.json"),
        tracked_patch=str(root/"source-seal/tracked-wip.patch"),tracked_patch_sha256=source_seal["tracked_patch_sha256"],
        git_head=source_seal["git_head"],uncommitted_wip_preserved=True,deployment="NOT_DEPLOYED",
        identity_scope="ENGINEERING_SOURCE_BINARY_ANCHOR_ONLY",complete_c64_candidate_id=NM,
        c64_config_sha256=NM,c64_runtime_sha256=NM,c64_affinity_sha256=NM,c64_protocol_sha256=NM,
        config_selection="C64_NOT_MEASURED",anchor={"threads":16,"slots":16,"optimality":"NOT_PROVEN"},
        flags={"coalesce_profiles":False,"canonical_rerank_order":False},new_flags_on_benefit=NM,
        config_hashes={name:read(root.parent/"rc4030-perf"/name/"manifest.json").get("config_sha256",{}) for name in ["cache02","cpu01","slots01","diag01"]})
    rows=import_all(root,parent_chat)
    rows.append(event("TARGET/C64-v1","target-revision-c64-v1.json",kind="TARGET_REVISION",chat=parent_chat,status="ACTIVE_TARGET_C64",
        adoption="OLD_C32_C128_TARGETS_RETAINED_HISTORY_ONLY",evidence=evidence(revision_path),changes=[revision]))
    parent_start,parent_start_source=parent_start_evidence(root)
    parent_end=datetime.now(timezone.utc).isoformat()
    rows.append(event("CLOSEOUT/PRE-C64","PRE-C64-current-parent-closeout",kind="PRE_C64_CLOSEOUT",chat=parent_chat,
        started_at=parent_start,ended_at=parent_end,elapsed_seconds=parent_wall(parent_start,parent_end),time_measurement_scope=parent_start_source,
        starting_version=legacy["arms"][0].get("gateway_binary",NM),candidate_version=current,status="FROZEN_FOR_HANDOFF",
        changes=["Engineering changes preserved; old campaign/infra failures retained; factual failure correction appended; C64 has not started."],
        adoption="ENGINEERING_CANDIDATE_ONLY_NO_C64_PERFORMANCE_ADOPTION",control=baseline,
        correctness={"mock_performance":"HISTORICAL_ONLY","config_factual_answer":"FAIL_FACTUAL_ANSWER_QUALITY","cache_match":"UNKNOWN_NO_NATIVE_POINT_ID_BINDING","real_generation_model":"NOT_RUN"},
        evidence=evidence(root/"source-seal/receipt.json",root/"checks/build-and-numeric-audit.json",revision_path,root/"handoff-c64/predecessor-turn-metadata.json",root/"contract-freeze-v1.json")))
    plan=event("PLAN/C64-R001","c64-r001",kind="ROUND_PLAN",round_id="C64-R001",chat="UNIQUE_SUCCESSOR_NOT_CREATED",status="NOT_STARTED",
        starting_version=current,candidate_version=current,control=baseline,adoption="NOT_STARTED_NOT_AN_EXPERIMENTAL_ROUND_YET",
        changes=["Establish real C64 A=baseline.exe/B=current gateway under one frozen protocol; then choose one evidence-supported variable."],
        evidence=evidence(revision_path,root/"source-seal/receipt.json"))
    rows=seal(rows+[plan])
    timing=time_accounting(root,rows,parent_start,parent_end)
    state=dict(schema="routecache-c64-state-v1",task_status="ACTIVE_AWAITING_HANDOFF",task_complete=False,current_round="PRE-C64",next_round="C64-R001",
        completed_c64_rounds=0,phase="FROZEN_FOR_HANDOFF",owner_chat=parent_chat,runtime=None,runtime_closure=closure,
        authorization=auth,target_revision={"path":str(revision_path),"sha256":sha(revision_path)},source_state=current,adopted_version=current,
        c64_baseline=baseline,c64_metrics=metric_template(),c64_cumulative_improvement=NM,c64_best=NM,c64_remaining_gap=NM,
        cumulative_time=timing,
        next_steps=["Root creates exactly one successor after project/cwd check and carries original human authorization.","Successor verifies original human message, ledger/source/runtime; sends ACK; parent confirms and transfers sole owner.","Freeze a new short-path c64-r001 protocol; measure existing baseline.exe and same 3a05 gateway at C64 before one-variable testing."],
        blockers=["C64 baseline and scores NOT_MEASURED","Observed factual-answer quality FAIL; separate correctness gate cannot be relabeled UNKNOWN or cache mismatch.","No stable C64 winner; 16/16 is anchor; new flags ON benefit NOT_MEASURED"],
        handoff={"successor_thread_id":None,"create_operation_status":"NOT_CREATED","handoff_complete":False,"bidirectional_ack_required":True,
                 "authorization_reverification_required":True,"no_budget_evasion":True,"original_chat_archive_or_delete_allowed":False},
        history_last_sha256=rows[-1]["record_sha256"],last_updated_unix=time.time())
    best="\n".join(["# 当前采用版本与C64最佳", "", "当前真正保留的是3a05工程候选，未部署、未在C64验证；不是已通过性能/质量验收的最优版本。", "", "```json",json.dumps(current,ensure_ascii=False,indent=2),"```", "",
        "3a05只是源码/二进制工程anchor，不是完整C64 candidate ID。64并发配置、runtime、affinity、protocol的SHA尚未freeze，因此完整C64候选身份NOT_MEASURED；不能仅凭bin hash代表完整版本。", "",
        "C64 P99最佳：NOT_MEASURED；C64 TPOT最佳：NOT_MEASURED；是否同一版本：NOT_MEASURED；累计改善与两项目标剩余差距：NOT_MEASURED。禁止拼接版本最佳或累计相加历史百分比。", "",
        "仍生效：保留source-seal中的原始WIP及本轮M8正确性/计算复用观测、M11发送前裁决与旧attempt释放、M4反馈时间戳/本地计数交接、M7聚合TTL、M3生命周期测试、M0/M12显式开关映射。配置依据是完整seal/patch/config hashes，不能只看git HEAD。", "",
        "撤销/覆盖：没有证据证明线程或槽位筛选胜者被正式采用；16/16只保留anchor。CPU绑核修复是实验工具变化，不自动更改网关部署默认。两个新flag均false，ON收益NOT_MEASURED。其他未记录撤销内容UNKNOWN，不猜测。", "",
        "当前质量：5289 REPEAT实际返回含290 HIT/L3均不满足配置事实答案质量，状态FAIL_FACTUAL_ANSWER_QUALITY；不是错配率。缓存来源匹配UNKNOWN_NO_NATIVE_POINT_ID_BINDING，真实生成模型NOT_RUN。", "",
        "恢复：保留原checkout全部未提交WIP；核source-seal/receipt.json与tracked-wip.patch、untracked副本、当前binary SHA/config hashes。不要reset/clean/覆盖；hash改变必须追查新build并隔离旧成绩。", ""])
    history=render_history(rows)
    charter_text=charter(auth,revision,baseline,full["authorization_text"])
    entry="\n".join(["# C64-R001计划交接（尚未开始）", "", f"唯一当前owner：{parent_chat['thread_id']}；唯一successor尚未创建，未获得接管确认前不发压。", "", "## 必核路径与hash", "", "```json",json.dumps({"authorization":auth,"candidate":current,"baseline":baseline},ensure_ascii=False,indent=2),"```", "",
        f"台账绝对路径：{directory/'CHARTER.md'}；{directory/'STATE.json'}；{directory/'HISTORY.jsonl'}；{directory/'HISTORY.md'}；{directory/'BEST.md'}。", "",
        "先核原human消息和最新停止/变更、全部历史hash、现有源码/版本、无全局锁/端口空闲。读全部HISTORY，不只读最近轮。发ACK给前任，前任反向确认和owner移交后才执行；不新worktree、不切branch/model、不归档删除原chat、不换chat规避budget。", "",
        "下一轮：新短路径rc4030-perf/c64-r001，冻结C64新协议，既有baseline.exe四Mock RR直连代理对3a05当前网关。完整输入/输出/预热/60秒口径固定，flags状态显式。先实测C64当前差距，再选一个变量；两个flag须独立OFF/ON，不能继承C32/C128单窗排名。安全阈值0.92/0.08、完整请求约束及独立正负正确性样本保持。", "",
        "验收：同一完整版本两项40/30、至少8对预声明同批窗口、原始NR+窗口级CI、质量检查全通过；区间跨目标继续推进。3小时checkpoint，未达标轮末封存自动交给唯一后继。", "",
        "## 全部累计历史摘要", "",history,"", "## 原human授权全文（后继须回源核验）", "",full["authorization_text"], ""])
    # Recheck ownership gate immediately before the one-time file publication.
    ready_gate(root)
    (directory/"rounds/C64-R001").mkdir(parents=True,exist_ok=False)
    (directory/"rounds/PRE-C64").mkdir(parents=True,exist_ok=False)
    content={"CHARTER.md":charter_text,"STATE.json":json.dumps(state,ensure_ascii=False,indent=2)+"\n",
             "HISTORY.jsonl":"".join(canonical(r)+"\n" for r in rows),"HISTORY.md":history,"BEST.md":best,
             "rounds/C64-R001/entry-handoff.md":entry,"rounds/C64-R001/plan.json":json.dumps(plan,ensure_ascii=False,indent=2)+"\n",
             "rounds/PRE-C64/handoff.md":entry.replace("# C64-R001计划交接（尚未开始）","# PRE-C64本父聊天收口交接",1)}
    for name,text in content.items():
        with (directory/name).open("x",encoding="utf-8") as stream:stream.write(text)
    receipt=dict(status="BOOTSTRAPPED_FROZEN_NOT_HANDED_OFF",created_unix=time.time(),owner=parent_chat,runtime=None,
        authorization=auth,records=len(rows),c64_rounds_completed=0,objective_complete=False,
        bootstrap_version=2,bootstrap_script_sha256=sha(__file__),original_v1_script_sha256=V1_SHA,
        files={name:sha(directory/name) for name in content},runtime_closure=closure)
    with (directory/"bootstrap-receipt.json").open("x",encoding="utf-8") as stream:json.dump(receipt,stream,ensure_ascii=False,indent=2)
    print(json.dumps({"status":receipt["status"],"records":len(rows),"directory":str(directory)},ensure_ascii=False))


if __name__=="__main__":main()
