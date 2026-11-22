"""Run the repository's standard regression suite with owned hidden processes."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys

root = Path(__file__).resolve().parent
repo = Path(sys.argv[1]).resolve()
mock = Path(sys.argv[2]).resolve()
shutil.copy2(mock, root/'mock.exe')
assert hashlib.sha256(mock.read_bytes()).digest() == hashlib.sha256((root/'mock.exe').read_bytes()).digest()
sys.path.insert(0,str(repo/'tests'/'tail-opt'))
import run_all_isolated as suite

handles = []
def spawn(cmd, log_path, env):
    log_path.parent.mkdir(parents=True,exist_ok=True)
    handle=log_path.open('w',encoding='utf-8')
    handles.append(handle)
    merged=os.environ.copy()
    merged.update(env)
    return subprocess.Popen(cmd,cwd=repo,env=merged,stdout=handle,stderr=subprocess.STDOUT,
        creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)|getattr(subprocess,'CREATE_NEW_PROCESS_GROUP',0))
suite.base.spawn=spawn
sys.argv=['run_all_isolated.py','--binaries',str(root),'--out',str(root/'functional')]
try:
    suite.main()
finally:
    for handle in handles:
        handle.close()
