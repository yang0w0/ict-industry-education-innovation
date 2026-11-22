"""Checks for the explicit L3 reuse integration; never starts model or benchmark services."""
import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

OUT = Path(__file__).resolve().parent
parser = argparse.ArgumentParser()
parser.add_argument('--attempt', default='01')
args = parser.parse_args()
assert args.attempt.isalnum()
LOG = OUT / ('checks-' + args.attempt)
LOG.mkdir(exist_ok=False)
ROOT = OUT.parent / 'routecache-final-engineering-20261106'
AUDIT = OUT.parent / 'routecache-audit-opt-20261111-01'
GO = AUDIT / 'toolchain/go/bin/go.exe'
env = dict(os.environ, GOTOOLCHAIN='local', GOENV='off', GOWORK='off', CGO_ENABLED='0',
           GOMAXPROCS='4', GOCACHE=str(AUDIT / 'gocache'), GOTMPDIR=str(AUDIT / 'tmp'))
baseline = json.loads((OUT / 'baseline-source.json').read_text(encoding='utf-8'))
names = set(baseline)
for folder in ('internal/cache', 'internal/config', 'cmd/gateway'):
    names.update(p.relative_to(ROOT).as_posix() for p in (ROOT / folder).glob('*.go'))


def inventory():
    result = {}
    for name in sorted(names):
        with (ROOT / name).open('rb') as stream:
            result[name] = hashlib.file_digest(stream, 'sha256').hexdigest()
    return result


def save(name, value):
    with (LOG / name).open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)


before = inventory()
save('tested-source-before.json', before)
results = []


def check(name, args, options=env, executable=GO):
    command = [str(executable), *args]
    start = time.monotonic()
    with (LOG / (name + '.log')).open('xb') as log:
        result = subprocess.run(command, cwd=ROOT, env=options, stdout=log, stderr=subprocess.STDOUT)
    receipt = dict(name=name, command=command, exit_code=result.returncode, seconds=time.monotonic() - start)
    results.append(receipt)
    print(json.dumps(receipt), flush=True)
    if result.returncode:
        raise RuntimeError(name + ' failed; inspect retained log')


try:
    check('structure', ['run', './tools/structurecheck', '-root', str(ROOT)])
    check('test-all', ['test', '-p=1', '-mod=readonly', './...', '-count=1'])
    check('build-all', ['build', '-p=1', '-mod=readonly', './...'])
    check('vet', ['vet', '-p=1', '-mod=readonly', './internal/cache', './internal/config', './cmd/gateway'])
    check('gateway-build', ['build', '-p=1', '-mod=readonly', '-trimpath',
          '-ldflags=-X main.version=l3-reuse-enforce-20261112', '-o', str(LOG / 'gateway.exe'), './cmd/gateway'])
    volume = Path(OUT.anchor)
    ascii_audit = volume / 'routecache-audit-20261111'
    gcc = volume / 'routecache-audit-gcc16-20261111'
    race_env = dict(env, GOROOT=str(ascii_audit / 'toolchain/go'), GOCACHE=str(ascii_audit / 'gocache'),
         GOMODCACHE=str(ascii_audit / 'gomodcache'), GOTMPDIR=str(ascii_audit / 'tmp'),
         TEMP=str(ascii_audit / 'tmp'), TMP=str(ascii_audit / 'tmp'), GOPROXY='off', GOSUMDB='off',
         CGO_ENABLED='1', GOFLAGS='', GOOS='windows', GOARCH='amd64', GOAMD64='v1',
         CC=str(gcc / 'bin/gcc.exe').replace('\\', '/') + ' -B' + str(gcc / 'lib/gcc/x86_64-w64-mingw32/16.2.0').replace('\\', '/') + '/ -B' + str(gcc / 'x86_64-w64-mingw32/lib').replace('\\', '/') + '/',
         PATH=str(gcc / 'bin') + os.pathsep + env['PATH'])
    check('race', ['test', '-race', '-p=1', '-mod=readonly',
          '-ldflags=-extldflags=-Wl,--disable-dynamicbase,--disable-high-entropy-va,--image-base,0x140000000',
          './internal/cache', '-run', '^TestSemanticReuse', '-count=1', '-v'],
          race_env, ascii_audit / 'toolchain/go/bin/go.exe')
finally:
    after = inventory()
    save('tested-source-after.json', after)
    save('checks.json', dict(at_utc=dt.datetime.now(dt.timezone.utc).isoformat(), checks=results,
         all_checks_pass=len(results) == 6 and all(r['exit_code'] == 0 for r in results) and before == after,
         source_stable_during_checks=before == after,
         changed_existing_files=[n for n in baseline if before.get(n) != baseline[n]],
         new_source_files=sorted(names - set(baseline)),
         real_judge_model_evaluated=False, production_reuse_enabled=False,
         race_note='Only the race test executable uses pre-existing fixed-image link compatibility flags.'))
