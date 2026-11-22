"""Run one named offline build/test check with isolated bounded cache and receipts."""
from pathlib import Path
from datetime import datetime, timezone
import argparse
import hashlib
import json
import os
import subprocess
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('name')
    parser.add_argument('--race', action='store_true')
    parser.add_argument('go_args', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if not args.name.replace('-', '').replace('_', '').isalnum():
        raise ValueError('Receipt name must be a simple identifier')
    worktree = Path((HERE / 'WORKSPACE.txt').read_text(encoding='utf-8').strip())
    receipt = json.loads((ROOT / 'dg22-parser-pair-20261105/prepare/build-receipt.json').read_text(encoding='utf-8-sig'))
    compiler = Path(receipt['compiler']['path'])
    assert hashlib.sha256(compiler.read_bytes()).hexdigest() == receipt['compiler']['sha256']
    env = dict(os.environ, GOENV='off', GOWORK='off', GOPROXY='off', GOSUMDB='off', GOTOOLCHAIN='local',
               CGO_ENABLED='1' if args.race else '0', GOMAXPROCS='4', GOFLAGS='-mod=readonly')
    env['GOCACHE'] = str(HERE / 'scratch/go-cache')
    env['GOTMPDIR'] = str(HERE / 'scratch/go-tmp')
    Path(env['GOCACHE']).mkdir(parents=True, exist_ok=True)
    Path(env['GOTMPDIR']).mkdir(parents=True, exist_ok=True)
    if args.race:
        env['CC'] = 'gcc'
    command = [str(compiler)] + args.go_args
    if not args.go_args or args.go_args[0] not in ('test', 'build', 'run', 'version', 'env'):
        raise ValueError('Only offline Go checks are allowed')
    started = time.perf_counter()
    log = HERE / 'validation' / (args.name + '.log')
    log.parent.mkdir(exist_ok=True)
    with log.open('wb') as output:
        process = subprocess.run(command, cwd=worktree, env=env, stdout=output, stderr=subprocess.STDOUT, timeout=600)
    result = {'command': command, 'cwd': str(worktree), 'exit_code': process.returncode,
              'elapsed_seconds': time.perf_counter() - started,
              'at_utc': datetime.now(timezone.utc).isoformat(),
              'race_requested': args.race, 'CGO_ENABLED': env['CGO_ENABLED'],
              'GOCACHE': env['GOCACHE'], 'GOTMPDIR': env['GOTMPDIR'],
              'compiler_sha256': receipt['compiler']['sha256'],
              'log': str(log), 'log_sha256': hashlib.sha256(log.read_bytes()).hexdigest(),
              'performance_load': 'NOT_RUN', 'new_charge_seconds': 0}
    (log.with_suffix('.json')).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False))
    print(log.read_text(encoding='utf-8', errors='replace')[-7000:])
    raise SystemExit(process.returncode)


if __name__ == '__main__':
    main()
