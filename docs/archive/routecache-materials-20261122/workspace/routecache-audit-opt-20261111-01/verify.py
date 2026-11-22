"""Run source checks with isolated caches and keep complete exit-code receipts."""
import datetime as dt
import json
import os
from pathlib import Path
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent / 'routecache-final-engineering-20261106'
GO = HERE / 'toolchain/go/bin/go.exe'
env = os.environ.copy()
env.update(GOTOOLCHAIN='local', GOENV='off', GOWORK='off', GOFLAGS='', CGO_ENABLED='0',
           GOMAXPROCS='4', GOCACHE=str(HERE / 'gocache'), GOTMPDIR=str(HERE / 'tmp'),
           PYTHONUTF8='1', MAAS_GATEWAY_PROJECT_ROOT=str(ROOT),
           PATH=str(GO.parent) + os.pathsep + env['PATH'])
for directory in ('gocache', 'tmp'):
    (HERE / directory).mkdir(exist_ok=True)
commands = {
    'go-test': [str(GO), 'test', '-p', '1', '-mod=readonly', './...', '-count=1'],
    'go-vet': [str(GO), 'vet', '-p', '1', '-mod=readonly', './...'],
    'go-build': [str(GO), 'build', '-p', '1', '-mod=readonly', './...'],
    'structure': [str(GO), 'run', '-mod=readonly', './tools/structurecheck', '-root', str(ROOT)],
    'deploy-tests': [sys.executable, '-X', 'utf8', '-m', 'unittest', 'discover', '-s', 'deploy/final', '-p', 'test_*.py'],
    'vuln-windows': [str(HERE / 'tools/govulncheck.exe'), './...'],
    'vuln-linux': [str(HERE / 'tools/govulncheck.exe'), './...'],
    'build-receipt': [sys.executable, '-X', 'utf8', 'deploy/final/build.py', '--go', str(GO), '--output', str(HERE / 'build')],
}
commands.update({name + '-final': commands[name] for name in ('go-test', 'structure', 'vuln-linux')})
receipt = []
failed = False
for name in sys.argv[1:] or commands:
    command = commands[name]
    runenv = env.copy()
    if name.startswith('vuln-linux'):
        runenv.update(GOOS='linux', GOARCH='amd64', GOMODCACHE=str(HERE / 'gomodcache'))
    elif name == 'vuln-windows':
        runenv.update(GOOS='windows', GOARCH='amd64')
    started = time.monotonic()
    stamp = dt.datetime.now(dt.timezone.utc).isoformat()
    print(f'START {name} {stamp}', flush=True)
    with (HERE / f'{name}.log').open('x', encoding='utf-8') as log:
        run = subprocess.run(command, cwd=ROOT, env=runenv, stdout=log, stderr=subprocess.STDOUT)
    item = dict(name=name, command=command, started_utc=stamp, exit_code=run.returncode,
                elapsed_s=round(time.monotonic()-started, 3), goos=runenv.get('GOOS', 'windows'))
    receipt.append(item)
    (HERE / ('verification-' + sys.argv[1] + '.json' if len(sys.argv) > 1 else 'verification.json')).write_text(
        json.dumps(receipt, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(item, ensure_ascii=False), flush=True)
    failed = failed or run.returncode != 0
raise SystemExit(1 if failed else 0)
