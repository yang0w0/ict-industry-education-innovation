import json
from pathlib import Path

for proc in Path('/proc').iterdir():
    if not proc.name.isdigit():
        continue
    try:
        args = proc.joinpath('cmdline').read_bytes().decode().split('\0')
        if not any(x in {'18191', '18192'} for x in args):
            continue
        safe = []
        hide = False
        for arg in args:
            if hide:
                safe.append('<redacted>')
                hide = False
            elif any(x in arg.lower() for x in ['password', 'api-key', 'api_key', 'secret', 'token']):
                safe.append(arg.split('=')[0] + '=<redacted>')
                hide = '=' not in arg
            else:
                safe.append(arg)
        env = dict(x.split('=', 1) for x in proc.joinpath('environ').read_bytes().decode().split('\0') if '=' in x)
        print(json.dumps({'pid': proc.name, 'args': safe, 'threads': {k: v for k, v in env.items() if k in ['OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'RAYON_NUM_THREADS']}}))
    except (OSError, UnicodeError):
        continue
