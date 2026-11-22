"""Synthetic JSON/file fixtures only. Never runs the execution controller."""
import copy
import hashlib
import json
from pathlib import Path
from ticket_preflight import GateError, validate_gate

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "gate-validation"
OUT.mkdir(exist_ok=True)
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
def write(p, x):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(x, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")


def fixture(name):
    project = OUT / "fixtures" / name
    root = project / "answer" / "replay-guard-v12-02"
    root.mkdir(parents=True, exist_ok=True)
    (root / "delivery").mkdir(exist_ok=True)
    for n in ("source.zip", "FILES-SHA256.json", "PATCH-MANIFEST.json"):
        (root / "delivery" / n).write_bytes(("SYNTHETIC ONLY " + n).encode())
    (root / "execute_ticket.py").write_text("# SYNTHETIC DATA, NEVER EXECUTE\n", encoding="utf-8")
    (root / "ticket_preflight.py").write_bytes((ROOT / "ticket_preflight.py").read_bytes())
    (root / "WINDOW-REQUEST-02.md").write_text("Synthetic binding fixture, no authorization.\n", encoding="utf-8")
    receipt = {"metadata_sha256": {"ticket_preflight.py": sha(root / "ticket_preflight.py")}}
    write(root / "CANDIDATE-RECEIPT.json", receipt)
    foreign, own = project / "routing" / "performance-window.json", root.parent / "performance-window.json"
    owner, run = "synthetic-owner", "answer-replay-guard-v12-02"
    write(foreign, {"state": "RELEASED"})
    write(own, {"state": "GRANTED", "owner_thread": owner, "run_id": run})
    request = {"state": "REQUEST_ONLY_NOT_AUTHORIZATION", "run_id": run, "recipient": owner, "owner_thread": owner,
        "root": str(root), "workdir": str(root / "source"), "out": str(root / "window-01"), "files": 891,
        "parent_source_zip_sha256": "a"*64, "source_zip_sha256": sha(root / "delivery/source.zip"),
        "source_map_sha256": sha(root / "delivery/FILES-SHA256.json"), "patch_manifest_sha256": sha(root / "delivery/PATCH-MANIFEST.json"),
        "candidate_receipt_sha256": sha(root / "CANDIDATE-RECEIPT.json"), "request": str(root / "WINDOW-REQUEST-02.md"),
        "request_sha256": sha(root / "WINDOW-REQUEST-02.md"), "executor_sha256": sha(root / "execute_ticket.py"),
        "gate_helper_sha256": sha(root / "ticket_preflight.py"), "toolchain_sha256": {"synthetic": "b"*64},
        "commands": [["NEVER_EXECUTE_SYNTHETIC"]], "gofmt_relative_files": ["synthetic.go"], "execution_env": {},
        "max_seconds": 300, "max_cores": 2, "peak_tree_rss_mib": 1536, "max_disk_increment_mib": 1536,
        "max_log_mib": 16, "allowed_network": "none for this synthetic fixture",
        "lease_inventory": {"required_paths": [str(foreign), str(own)], "optional_own_paths": [str(root / "performance-window.json")]}}
    write(root / "GO-REQUEST-02.json", request)
    stage = project / "cache-lead" / "CACHE-STAGE-PACKAGE-03.json"
    package = {"candidate_source_sha256": request["source_zip_sha256"], "candidate_map_sha256": request["source_map_sha256"],
        "candidate_receipt": str(root / "CANDIDATE-RECEIPT.json"), "candidate_receipt_sha256": request["candidate_receipt_sha256"],
        "candidate_files": 891, "member_single_writer": owner, "required_decision": {
            "structured_request": str(root / "GO-REQUEST-02.json"), "structured_request_sha256": sha(root / "GO-REQUEST-02.json"),
            "window_request": request["request"], "window_request_sha256": request["request_sha256"], "executor_sha256": request["executor_sha256"]}}
    write(stage, package)
    ticket = copy.deepcopy(request)
    ticket.update(state="GRANTED", stage_package_path=str(stage), stage_package_sha256=sha(stage),
                  peer_states={str(foreign): "RELEASED"}, own_lease_paths=[str(own)], synthetic_fixture_only=True)
    return dict(root=root, project=project, request=request, ticket=ticket, package=package, stage=stage, foreign=foreign, own=own)


def stage_change(c, field, value):
    c["package"][field] = value
    write(c["stage"], c["package"])
    c["ticket"]["stage_package_sha256"] = sha(c["stage"])


def request_change(c, field, value):
    c["request"][field] = value
    write(c["root"] / "GO-REQUEST-02.json", c["request"])
    c["package"]["required_decision"]["structured_request_sha256"] = sha(c["root"] / "GO-REQUEST-02.json")
    stage_change(c, "required_decision", c["package"]["required_decision"])


def external_only(c):
    write(c["own"], {"state": "RELEASED"})
    c["ticket"]["own_lease_paths"] = []
    c["ticket"]["peer_states"][str(c["own"])] = "RELEASED"


def omit_active(c):
    write(c["foreign"], {"state": "ACTIVE"})
    c["ticket"]["peer_states"] = {}


def wrong_request_sha(c):
    c["package"]["required_decision"]["structured_request_sha256"] = "0"*64
    stage_change(c, "required_decision", c["package"]["required_decision"])


cases = [
    ("correct_signed_stage_and_own_grant", None, None),
    ("all_external_released", external_only, None),
    ("old_parent_stage", lambda c: stage_change(c, "candidate_source_sha256", "a"*64), "stage candidate source mismatch"),
    ("different_stage_map", lambda c: stage_change(c, "candidate_map_sha256", "0"*64), "stage candidate map mismatch"),
    ("different_stage_receipt", lambda c: stage_change(c, "candidate_receipt_sha256", "0"*64), "stage receipt mismatch"),
    ("wrong_stage_sha", lambda c: c["ticket"].update(stage_package_sha256="0"*64), "stage package SHA mismatch"),
    ("stage_outside_cache_lead", lambda c: c["ticket"].update(stage_package_path=str(c["root"] / "stage.json")), "stage package must be independent"),
    ("different_request_source", lambda c: request_change(c, "source_zip_sha256", "0"*64), "request/ticket mismatch: source_zip_sha256"),
    ("different_request_commands", lambda c: request_change(c, "commands", [["DIFFERENT"]]), "request/ticket mismatch: commands"),
    ("different_request_hash", wrong_request_sha, "stage request SHA mismatch"),
    ("different_runner_bytes", lambda c: (c["root"] / "execute_ticket.py").write_text("changed\n", encoding="utf-8"), "runner SHA mismatch"),
    ("different_stage_runner", lambda c: (c["package"]["required_decision"].update(executor_sha256="0"*64), stage_change(c, "required_decision", c["package"]["required_decision"])), "stage runner mismatch"),
    ("different_helper_bytes", lambda c: (c["root"] / "ticket_preflight.py").write_text("changed\n", encoding="utf-8"), "gate helper SHA mismatch"),
    ("active_external_peer", lambda c: write(c["foreign"], {"state": "ACTIVE"}), "external peer is active"),
    ("omitted_active_peer", omit_active, "lease inventory omitted"),
    ("active_expectation_cannot_authorize", lambda c: c["ticket"]["peer_states"].update({str(c["foreign"]): "ACTIVE"}), "external peer expectation must be RELEASED"),
    ("own_wrong_owner", lambda c: write(c["own"], {"state": "GRANTED", "owner_thread": "other", "run_id": c["ticket"]["run_id"]}), "own lease owner mismatch"),
    ("own_old_run", lambda c: write(c["own"], {"state": "GRANTED", "owner_thread": c["ticket"]["owner_thread"], "run_id": "answer-replay-guard-v12-01"}), "own lease run mismatch"),
    ("own_grant_not_external_released", lambda c: (c["ticket"].update(own_lease_paths=[]), c["ticket"]["peer_states"].update({str(c["own"]): "RELEASED"})), "external peer is active"),
    ("unrelated_extra_peer", lambda c: c["ticket"]["peer_states"].update({str(c["project"] / "unrelated.json"): "RELEASED"}), "lease inventory omitted or extra"),
]
results, log = [], []
for name, mutate, expected in cases:
    c = fixture(name)
    if mutate:
        mutate(c)
    write(c["project"] / "SYNTHETIC-TICKET-NEVER-EXECUTE.json", c["ticket"])
    error, audit = None, None
    try:
        audit = validate_gate(c["ticket"], c["root"], c["project"])
    except (GateError, KeyError) as caught:
        error = str(caught)
    passed = error is None if expected is None else error is not None and expected in error
    results.append({"case": name, "pass": passed, "expected_error": expected, "observed_error": error, "audit": audit})
    line = ("PASS " if passed else "FAIL ") + name + (": " + error if error else "")
    print(line)
    log.append(line)
write(OUT / "RESULT.json", {"kind": "SYNTHETIC_PURE_PYTHON_BINDING_TESTS_NOT_AUTHORIZATION", "total": len(results),
    "passed": sum(x["pass"] for x in results), "failed": sum(not x["pass"] for x in results),
    "go_calls": 0, "gofmt_calls": 0, "process_launches_by_test": 0, "network_calls": 0,
    "helper_sha256": sha(ROOT / "ticket_preflight.py"), "script_sha256": sha(Path(__file__)), "cases": results})
(OUT / "validation.stdout.log").write_text("\n".join(log)+"\n", encoding="utf-8")
raise SystemExit(0 if all(x["pass"] for x in results) else 1)
