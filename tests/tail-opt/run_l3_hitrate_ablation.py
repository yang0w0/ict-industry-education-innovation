#!/usr/bin/env python3
"""Run the L3 hit-rate ablation: L3 off, L3 on (pre-fix), L3 on (post-fix).

The three groups run **sequentially** on purpose: they share the machine, and
running them at the same time would make the timing numbers meaningless.

Every group uses the same harness, the same frozen trace (same seed), the same
mock parameters and the same metric definitions. The only difference between
the two L3 groups is the gateway binary, and each group starts from an empty
Qdrant collection.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "tests" / "tail-opt" / "verify_fixes.py"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-root", required=True)
    ap.add_argument("--seconds", type=int, default=60)
    ap.add_argument("--prefix-bin", required=True)
    ap.add_argument("--postfix-bin", required=True)
    ap.add_argument("--rps", type=float, default=0.0,
                    help="开环发压速率（req/s）；0 = 背靠背闭环（由 1000 并发决定负载）")
    args = ap.parse_args()

    out_root = Path(args.out_root)
    out_root.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env["MAAS_GATEWAY_ARTIFACTS_ROOT"] = str(out_root)
    env["PYTHONIOENCODING"] = "utf-8"

    groups = [
        ("l3_off", "first_off", args.postfix_bin),
        ("l3_on_pre", "l3fix", args.prefix_bin),
        ("l3_on_post", "l3fix", args.postfix_bin),
    ]
    summary = []
    for label, arm, binaries in groups:
        print(f"\n===== {label} (arm={arm}, binaries={binaries}) =====", flush=True)
        started = time.time()
        cmd = [sys.executable, str(SCRIPT), "--seconds", str(args.seconds), "--arms", arm,
               "--binaries", binaries]
        if args.rps > 0:
            cmd += ["--rps", str(args.rps)]
        if args.seconds != 60:
            cmd.append("--allow-long")
        proc = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True)
        text = proc.stdout.decode("utf-8", "replace") + proc.stderr.decode("utf-8", "replace")
        print(text[-3000:], flush=True)
        directory = None
        for line in text.splitlines():
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                payload = json.loads(line)
            except Exception:
                continue
            if payload.get("directory"):
                directory = payload["directory"]
        entry = {"label": label, "arm": arm, "binaries": binaries, "rc": proc.returncode,
                 "rps": args.rps, "elapsed_s": round(time.time() - started, 1)}
        if proc.returncode == 0 and directory:
            entry["directory"] = directory
            (Path(directory) / "label.json").write_text(
                json.dumps(entry, ensure_ascii=False, indent=2), encoding="utf-8")
        summary.append(entry)
        (out_root / f"{label}.json").write_text(json.dumps(entry, ensure_ascii=False, indent=2), encoding="utf-8")

    (out_root / "run-summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n===== summary =====")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
