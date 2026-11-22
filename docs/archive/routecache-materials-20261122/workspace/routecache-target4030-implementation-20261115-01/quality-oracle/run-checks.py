"""Execute offline Python checks only; create immutable per-step receipts."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parent


def main():
    run = ROOT / "checks-01"
    if run.exists():
        raise FileExistsError("checks-01 exists; retain prior evidence")
    run.mkdir()
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1")
    commands = [
        ("selftest", ["-m", "unittest", "-v", "test_verify_reuse"]),
        ("prepare", ["prepare_controls.py", "--source", "../../l3-retrieval-opt-20261111-01/final-v7-positive-queries.jsonl", "--output", "controls-01"]),
        ("verify", ["verify_reuse.py", "--cases", "controls-01/cases.jsonl", "--observations", "controls-01/synthetic-observations.jsonl", "--output", "controls-check-01"]),
    ]
    steps = []
    for name, arguments in commands:
        started = datetime.now(timezone.utc).isoformat()
        begin = time.monotonic()
        process = subprocess.run([sys.executable] + arguments, cwd=ROOT, env=env,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30)
        with (run / f"{name}.log").open("xb") as stream:
            stream.write(process.stdout)
        step = dict(name=name, args=arguments, started_utc=started,
                    elapsed_seconds=time.monotonic() - begin, exit_code=process.returncode)
        steps.append(step)
        print(json.dumps(step, ensure_ascii=False), flush=True)
        if process.returncode:
            break
    report = dict(status="PASS_OFFLINE_TOOL_CHECKS" if len(steps) == 3 and all(step["exit_code"] == 0 for step in steps) else "FAIL",
                  steps=steps, service_calls=0, gateway_calls=0, go_commands=0,
                  candidate_quality="NOT_RUN", native_source_provenance="UNKNOWN", real_model_quality="UNKNOWN")
    with (run / "receipt.json").open("x", encoding="utf-8") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
    return 0 if report["status"] == "PASS_OFFLINE_TOOL_CHECKS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
