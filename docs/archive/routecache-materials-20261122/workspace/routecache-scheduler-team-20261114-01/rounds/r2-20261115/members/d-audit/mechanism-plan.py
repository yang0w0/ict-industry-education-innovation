"""Mechanism qualification plan reader only. No HTTP, process, socket or execution path."""

import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def plan_receipt():
    paths = [HERE / name for name in ("mechanism-plan.json", "mechanism-config.json", "mechanism-config-diff.json")]
    return {"status": "PLAN_ONLY_NO_AUTHORIZATION", "files": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},
            "plan": json.loads(paths[0].read_text(encoding="utf-8"))}


if __name__ == "__main__":
    print(json.dumps(plan_receipt(), ensure_ascii=False, indent=2))
