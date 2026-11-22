"""Verify unchanged source/binaries/workload and released runtime resources."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

sys.dont_write_bytecode = True
from campaign_common import HERE, LEDGER, ROOT, OWNER, hc


def main():
    s = hc.read(LEDGER / 'STATE.json')
    assert s['owner_chat']['thread_id'] == OWNER and s['phase'] == 'ACTIVE' and s['runtime'] is None
    seal = hc.read(LEDGER.parent / 'source-seal-r007-m16/receipt.json')
    repo = Path(seal['repo'])
    bad = [p for p, v in seal['files'].items() if hc.sha(repo / p) != v['sha256']]
    def git(*args):
        return subprocess.check_output(['git', '-C', str(repo), *args],
            env=dict(os.environ, GIT_OPTIONAL_LOCKS='0'), stderr=subprocess.PIPE)
    head = git('rev-parse', 'HEAD').decode().strip()
    branch = git('branch', '--show-current').decode().strip()
    from hashlib import sha256
    patch = sha256(git('-c', 'core.quotePath=false', 'diff', '--binary', 'HEAD')).hexdigest()
    assert not bad and len(seal['files']) == 1431
    assert head == seal['git_head'] and branch == seal['git_branch'] and patch == seal['tracked_patch_sha256']
    assert hc.sha(seal['binary']) == seal['binary_sha256']
    assert hc.sha(seal['production_source_receipt']) == seal['production_source_receipt_sha256']
    assert hc.sha(s['adopted_version']['binary']) == s['adopted_version']['binary_sha256']
    d = hc.read(HERE / 'design-predeclared.json')
    for p, v in d['protected'].items():
        assert hc.sha(p) == v
    ps = "@(Get-CimInstance Win32_Process | Where-Object { $_.Name -match '^(gateway.*|baseline|mock.*|llama-server|qdrant|aiperf|go)\\.exe$' } | Select-Object ProcessId,Name,ExecutablePath) | ConvertTo-Json -Compress"
    services = json.loads(subprocess.check_output(['pwsh', '-NoProfile', '-Command', ps], encoding='utf-8').strip() or '[]')
    ports = [19401, 19402, 19403, 19404, 19490, 19491, 19433, 19434, 19481, 19482]
    ps = '@(Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | Where-Object { $_.LocalPort -in @(' + ','.join(map(str, ports)) + ') } | Select-Object LocalPort,OwningProcess) | ConvertTo-Json -Compress'
    listeners = json.loads(subprocess.check_output(['pwsh', '-NoProfile', '-Command', ps], encoding='utf-8').strip() or '[]')
    assert not services and not listeners
    assert not (LEDGER.parent.parent / 'routecache-performance-runtime.lock.json').exists()
    perf = LEDGER.parent.parent / 'rc4030-perf/c64-r013'
    assert hc.read(perf / 'runtime-ended.json')['complete'] is True
    assert hc.read(perf / 'closed.json')['all_ports_free'] is True
    report = dict(schema='c64-r013-source-runtime-closeout-v1', checked_unix=time.time(),
        source_files_verified=len(seal['files']), source_drift=bad, head=head, branch=branch,
        tracked_patch_sha256=patch, source_files_changed=0, branch_worktree_changed=False,
        engineering_binary_sha256=seal['binary_sha256'],
        engineering_production_seal_sha256=seal['production_source_receipt_sha256'],
        formal_binary_sha256=s['adopted_version']['binary_sha256'],
        formal_complete_candidate_id=s['adopted_version']['complete_c64_candidate_id'],
        resource_snapshot=dict(services=services, listeners=listeners, ports_checked=ports),
        global_runtime_lock_absent=True, external_processes_terminated=False,
        full_regression='R00710/10 functional PASS retained; not repeated without production change',
        go_tests='NOT_RUN_NO_PRODUCTION_CHANGE', task_complete=False)
    hc.write_new(HERE / 'source-runtime-closeout.json', report)
    print('PASS_SOURCE1431_PATCH_BINARIES_WORKLOAD_BRANCH_AND_RUNTIME_RELEASE')


if __name__ == '__main__':
    main()
