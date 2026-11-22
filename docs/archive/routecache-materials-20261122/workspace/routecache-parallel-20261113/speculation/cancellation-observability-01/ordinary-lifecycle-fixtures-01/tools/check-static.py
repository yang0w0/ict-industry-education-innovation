"""Read-only source checks; --write-report writes the pre-seal static receipt.

Never imports/executes run_once.py, Go, the fixture, or a product module.
Go lexical checks are not parsing, compilation, type checking, or execution.
"""
import ast
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
CHECKS = {}


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def check(name, condition):
    if not condition:
        raise RuntimeError("STATIC_CHECK_FAILED: " + name)
    CHECKS[name] = True


def lexical_go(source):
    output, index, state = [], 0, "code"
    while index < len(source):
        ch, pair = source[index], source[index:index+2]
        if state == "line":
            if ch == "\n":
                state = "code"
            output.append("\n" if ch == "\n" else " ")
            index += 1
        elif state == "block":
            if pair == "*/":
                output.extend("  "); index += 2; state = "code"
            else:
                output.append("\n" if ch == "\n" else " "); index += 1
        elif state in ('"', "'", "`"):
            if ch == "\\" and state != "`":
                output.extend("  "); index += 2
                continue
            if ch == state:
                state = "code"
            output.append("\n" if ch == "\n" else " "); index += 1
        elif pair in ("//", "/*"):
            state = "line" if pair == "//" else "block"
            output.extend("  "); index += 2
        elif ch in ('"', "'", "`"):
            state = ch; output.append(" "); index += 1
        else:
            output.append(ch); index += 1
    check("Go_literal_comment_terminated", state in ("code", "line"))
    clean, stack = "".join(output), []
    for ch in clean:
        if ch in "([{":
            stack.append(ch)
        elif ch in ")]}":
            check("Go_delimiter_nesting", bool(stack) and stack.pop() == {")": "(", "]": "[", "}": "{"}[ch])
    check("Go_delimiters_closed", not stack)
    return clean


def main():
    b = load(ROOT / "BINDING.json")
    c = load(ROOT / "COMMAND.json")
    cfg = load(ROOT / "CONFIG.json")
    draft = load(ROOT / "P06-REQUEST-UNSIGNED.json")
    code = (ROOT / "tools/run_once.py").read_text(encoding="utf-8-sig")
    tree = ast.parse(code)
    ast.parse(Path(__file__).read_text(encoding="utf-8-sig"))
    check("Python_AST_only_both_tools", True)
    definitions = {n.name: n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
    assignments = {n.targets[0].id: n.value for n in tree.body if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)}
    ordinary = ast.literal_eval(assignments["ORD_TESTS"])
    backend = ast.literal_eval(assignments["M3_TESTS"])
    expected = ["test", "-mod=readonly", "-p", "1", "-parallel", "1", "-count=1", "-timeout=120s", "-json", "./internal/backend", "./internal/api", "-run", "^(" + "|".join(ordinary + backend) + ")$"]
    check("one_command_9_package_bound_roots", b["Go_command_args"] == c["args"] == draft["command"] == expected and len(ordinary) == 3 and len(backend) == 6)
    check("resource_fields_match", b["resource_limits"] == draft["resource_limits"])
    check("unsigned_request_cannot_authorize", draft["state"] == "UNSIGNED_DRAFT_NOT_AUTHORIZED" and not draft["allow_go"] and not draft["both_leads_static_review_accepted"] and draft["ticket_id"] is None and draft["lease"] is None and b["new_P06_ticket"] is None)
    check("one_CreateProcess_call", sum(isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "CreateProcess" for n in ast.walk(tree)) == 1)
    main_code = ast.get_source_segment(code, definitions["main"])
    run_code = ast.get_source_segment(code, definitions["run_exact_go"])
    check("case_checks_complete_scoped_to_main", all("case_checks_complete" not in ast.get_source_segment(code, n) for key, n in definitions.items() if key != "main"))
    check("runner_gate_and_cleanup_structure", all(s in main_code for s in ["runner_sha256", "command_sha256", "config_sha256", "python_version", "fixture_manifest_sha256", "static_review_receipts", "return_growth_guard", "FAIL_OR_INVALID_NO_RETRY"]) and run_code.index("AssignProcessToJobObject") < run_code.index("ResumeThread") and all(s in run_code for s in ["TerminateProcess(process", "explicit_root_handle_exited", "owned_job_pids_on_return", "containment_cleanup_errors", "immediately_before_resume_processes"]))
    check("limits_proposed_not_observed", b["CPU_memory_hard_limits"]["runtime_applied_or_readback_observed"] is False and "Proposed" in b["resource_limit_meaning"])
    check("configuration_disables_unjoined_workers", all(value is False for value in cfg["explicit_overrides"].values()))
    sources = {p.name: p.read_text(encoding="utf-8-sig") for p in (ROOT / "overlay").glob("*.go")}
    check("two_overlay_files", len(sources) == 2)
    for name, source in sources.items():
        clean = lexical_go(source)
        imports = re.search(r"import\s*\((.*?)\)", source, re.S).group(1)
        for alias, path in re.findall(r'(?:([\w.]+)\s+)?"([^"]+)"', imports):
            alias = alias or path.rsplit("/", 1)[-1]
            if alias not in ("_", "."):
                check("import_referenced_" + name + "_" + alias, re.search(r"\b" + re.escape(alias) + r"\s*\.", clean) is not None)
        check("Go_lexical_balance_" + name, True)
    source = sources["ordinary_lifecycle_fixture_test.go"]
    event = source.split("func (b *ordBinding) event(", 1)[1].split("func (b *ordBinding) startObserver", 1)[0]
    consumer = source.split("func (b *ordBinding) processEvent(", 1)[1].split("func (b *ordBinding) beforeRead", 1)[0]
    check("Event_no_observer_lock_log_IO_wait", not re.search(r"\.Lock\(|\.Wait\(|\.rec\.(?!origin\b)|\.startTask\(|os\.|time\.Sleep", event))
    check("Event_entry_before_getters", event.index("captureReleaseEntry") < event.index("LiveWorkSnapshot"))
    check("Event_nonblocking_bounded_queue", "default: b.observerInvalid(1)" in event and "make(chan ordCapturedEvent, 128)" in source)
    check("consumer_no_late_improved_state_getters", not re.search(r"LiveWorkSnapshot\(|Outstanding\(|\.Snapshot\(|\.Committed\(|RequiredTokens\(|ReservedSnapshot\(|ordClosed\(", consumer))
    check("three_fixture_roots_exist", all(re.search(r"func\s+" + name + r"\(t \*testing.T\)", source) for name in ordinary))
    cases = load(ROOT / "fixtures/CASES.json")
    for name, info in cases["files"].items():
        path = ROOT / "fixtures" / name
        check("raw_" + name, path.stat().st_size == info["bytes"] and sha(path) == info["sha256"])
    raw = lambda name: (ROOT / "fixtures" / name).read_bytes()
    check("ORD01_exact_142_bytes", b"".join(raw(n) for n in cases["ORD-01"]["source_parts"]) == raw("ord01-source.sse") == raw("ord01-wire.sse") and len(raw("ord01-wire.sse")) == 142)
    check("ORD02_fault_prefix_status", raw("ord02-accepted-wire.bin") == b"d" and cases["ORD-02"]["fault"]["n"] == 1 and cases["ORD-02"]["expected_wire_status"] == 200 and cases["ORD-02"]["expected_log_status"] == 499)
    archive, map_path = Path(b["candidate_archive_path"]), Path(b["candidate_manifest_path"])
    entries = {x["path"]: x for x in load(map_path)["files"]}
    hooks = load(ROOT / "SOURCE-HOOK-BINDING.json")
    check("sealed_archive_map_SHA", sha(archive) == b["candidate_archive_sha256"] == hooks["candidate_zip_sha256"] and sha(map_path) == b["candidate_manifest_sha256"] == hooks["source_map_sha256"])
    with zipfile.ZipFile(archive) as package:
        check("892_map_members_894_with_overlays", len(package.namelist()) == len(entries) == 892 and set(package.namelist()) == set(entries) and not set(b["overlays"]) & set(entries))
        for name, info in hooks["files"].items():
            data = package.read(name)
            check("sealed_source_" + name, hashlib.sha256(data).hexdigest() == info["sha256"] == entries[name]["sha256"] and len(data) == info["bytes"] == entries[name]["bytes"])
        tests = "\n".join(package.read(n).decode("utf-8-sig") for n in hooks["files"] if n.startswith("internal/backend/") and n.endswith("_test.go"))
        check("six_M3_roots_exist", all(re.search(r"func\s+" + name + r"\(", tests) for name in backend))
        check("Queue_false_no_worker_source", "if cfg.Enabled {\n\t\tgo q.loop()\n\t}" in package.read("internal/routing/queue.go").decode("utf-8-sig"))
    check("module_seed_manifest_SHA_only", sha(b["module_seed_manifest_path"]) == b["module_seed_manifest_sha256"])
    for path in ["PLATFORM-STATIC.json", "RESOURCE-OBSERVATION.json"]:
        load(ROOT / path)
    files = ["tools/run_once.py", "tools/check_static.py", "overlay/ordinary_lifecycle_fixture_test.go", "overlay/ordinary_lifecycle_fixture_support_test.go", "BINDING.json", "COMMAND.json", "CONFIG.json"]
    report = {"status": "STATIC_CHECKS_PASS_NOT_COMPILED_NOT_RUN", "created_utc": datetime.now(timezone.utc).isoformat(), "checks": CHECKS, "check_count": len(CHECKS), "code_and_binding_sha256": {name: sha(ROOT / name) for name in files}, "Go_parser_compiler_gofmt_invoked": False, "runner_imported_or_executed": False, "fixture_executed": False, "Go_native_services_C32_executed": False, "runtime_limits_applied_or_measured": False, "limitations": ["Go lexical checks do not establish syntax/type correctness or runtime behavior.", "M3 roots exist statically; no pass result claimed.", "Module seed individual files deferred to signed P06 preflight.", "Hard limits and guards not applied or observed."]}
    if len(sys.argv) == 2 and (sys.argv[1] == "--write-report" or re.fullmatch(r"--write-report=STATIC-VALIDATION-[0-9]+\.json", sys.argv[1])):
        target = ROOT / (sys.argv[1].split("=", 1)[1] if "=" in sys.argv[1] else "STATIC-VALIDATION.json")
        if target.exists():
            raise RuntimeError("Existing static report is immutable; use a new package revision")
        target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    elif sys.argv[1:]:
        raise RuntimeError("Only optional --write-report[=STATIC-VALIDATION-N.json] is supported")
    print(json.dumps({"status": report["status"], "checks": len(CHECKS), "runner_sha256": sha(ROOT / "tools/run_once.py")}))


if __name__ == "__main__":
    main()
