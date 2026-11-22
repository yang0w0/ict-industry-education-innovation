from contextlib import contextmanager, ExitStack
from pathlib import Path
import runpy
import time

import common


try_lock = common.job_lock


@contextmanager
def wait_for_lock():
    deadline = time.monotonic() + 240
    with ExitStack() as held:
        waiting = False
        while True:
            try:
                held.enter_context(try_lock())
            except BlockingIOError:
                if not waiting:
                    common.stamp("Waiting for the active experiment to release the performance lock")
                    waiting = True
                if time.monotonic() >= deadline:
                    raise TimeoutError("performance lock remained held for 240 seconds")
                time.sleep(0.25)
            else:
                break
        yield


if __name__ == "__main__":
    common.job_lock = wait_for_lock
    runpy.run_path(str(Path(__file__).with_name("driver.py")), run_name="__main__")
