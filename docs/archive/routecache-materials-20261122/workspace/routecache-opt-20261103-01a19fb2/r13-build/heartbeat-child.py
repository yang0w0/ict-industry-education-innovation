"""Non-business heartbeat child for the host timeout-survival proof.

Writes one timestamped line every few seconds so that a later check can show
the process kept running AFTER the outer task ended, not merely that it
started. It touches nothing else on the machine.
"""
import os
import sys
import time
from pathlib import Path

TARGET = Path(sys.argv[1])
DEADLINE = time.time() + float(sys.argv[2] if len(sys.argv) > 2 else 600)

with TARGET.open('a', encoding='utf8') as stream:
    while time.time() < DEADLINE:
        stream.write('%.3f pid=%d\n' % (time.time(), os.getpid()))
        stream.flush()
        time.sleep(5)
stream = None
