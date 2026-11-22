"""Single-use ticket-bound observation entry; no build/test commands."""
import sys
from native_controller import prepare,run
if __name__=='__main__':
    if sys.argv[1:]==['prepare']:prepare();print('prepared; no services/HTTP started')
    else:assert sys.argv[1:]==['run'];raise SystemExit(run())
