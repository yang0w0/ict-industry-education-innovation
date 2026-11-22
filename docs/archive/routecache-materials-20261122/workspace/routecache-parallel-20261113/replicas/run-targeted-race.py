"""Run only existing lifecycle/ownership tests, inside an explicit machine window."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from native_probe import ROOT, save, window


def main(label):
    grant = window('targeted-go-race')
    out = ROOT / 'runs' / label
    out.mkdir(parents=True, exist_ok=False)
    # Reuse the installed toolchain read-only; write generated files only here.
    bootstrap = ROOT.parents[1] / 'tools/go127/bin/go.exe'
    goroot = Path(subprocess.check_output([str(bootstrap), 'env', 'GOROOT'], cwd=ROOT / 'source', text=True).strip())
    gcc = Path(ROOT.anchor) / 'routecache-audit-gcc16-20261111'
    temporary = out / 'temp'
    temporary.mkdir()
    cache = ROOT / 'go-race-cache'
    cache.mkdir(exist_ok=True)
    env = dict(os.environ, GOTOOLCHAIN='local', GOENV='off', GOWORK='off', GOROOT=str(goroot),
        CGO_ENABLED='1', GOMAXPROCS='4', GOOS='windows', GOARCH='amd64', GOAMD64='v1',
        GOCACHE=str(cache), GOTMPDIR=str(temporary), TEMP=str(temporary), TMP=str(temporary),
        CC=str(gcc / 'bin/gcc.exe').replace('\\', '/') + ' -B' + str(gcc / 'lib/gcc/x86_64-w64-mingw32/16.2.0').replace('\\', '/') + '/'
           + ' -B' + str(gcc / 'x86_64-w64-mingw32/lib').replace('\\', '/') + '/',
        PATH=str(gcc / 'bin') + os.pathsep + os.environ['PATH'])
    command = [str(goroot / 'bin/go.exe'), 'test', '-race', './internal/cache',
               '-run', '^TestSemantic(Lifecycle|EvictionCycle|EvictionEligible)', '-count=3', '-timeout=4m',
               '-ldflags=-extldflags=-Wl,--disable-dynamicbase,--disable-high-entropy-va,--image-base,0x140000000']
    state = dict(state='ACTIVE', pid=os.getpid(), root=str(out), scope='targeted-go-race', grant=grant)
    (ROOT / 'performance-window.json').write_text(json.dumps(state, indent=2), encoding='utf-8')
    began = time.monotonic()
    try:
        with (out / 'race.log').open('xb') as log:
            result = subprocess.run(command, cwd=ROOT / 'source', env=env, stdout=log, stderr=subprocess.STDOUT,
                                    creationflags=subprocess.CREATE_NO_WINDOW, timeout=300)
        receipt = dict(passed=result.returncode == 0, exit_code=result.returncode, command=command,
                       seconds=time.monotonic() - began, baseline=json.loads((ROOT / 'BASELINE.json').read_text()),
                       scope='Existing single-process local gate/heat/Reset and owner-filter race only; not shared mode')
        save(out / 'RESULT.json', receipt)
        print(json.dumps(receipt))
        sys.exit(result.returncode)
    finally:
        state.update(state='RELEASED', released_unix=time.time())
        (ROOT / 'performance-window.json').write_text(json.dumps(state, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main(sys.argv[1])
