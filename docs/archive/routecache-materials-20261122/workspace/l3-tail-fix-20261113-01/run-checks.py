"""Offline qualification only; never starts benchmark or model services."""
import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

OUT = Path(__file__).resolve().parent
ROOT = OUT.parent / 'routecache-final-engineering-20261106'
AUDIT = OUT.parent / 'routecache-audit-opt-20261111-01'
ASCII_AUDIT = Path(OUT.anchor) / 'routecache-audit-20261111'
GCC = Path(OUT.anchor) / 'routecache-audit-gcc16-20261111'
GO = AUDIT / 'toolchain/go/bin/go.exe'
RACE_GO = ASCII_AUDIT / 'toolchain/go/bin/go.exe'
PROFILE = (OUT.parent / 'l3-retrieval-opt-20261111-01' /
           'aiperf-full-c32-2round-20261113-02/full-profile.json')
PROFILE_SHA = '99e678278777885614efff9c8c44ca184c635ecdf1fdfea98de1fd69ff202fd1'
CACHE_RACE = '^TestSemantic'
API_RACE = '^Test(RequestExecution|SemanticOverlap|LiveFanout)'
LINK_FLAGS = '-ldflags=-extldflags=-Wl,--disable-dynamicbase,--disable-high-entropy-va,--image-base,0x140000000'


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def save(path, value):
    with path.open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write('\n')


def inventory(baseline):
    # The accepted source map plus additions in the two authorized repair modules.
    names = set(baseline)
    for folder in ('internal/cache', 'internal/api'):
        names.update(p.relative_to(ROOT).as_posix() for p in (ROOT / folder).rglob('*.go'))
    return {name: sha(ROOT / name) if (ROOT / name).is_file() else None
            for name in sorted(names)}


def environments():
    env = dict(os.environ, GOTOOLCHAIN='local', GOENV='off', GOWORK='off',
               CGO_ENABLED='0', GOMAXPROCS='4', GOFLAGS='',
               GOCACHE=str(AUDIT / 'gocache'), GOTMPDIR=str(AUDIT / 'tmp'),
               TEMP=str(AUDIT / 'tmp'), TMP=str(AUDIT / 'tmp'))
    env.pop('GOROOT', None)
    race = dict(env, GOROOT=str(ASCII_AUDIT / 'toolchain/go'),
                GOCACHE=str(ASCII_AUDIT / 'gocache'),
                GOMODCACHE=str(ASCII_AUDIT / 'gomodcache'),
                GOTMPDIR=str(ASCII_AUDIT / 'tmp'),
                TEMP=str(ASCII_AUDIT / 'tmp'), TMP=str(ASCII_AUDIT / 'tmp'),
                GOPROXY='off', GOSUMDB='off', CGO_ENABLED='1',
                GOOS='windows', GOARCH='amd64', GOAMD64='v1',
                CC=str(GCC / 'bin/gcc.exe').replace('\\', '/') +
                   ' -B' + str(GCC / 'lib/gcc/x86_64-w64-mingw32/16.2.0').replace('\\', '/') + '/'
                   ' -B' + str(GCC / 'x86_64-w64-mingw32/lib').replace('\\', '/') + '/',
                PATH=str(GCC / 'bin') + os.pathsep + env['PATH'])
    return env, race


def plan():
    return [
        ('structure', GO, ['run', './tools/structurecheck', '-root', str(ROOT)], 300, False),
        ('test-all', GO, ['test', '-p=1', '-mod=readonly', './...', '-count=1'], 2700, False),
        ('build-all', GO, ['build', '-p=1', '-mod=readonly', './...'], 900, False),
        ('vet-all', GO, ['vet', '-p=1', '-mod=readonly', './...'], 900, False),
        ('gateway-build', GO, ['build', '-p=1', '-mod=readonly', '-trimpath',
                              '-ldflags=-X main.version=l3-tail-fix-20261113',
                              '-o', '__ATTEMPT__/gateway.exe', './cmd/gateway'], 900, False),
        ('race-cache', RACE_GO, ['test', '-race', '-p=1', '-mod=readonly', LINK_FLAGS,
                                './internal/cache', '-run', CACHE_RACE, '-count=1', '-v'], 1800, True),
        ('race-api', RACE_GO, ['test', '-race', '-p=1', '-mod=readonly', LINK_FLAGS,
                              './internal/api', '-run', API_RACE, '-count=1', '-v'], 1800, True),
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--attempt', default='01')
    parser.add_argument('--run', action='store_true', help='Execute only after both owners freeze code.')
    args = parser.parse_args()
    if not re.fullmatch(r'[A-Za-z0-9_-]+', args.attempt):
        parser.error('attempt must contain only letters, digits, underscore or hyphen')
    planned = plan()
    if not args.run:
        print(json.dumps({'state': 'NOT_RUN', 'root': str(ROOT), 'profile_sha256': PROFILE_SHA,
                          'checks': [x[0] for x in planned]}, ensure_ascii=False))
        return 0
    logdir = OUT / ('checks-' + args.attempt)
    logdir.mkdir(exist_ok=False)
    with (logdir / 'runner.py').open('xb') as stream:
        stream.write(Path(__file__).read_bytes())
    baseline = json.loads((OUT / 'baseline-source.json').read_text(encoding='utf-8'))
    before = inventory(baseline)
    save(logdir / 'tested-source-before.json', before)
    results = []
    versions = []
    error = None
    env, race_env = environments()
    created_flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0

    def check(name, executable, arguments, timeout, options, require_tests=False):
        command = [str(executable), *arguments]
        start = time.monotonic()
        timed_out = False
        cleanup = None
        with (logdir / (name + '.log')).open('xb') as stream:
            proc = subprocess.Popen(command, cwd=ROOT, env=options, stdout=stream,
                                    stderr=subprocess.STDOUT, creationflags=created_flags)
            try:
                exit_code = proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                timed_out = True
                # Only this check's owned process tree may be force-stopped.
                cleanup = subprocess.run(['taskkill', '/PID', str(proc.pid), '/T', '/F'],
                                         capture_output=True, timeout=30,
                                         creationflags=created_flags)
                proc.wait(timeout=30)
                exit_code = proc.returncode
        raw = (logdir / (name + '.log')).read_text(encoding='utf-8', errors='replace')
        tests_run = sum(1 for line in raw.splitlines() if line.startswith('=== RUN'))
        row = dict(name=name, command=command, pid=proc.pid, exit_code=exit_code,
                   seconds=time.monotonic() - start, timeout_seconds=timeout,
                   timed_out=timed_out, log=name + '.log', log_sha256=sha(logdir / (name + '.log')))
        if cleanup is not None:
            row['owned_timeout_cleanup'] = dict(exit_code=cleanup.returncode,
                stdout=cleanup.stdout.decode('utf-8', errors='replace'),
                stderr=cleanup.stderr.decode('utf-8', errors='replace'))
        if require_tests:
            row['tests_started'] = tests_run
        results.append(row)
        save(logdir / (name + '.receipt.json'), row)
        print(json.dumps(row), flush=True)
        if timed_out or exit_code or (require_tests and tests_run == 0):
            raise RuntimeError(name + ' failed; retained original log and receipt')
        return raw

    try:
        if sha(PROFILE) != PROFILE_SHA:
            raise RuntimeError('frozen profile hash mismatch')
        m8_path, m11_path = OUT / 'm8-freeze.json', OUT / 'm11-implementation.json'
        m8 = json.loads(m8_path.read_text(encoding='utf-8'))
        m11 = json.loads(m11_path.read_text(encoding='utf-8'))
        expected = {row['path']: row['after_sha256'] for row in m8['files']}
        expected.update(m11['source_sha256'])
        bindings_match = all(before.get(name) == digest for name, digest in expected.items())
        save(logdir / 'owner-bindings.json', dict(all_owner_bindings_match=bindings_match,
             tested_source_count=len(before), owner_source_sha256=expected,
             m8_freeze_sha256=sha(m8_path), m11_implementation_sha256=sha(m11_path),
             runner_archive_sha256=sha(logdir / 'runner.py')))
        if not bindings_match:
            raise RuntimeError('source does not match frozen module owners')
        for name, executable, options in (('go-version', GO, env), ('race-go-version', RACE_GO, race_env)):
            raw = check(name, executable, ['version'], 30, options)
            versions.append({'name': name, 'output': raw.strip()})
            if not re.search(r'\bgo1\.27\.4\b', raw):
                raise RuntimeError(name + ' is not audited Go1.27.4')
        raw = check('gcc-version', GCC / 'bin/gcc.exe', ['--version'], 30, race_env)
        versions.append({'name': 'gcc-version', 'output': raw.strip()})
        if '16.2.0' not in raw:
            raise RuntimeError('unexpected gcc toolchain')
        for name, executable, arguments, timeout, race in planned:
            arguments = [x.replace('__ATTEMPT__', str(logdir)) for x in arguments]
            check(name, executable, arguments, timeout, race_env if race else env, require_tests=race)
    except Exception as exc:
        error = repr(exc)
    finally:
        after = inventory(baseline)
        save(logdir / 'tested-source-after.json', after)
        binary = logdir / 'gateway.exe'
        stable = before == after
        profile_unchanged = sha(PROFILE) == PROFILE_SHA
        passed = (error is None and stable and profile_unchanged and
                  len(results) == len(planned) + 3 and
                  all(x['exit_code'] == 0 and not x['timed_out'] for x in results))
        receipt = dict(at_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
                       state='PASS' if passed else 'FAIL', all_checks_pass=passed,
                       error=error, checks=results, toolchains=versions,
                       source=str(ROOT), source_sha256=after,
                       source_stable_during_checks=stable,
                       source_inventory_scope='accepted baseline map plus all Go files in internal/cache and internal/api',
                       changed_existing_files=[n for n in baseline if before.get(n) != baseline[n]],
                       new_source_files=sorted(set(before) - set(baseline)),
                       binary=str(binary), binary_sha256=sha(binary) if binary.is_file() else None,
                       frozen_profile=str(PROFILE), frozen_profile_sha256=PROFILE_SHA,
                       frozen_profile_unchanged=profile_unchanged,
                       runner_sha256=sha(logdir / 'runner.py'), services_started=False,
                       real_model_evaluated=False,
                       race_note='Audited ASCII Go1.27.4/gcc16 environment and prior fixed-image compatibility flags; no test assertion weakening.')
        save(logdir / 'checks.json', receipt)
        if passed:
            save(logdir / 'QUALIFIED.json', receipt)
            qualified = OUT / 'QUALIFIED.json'
            if qualified.exists():
                with (logdir / 'previous-top-level-QUALIFIED.json').open('xb') as stream:
                    stream.write(qualified.read_bytes())
            pending = OUT / ('QUALIFIED.pending-' + args.attempt + '.json')
            save(pending, receipt)
            os.replace(pending, qualified)
        print(json.dumps({k: receipt[k] for k in ('state', 'error', 'all_checks_pass', 'binary_sha256',
                                                 'source_stable_during_checks')}, ensure_ascii=False), flush=True)
    return 0 if passed else 1


if __name__ == '__main__':
    sys.exit(main())
