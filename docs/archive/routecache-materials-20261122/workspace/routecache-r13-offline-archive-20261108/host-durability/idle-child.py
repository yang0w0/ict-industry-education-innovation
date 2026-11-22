"""Inert child for the offline host durability probe. Sleeps only."""
import argparse
import sys
import time
from datetime import datetime, timezone

p = argparse.ArgumentParser()
p.add_argument('--seconds', type=int, required=True)
a = p.parse_args()
print('IDLE_CHILD_START ' + datetime.now(timezone.utc).isoformat(), flush=True)
time.sleep(a.seconds)
print('IDLE_CHILD_END ' + datetime.now(timezone.utc).isoformat(), flush=True)
sys.exit(0)
