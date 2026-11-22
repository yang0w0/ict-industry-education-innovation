"""Execute the archived closed-loop stages before deriving the open-loop rate."""
import runpy
import time
import native
import measure


def run(owned, stack, receipt):
    direct = measure.arm(owned, stack, "1A-direct-c64", measure.ARCHIVED, 600, False)
    gateway = measure.arm(owned, stack, "1B-gateway-c64", measure.ARCHIVED, 600, True)
    later = native.ROOT / "open_campaign.py"
    deadline = time.monotonic() + 1800
    while not later.is_file():
        if time.monotonic() >= deadline:
            raise TimeoutError("Open-loop driver is unavailable")
        time.sleep(1)
    runpy.run_path(str(later))["run"](owned, stack, receipt, direct, gateway)
