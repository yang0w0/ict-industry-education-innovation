"""Same audited ownership kernel, separate source/commands/scope; preparation starts nothing."""
import time
ENTRY_WALL,ENTRY_MONO=time.time(),time.monotonic()
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
BASE=HERE/'controller-kernel'
sys.path.insert(0,str(BASE))
import controller as common
from protocol import read,checked,require,sha


def verify(root,hash_bank=False):
    for name,want in read(HERE/'FILES-SHA256.json').items():
        target=(HERE/name).resolve()
        require(target.is_relative_to(HERE.resolve()),'package escape')
        require(sha(target)==want,'qualification package drift: '+name)
    binding,plan=read(HERE/'BINDINGS.json'),read(HERE/'PLAN.json')
    require(Path(binding['coordinator_registration']['path']).resolve()==(HERE.parent/'delegated-window.json').resolve(),
            'missing/wrong read-only coordinator registration')
    for record in binding['external_files'].values():checked(record)
    expected=read(HERE/'delivery/FILES-SHA256.json')
    require({p.relative_to(HERE/'source').as_posix() for p in (HERE/'source').rglob('*') if p.is_file()}==set(expected),
            'unsealed/missing private source file')
    for name,want in expected.items():require(sha(HERE/'source'/name)==want,'private source drift: '+name)
    require(binding['binaries']['gateway.exe'] is None,'new-source gateway must not borrow891 binary')
    return binding,plan,{'parent891':'REFERENCE_ONLY','new_source_controls':'NOT_RUN_UNTIL_THIS_TICKET',
        'public_E2E':'NOT_RUN','race':'NOT_RUN','full_Go_vet':'NOT_RUN'}


if __name__=='__main__':
    common.ROOT=HERE
    common.ENTRY_WALL,common.ENTRY_MONO=ENTRY_WALL,ENTRY_MONO
    common.verify_package=verify
    raise SystemExit(common.main())
