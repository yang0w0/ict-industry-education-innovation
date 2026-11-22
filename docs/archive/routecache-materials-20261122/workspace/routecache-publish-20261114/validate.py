import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
label = sys.argv[1]
prepared = json.loads((HERE / f'{label}-prepared.json').read_text(encoding='utf-8'))
repo = Path(prepared['repo'])
audit = HERE.parent / 'routecache-audit-opt-20261111-01'
go = audit / 'toolchain/go/bin/go.exe'
temp = HERE / 'tmp'
temp.mkdir(exist_ok=True)
env = dict(os.environ, GOTOOLCHAIN='local', GOENV='off', GOWORK='off', CGO_ENABLED='0',
           GOMAXPROCS='4', GOCACHE=str(audit / 'gocache'), GOTMPDIR=str(temp),
           TEMP=str(temp), TMP=str(temp), MAAS_DRAIN_E2E_ARTIFACTS=str(HERE / f'{label}-signal-artifacts'))
initial_attempt = None
previous = HERE / f'{label}-checks.json'
if previous.exists():
    initial_attempt = json.loads(previous.read_text(encoding='utf-8'))
    assert label == 'ch15' and not initial_attempt['all_checks_pass']
    log = (HERE / 'ch15-test-all.log').read_text(encoding='utf-8')
    assert re.findall(r'^FAIL\s+(maas-smart-gateway/\S+)\s', log, re.M) == ['maas-smart-gateway/cmd/gateway']
    assert 'Access is denied.' in log and 'semantic-signal-' in log
checks = [('test-all', ['test', '-p=1', '-mod=readonly', '-timeout=180s', './...', '-count=1'])] if label == 'ch15' else [
    ('test-integration', ['test', '-p=1', '-mod=readonly', '-timeout=180s',
                          './internal/cache', './internal/config', './internal/registry',
                          './internal/routing', './internal/api', './cmd/gateway',
                          './services/mock-backend', './services/mock-backend/shared-gpu', '-count=1'])]
checks += [('build-all', ['build', '-p=1', '-mod=readonly', './...']),
           ('structure', ['run', './tools/structurecheck', '-root', str(repo)])]
if initial_attempt:
    checks[0] = ('test-gateway-retry', ['test', '-p=1', '-mod=readonly', '-timeout=180s', './cmd/gateway', '-count=1'])
rows = []
for name, args in checks:
    started = time.monotonic()
    log = HERE / f'{label}-{name}.log'
    with log.open('wb') as output:
        result = subprocess.run([str(go), *args], cwd=repo, env=env, stdout=output, stderr=subprocess.STDOUT)
    row = {'name': name, 'command': ['go', *[a if a != str(repo) else '<absolute-repository-root>' for a in args]],
           'exit_code': result.returncode, 'seconds': round(time.monotonic() - started, 3)}
    rows.append(row)
    receipt = {'go_version': 'go1.27.4 windows/amd64', 'CGO_ENABLED': '0',
               'artifact_policy': 'TEMP/TMP and MAAS_DRAIN_E2E_ARTIFACTS use task-owned external output directories',
               'checks': rows, 'all_checks_pass': all(r['exit_code'] == 0 for r in rows),
               'scope': 'Engineering source publication checks; no formal benchmark or real model execution',
               'race': 'NOT_RUN in this publication check; CGO disabled'}
    if initial_attempt:
        receipt['initial_attempt'] = initial_attempt
        receipt['initial_failure'] = 'Only cmd/gateway failed: system temporary directory access denied. Other packages passed; rerun only cmd/gateway with task-owned TEMP/TMP and MAAS_DRAIN_E2E_ARTIFACTS.'
    (repo / 'docs/experiments/current-results-20261114/validation.json').write_text(
        json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
    (HERE / f'{label}-checks.json').write_text(json.dumps(receipt, indent=2), encoding='utf-8')
    print(json.dumps({'label': label, **row}), flush=True)
    if result.returncode:
        print(log.read_text(encoding='utf-8', errors='replace')[-10000:])
        sys.exit(result.returncode)
