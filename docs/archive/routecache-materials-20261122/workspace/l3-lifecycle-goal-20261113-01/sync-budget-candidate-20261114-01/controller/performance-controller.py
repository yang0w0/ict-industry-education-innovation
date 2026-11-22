"""New native-path draft; no execution until same-build admission and a new ticket."""
import time
ENTRY_WALL,ENTRY_MONO=time.time(),time.monotonic()
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'controller-kernel'))
sys.path.insert(0,str(ROOT/'controller-kernel/support'))
import controller as common
import owned_job
from native_engine import NativeEngine
from sync_contract import verify_package
from protocol import require

if __name__=='__main__':
    common.ROOT=ROOT
    common.ENTRY_WALL,common.ENTRY_MONO=ENTRY_WALL,ENTRY_MONO
    common.verify_package=verify_package
    owned_job.Engine=NativeEngine
    if len(sys.argv)>1 and sys.argv[1]=='run':
        _,_,gates=verify_package(ROOT)
        require(gates['entry_admitted'],'New90002 public/candidate400/full-CFG admission pending; no window may start')
    raise SystemExit(common.main())
