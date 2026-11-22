"""Offline inspection until actual sealed B, qualification and native ticket bind."""
import argparse
import hashlib
import json
from pathlib import Path

E = Path(__file__).resolve().parent

def read(path):
    return json.loads(Path(path).read_text("utf-8-sig"))

def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()

def missing(bindings):
    out = [key for key in ("native_ticket_path", "native_ticket_sha256", "native_wall_seconds") if bindings.get(key) is None]
    out.extend("candidate." + key for key, value in bindings["candidate"].items() if value is None)
    if bindings["state"] != "SEALED_REVIEWED_BUILD_QUALIFIED_NATIVE_GRANTED":
        out.append("state")
    return out

def authorization():
    bindings = read(E / "bindings.json")
    absent = missing(bindings)
    assert not absent, "FAIL_CLOSED_MISSING_ACTUAL_BINDINGS: " + ",".join(absent)
    ticket_path = Path(bindings["native_ticket_path"])
    assert sha(ticket_path) == bindings["native_ticket_sha256"]
    ticket = read(ticket_path)
    assert ticket["state"] == "FUNCTIONAL_THEN_ABBA_GRANTED" and ticket["sole_executor"] == "member-validation"
    assert ticket["wall_cap_seconds"] == bindings["native_wall_seconds"] > 0
    assert Path(ticket["artifact_root"]).resolve() == E.resolve()
    assert ticket["control_sha256"] == bindings["control"]["binary_sha256"]
    for field in ("candidate_sha256", "patch_sha256", "root_qualification_sha256"):
        key = {"candidate_sha256": "binary_sha256"}.get(field, field)
        assert ticket[field] == bindings["candidate"][key]
    return bindings, ticket

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["inspect", "run"])
    args = parser.parse_args()
    if args.action == "inspect":
        bindings = read(E / "bindings.json")
        print(json.dumps(dict(state=bindings["state"], missing=missing(bindings), execution_enabled=False,
                              Go="NOT_RUN", native="NOT_RUN", services="NOT_RUN", HTTP="NOT_RUN")))
    else:
        authorization()  # No native harness import or artifact mutation before this gate.
        import driver
        raise SystemExit(driver.run())
