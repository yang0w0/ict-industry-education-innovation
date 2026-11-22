"""Read-only binding/lease checks. No process launch, network or authorization."""
import hashlib
import json
import os
from pathlib import Path


class GateError(ValueError):
    pass


def require(ok, message):
    if not ok:
        raise GateError(message)


def canonical(path):
    p = Path(path)
    require(p.is_absolute(), "absolute path required")
    return p.resolve()


def path_key(path):
    return os.path.normcase(str(canonical(path)))


def read_json(path):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            require(key not in result, "duplicate JSON key: " + key)
            result[key] = value
        return result
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise GateError("unreadable JSON: " + str(path)) from error


def check_sha(path, expected, label):
    require(isinstance(expected, str) and len(expected) == 64 and
            all(c in "0123456789abcdefABCDEF" for c in expected), label + " invalid SHA")
    try:
        actual = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except OSError as error:
        raise GateError(label + " file missing") from error
    require(actual == expected.lower(), label + " SHA mismatch")
    return actual


def validate_leases(ticket, request, root):
    inventory = request["lease_inventory"]
    required = {path_key(p) for p in inventory["required_paths"]}
    optional = {path_key(p) for p in inventory["optional_own_paths"]}
    allowed_own = {path_key(root / "performance-window.json"), path_key(root.parent / "performance-window.json")}
    require(optional <= allowed_own, "unrelated optional lease")
    require(not required & optional, "duplicate lease inventory")
    peers = {path_key(p): state for p, state in ticket["peer_states"].items()}
    own = {path_key(p) for p in ticket.get("own_lease_paths", [])}
    require(not own & peers.keys(), "own lease cannot be an external peer")
    require(own <= required | optional, "own lease outside inventory")
    existing_optional = {p for p in optional if Path(p).exists()}
    require(peers.keys() | own == required | existing_optional, "lease inventory omitted or extra path")
    audit = []
    for path in sorted(required | existing_optional):
        current = read_json(path)
        if path in own:
            require(current.get("state") == "GRANTED", "own lease is not GRANTED")
            owners = [current[k] for k in ("owner_thread", "owner", "recipient") if k in current]
            require(owners and all(v == ticket["owner_thread"] for v in owners), "own lease owner mismatch")
            require(current.get("run_id") == ticket["run_id"], "own lease run mismatch")
            role = "own_grant"
        else:
            require(peers[path] == "RELEASED", "external peer expectation must be RELEASED")
            require(current.get("state") == "RELEASED", "external peer is active or not released")
            role = "external_released"
        audit.append({"path": path, "role": role, "state": current["state"]})
    return audit


def validate_gate(ticket, root, project_root):
    root, project = canonical(root), canonical(project_root)
    require(ticket.get("state") == "GRANTED", "signed GRANTED ticket required")
    stage = canonical(ticket["stage_package_path"])
    require(stage.is_relative_to(project / "cache-lead") and not stage.is_relative_to(root),
            "stage package must be independent inside project cache-lead")
    stage_sha = check_sha(stage, ticket["stage_package_sha256"], "stage package")
    package = read_json(stage)
    decision = package["required_decision"]
    request_path = root / "GO-REQUEST-02.json"
    require(path_key(decision["structured_request"]) == path_key(request_path), "stage request path mismatch")
    request_sha = check_sha(request_path, decision["structured_request_sha256"], "stage request")
    request = read_json(request_path)
    require(request["state"] == "REQUEST_ONLY_NOT_AUTHORIZATION", "request is not authorization")
    for field in ("run_id", "recipient", "owner_thread", "root", "workdir", "out", "files",
                  "parent_source_zip_sha256", "source_zip_sha256", "source_map_sha256", "patch_manifest_sha256",
                  "candidate_receipt_sha256", "request_sha256", "executor_sha256", "toolchain_sha256",
                  "commands", "gofmt_relative_files", "execution_env", "max_seconds", "max_cores",
                  "peak_tree_rss_mib", "max_disk_increment_mib", "max_log_mib", "allowed_network"):
        require(request[field] == ticket[field], "request/ticket mismatch: " + field)
    for name, field in (("source.zip", "source_zip_sha256"), ("FILES-SHA256.json", "source_map_sha256"),
                        ("PATCH-MANIFEST.json", "patch_manifest_sha256")):
        check_sha(root / "delivery" / name, ticket[field], name)
    require(package["candidate_source_sha256"] == ticket["source_zip_sha256"], "stage candidate source mismatch")
    require(package["candidate_map_sha256"] == ticket["source_map_sha256"], "stage candidate map mismatch")
    require(package["candidate_files"] == ticket["files"], "stage candidate file count mismatch")
    require(package["member_single_writer"] == ticket["owner_thread"], "stage owner mismatch")
    receipt_path = root / "CANDIDATE-RECEIPT.json"
    require(path_key(package["candidate_receipt"]) == path_key(receipt_path), "stage receipt path mismatch")
    require(package["candidate_receipt_sha256"] == ticket["candidate_receipt_sha256"], "stage receipt mismatch")
    check_sha(receipt_path, ticket["candidate_receipt_sha256"], "receipt")
    require(path_key(decision["window_request"]) == path_key(root / "WINDOW-REQUEST-02.md") == path_key(ticket["request"]),
            "window request path mismatch")
    require(decision["window_request_sha256"] == ticket["request_sha256"], "stage window request mismatch")
    check_sha(ticket["request"], ticket["request_sha256"], "window request")
    require(decision["executor_sha256"] == ticket["executor_sha256"], "stage runner mismatch")
    check_sha(root / "execute_ticket.py", ticket["executor_sha256"], "runner")
    receipt = read_json(receipt_path)
    helper_sha = check_sha(root / "ticket_preflight.py", receipt["metadata_sha256"]["ticket_preflight.py"], "gate helper")
    require(request["gate_helper_sha256"] == helper_sha, "request gate helper mismatch")
    leases = validate_leases(ticket, request, root)
    return {"stage_package_path": str(stage), "stage_package_sha256": stage_sha,
            "structured_request_sha256": request_sha, "gate_helper_sha256": helper_sha,
            "leases": leases, "launches": 0, "network_calls": 0}
