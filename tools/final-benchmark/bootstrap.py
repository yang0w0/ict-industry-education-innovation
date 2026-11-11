"""Install the pinned benchmark environment into an explicitly supplied absolute path."""
import argparse
from pathlib import Path
import subprocess
import sys
import venv


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--venv',type=Path,required=True)
    p.add_argument('--wheelhouse',type=Path)
    args=p.parse_args()
    if not (3,11)<=sys.version_info[:2]<(3,14):
        raise ValueError('AIPerf 0.13.0 requires Python 3.11 through 3.13; prefer 3.12')
    if not args.venv.is_absolute() or args.venv.exists():
        raise ValueError('Use a new absolute environment directory')
    venv.EnvBuilder(with_pip=True).create(args.venv)
    python=args.venv/('Scripts/python.exe' if sys.platform=='win32' else 'bin/python')
    command=[str(python),'-m','pip','install','-r',str(Path(__file__).resolve().with_name('requirements.lock.txt'))]
    if args.wheelhouse:
        if not args.wheelhouse.is_absolute():
            raise ValueError('Wheelhouse path must be absolute')
        command+=['--no-index','--find-links',str(args.wheelhouse)]
    subprocess.run(command,check=True)
    subprocess.run([str(python),'-m','pip','check'],check=True)
    print('Environment installed. Run bench.py plan --native-parse, then selfcheck.py.')


if __name__=='__main__':
    main()
