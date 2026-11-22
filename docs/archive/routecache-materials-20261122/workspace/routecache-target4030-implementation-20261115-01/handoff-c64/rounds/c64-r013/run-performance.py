"""Sole-owner wrapper; the sealed screen engine owns the global runtime lock."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from types import SimpleNamespace

sys.dont_write_bytecode = True
from campaign_common import HERE, LEDGER, OWNER, hc


def main():
    s = hc.read(LEDGER / 'STATE.json')
    assert s['owner_chat']['thread_id'] == OWNER and s['phase'] == 'ACTIVE' and s['runtime'] is None
    assert hc.read(HERE / 'eligibility-result.json')['eligibility_pass'] is True
    lock = LEDGER.parent.parent / 'routecache-performance-runtime.lock.json'
    assert not lock.exists(), 'External owner; never remove its lock'
    seal = hc.read(LEDGER.parent / 'source-seal-r007-m16/receipt.json')
    assert all(hc.sha(Path(seal['repo']) / p) == v['sha256'] for p, v in seal['files'].items())
    ps = "@(Get-CimInstance Win32_Process | Where-Object { $_.Name -match '^(gateway.*|baseline|mock.*|llama-server|qdrant|aiperf|go)\\.exe$' } | Select-Object ProcessId,Name) | ConvertTo-Json -Compress"
    assert not json.loads(subprocess.check_output(['pwsh', '-NoProfile', '-Command', ps], encoding='utf-8').strip() or '[]')
    path = LEDGER.parent / 'perf/c64_r013.py'
    spec = importlib.util.spec_from_file_location('c64_r013_owned', path)
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    root = runner.screen.campaign_path('c64-r013')
    manifest = hc.read(root / 'manifest.json')
    runner.screen.verify_frozen(root, manifest)
    runtime = dict(pid=os.getpid(), root=str(root), owner_chat=OWNER, round_id='C64-R013',
        created_unix=time.time(), request='Frozen4pair overlap true(A) vs false(B); shared lock acquired atomically by screen.run')
    with hc.exclusive_metadata():
        s = hc.read(LEDGER / 'STATE.json')
        assert s['runtime'] is None
        s['runtime'] = runtime
        hc.state_write(s, HERE, 'overlap-performance-runtime-start')
    try:
        runner.run(SimpleNamespace(name='c64-r013'))
    finally:
        with hc.exclusive_metadata():
            s = hc.read(LEDGER / 'STATE.json')
            assert s['runtime']['pid'] == os.getpid()
            s['runtime'] = None
            hc.state_write(s, HERE, 'overlap-performance-runtime-end')
        hc.write_new(HERE / 'performance-runner-ended.json', dict(runtime=runtime, ended_unix=time.time(),
            global_lock_absent=not lock.exists(), task_complete=False))


if __name__ == '__main__':
    main()
