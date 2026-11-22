"""Run tiny offline checks and preserve receipts; no service commands."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parent
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--old-log", type=Path, required=True)
    args = parser.parse_args()
    if (ROOT / "DELIVERY.json").exists():
        raise FileExistsError("frozen delivery exists")
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1")
    steps = []
    for name, arguments in (("selftest", ["-m", "unittest", "-v", "test_observe_slots"]),
                            ("legacy-example", ["observe_slots.py", "--log", str(args.old_log.resolve()), "--output", "old-example-01"])):
        start = time.perf_counter()
        process = subprocess.run([sys.executable] + arguments, cwd=ROOT, env=env, stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, timeout=30)
        with (ROOT / (name + ".log")).open("xb") as stream:
            stream.write(process.stdout)
        steps.append(dict(name=name, exit_code=process.returncode, elapsed_seconds=time.perf_counter()-start))
        if process.returncode:
            break
    receipt = dict(at_utc=datetime.now(timezone.utc).isoformat(), status="PASS_OFFLINE_TOOL_CHECKS" if len(steps) == 2 and all(step["exit_code"] == 0 for step in steps) else "FAIL",
                   steps=steps, service_calls=0, go_commands=0, load_requests=0,
                   example_scope="LEGACY_SINGLE_LOG_TOOL_SELF_CHECK_ONLY_NOT_THIS_ROUND_MEASUREMENT",
                   legacy_example_clock="UNKNOWN_NO_PRODUCER_VERSION_BINDING",
                   current_candidate_performance="NOT_RUN",
                   files={path.relative_to(ROOT).as_posix(): sha(path) for path in sorted(ROOT.rglob("*")) if path.is_file() and "__pycache__" not in path.parts})
    with (ROOT / "DELIVERY.json").open("x", encoding="utf-8") as stream:
        json.dump(receipt, stream, ensure_ascii=False, indent=2)
    print(json.dumps(dict(status=receipt["status"], steps=steps, delivery_sha256=sha(ROOT / "DELIVERY.json"))))
    return 0 if receipt["status"] == "PASS_OFFLINE_TOOL_CHECKS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
