import json
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
label = sys.argv[1]
prepared = json.loads((HERE / (label + '-prepared.json')).read_text(encoding='utf-8'))
repo = Path(prepared['repo'])
audit = HERE.parent / 'routecache-audit-opt-20261111-01'
go = audit / 'toolchain/go/bin/go.exe'
env = dict(os.environ, GOTOOLCHAIN='local', GOENV='off', GOWORK='off', CGO_ENABLED='0',
           GOMAXPROCS='4', GOCACHE=str(audit / 'gocache'), GOTMPDIR=str(audit / 'tmp'))
checks = [('test-all', ['test', '-p=1', '-mod=readonly', './...', '-count=1'])] if label == 'ch15' else [
    ('test-integration', ['test', '-p=1', '-mod=readonly', './internal/cache', './internal/config', './cmd/gateway', '-count=1'])]
checks += [('build-all', ['build', '-p=1', '-mod=readonly', './...']),
           ('structure', ['run', './tools/structurecheck', '-root', str(repo)])]
receipts = []
for name, args in checks:
    started = time.monotonic()
    log = HERE / (label + '-' + name + '-02.log')
    with log.open('xb') as stream:
        result = subprocess.run([str(go), *args], cwd=repo, env=env, stdout=stream, stderr=subprocess.STDOUT)
    row = {'name': name, 'command': [str(go), *args], 'exit_code': result.returncode,
           'seconds': time.monotonic() - started, 'log': log.name}
    receipts.append(row)
    (HERE / (label + '-checks.json')).write_text(json.dumps({'checks': receipts, 'all_checks_pass': all(x['exit_code'] == 0 for x in receipts)}, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(row), flush=True)
    if result.returncode:
        sys.exit(result.returncode)
