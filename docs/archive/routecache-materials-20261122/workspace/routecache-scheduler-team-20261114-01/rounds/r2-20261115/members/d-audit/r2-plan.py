"""Plan-only R2 schedule draft. Deliberately contains no process/network execution path."""

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def plan(protocol):
    return [{"series": series["id"], "pair": i + 1, "order": order,
             "before_each_arm": ["controller active R2 ticket and resource ownership", "pin binaries/config/CPU/inputs", "cold owned processes and same initial database", "four original successful drained semantic primes"],
             "profile": "original AIPerf0.13.0 C128/60s/128 server units/120s grace argv",
             "after_each_arm": ["preserve complete raw/native/HTTP trace and failures", "bounded actual origin/query drain and owned process cleanup", "hash receipts, check no dropped IDs or forbidden reuse"],
             "execution": "NOT_RUN_NO_EXECUTION_PATH"}
            for series in protocol["series"] for i, order in enumerate(series["pairs"])]


if __name__ == "__main__":
    print(json.dumps({"status": "PLAN_ONLY_NOT_AUTHORIZATION", "schedule": plan(json.loads((HERE / "BENCHMARK-R2.json").read_text(encoding="utf-8")))}, ensure_ascii=False, indent=2))
