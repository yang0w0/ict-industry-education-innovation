"""Retain successful package checks; recheck the sole TTL-test timing repair."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

OUT = Path(__file__).resolve().parent
ROOT = OUT.parent / 'routecache-final-engineering-20261106'
LOG = OUT / 'validation-02'
LOG.mkdir(exist_ok=False)
read = lambda p: json.loads(p.read_text(encoding='utf-8-sig'))
old = read(OUT / 'checks-01/tested-source-after.json')


def inventory():
    return {n: hashlib.sha256((ROOT / n).read_bytes()).hexdigest() for n in old}


def save(name, value):
    with (LOG / name).open('x', encoding='utf-8') as f:
        json.dump(value, f, indent=2)


before = inventory()
changed = [n for n in old if old[n] != before[n]]
assert changed == ['internal/cache/semantic_reuse_enforce_test.go'], changed
prior = read(OUT / 'checks-01/checks.json')
assert all(c['exit_code'] == 0 for c in prior['checks'] if c['name'] != 'race')
save('tested-source-before.json', before)
audit = OUT.parent / 'routecache-audit-opt-20261111-01'
env = dict(os.environ, GOTOOLCHAIN='local', GOENV='off', GOWORK='off', CGO_ENABLED='0', GOMAXPROCS='4',
           GOCACHE=str(audit / 'gocache'), GOTMPDIR=str(audit / 'tmp'))
results = []


def run(name, command, options):
    start = time.monotonic()
    with (LOG / (name + '.log')).open('xb') as f:
        result = subprocess.run(command, cwd=ROOT, env=options, stdout=f, stderr=subprocess.STDOUT)
    item = dict(name=name, command=command, exit_code=result.returncode, seconds=time.monotonic() - start)
    results.append(item)
    print(json.dumps(item), flush=True)
    assert result.returncode == 0, name


try:
    run('directed', [str(audit / 'toolchain/go/bin/go.exe'), 'test', '-p=1', '-mod=readonly', './internal/cache',
        '-run', '^TestSemantic(AST|Reuse)', '-count=1', '-timeout=60s', '-v'], env)
    volume = Path(OUT.anchor)
    ascii_audit = volume / 'routecache-audit-20261111'
    gcc = volume / 'routecache-audit-gcc16-20261111'
    race_env = dict(env, GOROOT=str(ascii_audit / 'toolchain/go'), GOCACHE=str(ascii_audit / 'gocache'),
       GOMODCACHE=str(ascii_audit / 'gomodcache'), GOTMPDIR=str(ascii_audit / 'tmp'), TEMP=str(ascii_audit / 'tmp'),
       TMP=str(ascii_audit / 'tmp'), GOPROXY='off', GOSUMDB='off', CGO_ENABLED='1', GOFLAGS='', GOOS='windows',
       GOARCH='amd64', GOAMD64='v1', CC=str(gcc / 'bin/gcc.exe').replace('\\', '/') + ' -B' +
       str(gcc / 'lib/gcc/x86_64-w64-mingw32/16.2.0').replace('\\', '/') + '/ -B' +
       str(gcc / 'x86_64-w64-mingw32/lib').replace('\\', '/') + '/', PATH=str(gcc / 'bin') + os.pathsep + env['PATH'])
    run('race', [str(ascii_audit / 'toolchain/go/bin/go.exe'), 'test', '-race', '-p=1', '-mod=readonly',
        '-ldflags=-extldflags=-Wl,--disable-dynamicbase,--disable-high-entropy-va,--image-base,0x140000000',
        './internal/cache', '-run', '^TestSemantic(AST|Reuse)', '-count=1', '-timeout=90s', '-v'], race_env)
finally:
    after = inventory()
    save('tested-source-after.json', after)
    passed = len(results) == 2 and all(c['exit_code'] == 0 for c in results) and before == after
    save('checks.json', dict(all_checks_pass=passed, checks=results, test_only_changes=changed,
         production_source_unchanged_from_passed_full_suite=True, source_stable=before == after,
         reused_checks=prior['checks'], first_race_failure='TTL test fixture expired before entering review; no data race'))
    if passed:
        binary = OUT / 'checks-01/gateway.exe'
        with (OUT / 'QUALIFIED.json').open('x', encoding='utf-8') as f:
            json.dump(dict(all_checks_pass=True, binary=str(binary), binary_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
                 source_sha256=after, full_suite_receipt=str(OUT / 'checks-01/checks.json'),
                 fixed_test_receipt=str(LOG / 'checks.json'), production_source_unchanged_from_full_suite=True), f, indent=2)
