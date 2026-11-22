"""Campaign start gate."""
import runpy
import time
import native
from preflight_checks import preflight


def run(owned, stack):
    receipt = preflight(owned, stack)
    campaign = native.ROOT / "campaign.py"
    deadline = time.monotonic() + 1800
    while not campaign.exists():
        if (native.ROOT / "stop").exists():
            raise RuntimeError("Benchmark stopped")
        if time.monotonic() >= deadline:
            raise TimeoutError("No formal campaign driver delivered")
        time.sleep(1)
    runpy.run_path(str(campaign))["run"](owned, stack, receipt)
