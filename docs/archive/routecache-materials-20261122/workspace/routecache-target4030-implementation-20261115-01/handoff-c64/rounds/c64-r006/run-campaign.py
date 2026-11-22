"""Owner/state wrapper; the frozen runner atomically owns the shared runtime lock."""
import importlib.util
import json
import os
from pathlib import Path
import time
from types import SimpleNamespace

from round_runtime import HERE, LEDGER, OWNER, LOCK, hc, ps_json


def main():
    state=hc.read(LEDGER/'STATE.json')
    assert state['owner_chat']['thread_id']==OWNER and state['phase']=='ACTIVE' and state['runtime'] is None
    assert not LOCK.exists(), 'Wait for external runtime owner; never remove its lock'
    services=ps_json("@(Get-CimInstance Win32_Process | Where-Object { $_.Name -match '^(gateway.*|baseline|mock.*|llama-server|qdrant|aiperf|go)\\.exe$' } | Select-Object ProcessId,Name) | ConvertTo-Json -Compress")
    assert not services, services
    path=LEDGER.parent/'perf/c64_r006.py'
    spec=importlib.util.spec_from_file_location('c64_r006_owned',path);runner=importlib.util.module_from_spec(spec);spec.loader.exec_module(runner)
    root=runner.screen.campaign_path('c64-r006');manifest=runner.screen.read(root/'manifest.json');runner.screen.verify_frozen(root,manifest)
    runtime=dict(pid=os.getpid(),root=str(root),owner_chat=OWNER,round_id='C64-R006',created_unix=time.time(),request='Frozen4pair query budget1000vs45ms; shared lock atomically acquired by screen.run')
    with hc.exclusive_metadata():
        state=hc.read(LEDGER/'STATE.json');assert state['runtime'] is None
        state['runtime']=runtime;hc.state_write(state,HERE,'budget-runtime-start')
    try:
        runner.run(SimpleNamespace(name='c64-r006'))
    finally:
        with hc.exclusive_metadata():
            state=hc.read(LEDGER/'STATE.json');assert state['runtime']['pid']==os.getpid()
            state['runtime']=None;hc.state_write(state,HERE,'budget-runtime-end')
        hc.write_new(HERE/'budget-runner-ended.json',dict(runtime=runtime,ended_unix=time.time(),global_lock_absent=not LOCK.exists(),task_complete=False))


if __name__=='__main__':main()
