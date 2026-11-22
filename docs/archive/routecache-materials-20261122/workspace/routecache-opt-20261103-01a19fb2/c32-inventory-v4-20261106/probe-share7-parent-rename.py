"""Reproduce the original bounded share7 Windows rename isolation experiment.

Each target contains one byte and one empty child directory. No automatic
retry, services, inventories of historical roots or ledger actions occur.
"""
from pathlib import Path
import tempfile,sys,json
BASE=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(BASE))
import storage_inventory_v4 as scanner

def probe():
    rows=[]
    with tempfile.TemporaryDirectory(prefix='rename-probe-',dir=Path(__file__).resolve().parent) as temp:
        root=Path(temp)
        for mode in ('directory_handle','file_handle','parent_directory_handle','child_directory_handle'):
            target=root/mode;target.mkdir();(target/'file').write_bytes(b'x');(target/'child').mkdir()
            opened={'directory_handle':target,'file_handle':target/'file',
                    'parent_directory_handle':root,'child_directory_handle':target/'child'}[mode]
            kernel=scanner._kernel();handle=scanner._open(kernel,opened,enumerate_directory=mode!='file_handle')
            try:
                try:target.rename(target.with_name(mode+'-renamed'));outcome=dict(completed=True)
                except OSError as error:outcome=dict(completed=False,winerror=error.winerror,error=repr(error))
            finally:kernel.CloseHandle(handle)
            rows.append(dict(mode=mode,**outcome))
    return rows

if __name__=='__main__':print(json.dumps(probe()))
