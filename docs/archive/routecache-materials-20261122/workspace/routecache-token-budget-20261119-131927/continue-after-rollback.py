from common import gpus, job_lock, measure, read, root, save, snapshots, stamp
from rollout import point_probe

with job_lock():
    prior = read(root / "engines-restored.json")
    if [row["api_pid"] for row in prior] != [row["api_pid"] for row in snapshots(2048)]:
        raise RuntimeError("rollback identity drift before concurrency sweep")
    for phase in ("before", "after"):
        readings = read(root / "b512" / f"{phase}-engines.json")
        if any(row["effective_budget"] != 512 or row["logged_budget"] != 512 for row in readings):
            raise RuntimeError("missing effective scheduler proof")
    save(root / "curve-decision.json", {
        "run": True,
        "reason": "The two windows have no request-to-step join. The Prometheus output iteration histogram includes whole prompts and generation tokens on first output, so a bucket over 512 does not falsify the configured scheduler budget.",
        "startup_budget_proof": "All four scheduler startup logs report 512. The same four engine PIDs were live throughout b512.",
    })
    point_probe("restore-probe", gpus, 2048)
    for c in (8, 16, 32):
        measure(f"c{c}", 2048, c)
    save(root / "engines-final.json", snapshots(2048))
    stamp("EXPERIMENT_FINISHED")
