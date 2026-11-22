"""Temporary Windows sleep inhibition for one bounded, owned validation process."""
import ctypes
import datetime as dt
import subprocess
import sys
import time
import harness as h
from console_control_v5 import interrupt_owned_console

h.owned.interrupt_owned_console=interrupt_owned_console

api=ctypes.WinDLL('kernel32',use_last_error=True).SetThreadExecutionState
api.argtypes=[ctypes.c_uint32];api.restype=ctypes.c_uint32
previous=api(0x80000001)
if not previous:raise ctypes.WinError(ctypes.get_last_error())
child=None;began=time.monotonic();last=began;wall=time.time();gaps=[]
receipt=dict(started_utc=dt.datetime.now(dt.timezone.utc).isoformat(),temporary_system_required=True,
    display_required=False,previous_flags=int(previous),command=sys.argv[1:],deadline_seconds=1800)
h.save(h.OUT/'epoch-v7/awake-run.json',receipt)
try:
    child=subprocess.Popen(sys.argv[1:],cwd=h.OUT,**h.owned.hidden_console())
    receipt['pid']=child.pid
    while child.poll() is None:
        time.sleep(1);now=time.monotonic();current_wall=time.time()
        if now-last>10 or abs((current_wall-wall)-(now-last))>5:
            gaps.append(dict(at_unix=current_wall,monotonic_gap_seconds=now-last,wall_gap_seconds=current_wall-wall))
        last=now;wall=current_wall
        if now-began>1800:raise TimeoutError('bounded awake operation exceeded 30 minutes')
    receipt.update(exit_code=child.returncode,clock_gaps=gaps)
    if child.returncode or gaps:raise RuntimeError('child failed or environment clock/pause discontinuity observed')
finally:
    if child is not None and child.poll() is None:
        h.owned.interrupt_owned_console(child.pid)
        try:child.wait(timeout=18)
        except subprocess.TimeoutExpired:child.kill();child.wait(timeout=5);receipt['child_forced']=True
    receipt['released_flags_return']=int(api(0x80000000));receipt['released']=bool(receipt['released_flags_return'])
    receipt['finished_utc']=dt.datetime.now(dt.timezone.utc).isoformat();receipt['clock_gaps']=gaps
    h.save(h.OUT/'epoch-v7/awake-run.json',receipt)
