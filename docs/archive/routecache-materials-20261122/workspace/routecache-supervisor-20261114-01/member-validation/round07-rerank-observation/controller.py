"""Preparation inspection only. No import of native/build harnesses."""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def inspect():
    plan = json.loads((ROOT / "preparation.json").read_text("utf-8-sig"))
    assert plan["status"] == "PREPARED_NOT_RUN_PENDING_HANDOFF_REVIEW_AND_TICKET"
    assert plan["candidate"]["patch_sha256"] is None
    assert plan["candidate"]["binary_sha256"] is None
    for item in plan["reuse_inputs"]:
        for path in (Path(item["source"]), ROOT / item["prepared_copy"]):
            with path.open("rb") as stream:
                assert hashlib.file_digest(stream, "sha256").hexdigest() == item["sha256"], str(path)
    print(json.dumps({"status": plan["status"], "reuse_inputs": len(plan["reuse_inputs"]),
                      "Go": "NOT_RUN", "EXE": "NOT_RUN", "HTTP": "NOT_RUN",
                      "services": "NOT_RUN", "sample": "NOT_RUN"}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["inspect"])
    parser.parse_args()
    inspect()
