"""Reuse actual component Job kernel; additionally bound native child file logs."""
from pathlib import Path
from owned_job import Engine as BaseEngine
from protocol import require

def native_log_bytes(out,limit_mib):
    total=0
    for path in Path(out).rglob('*.log'):
        try:
            require(path.resolve().is_relative_to(Path(out).resolve()),'native log path escape')
            total+=path.stat().st_size
        except FileNotFoundError:continue
    require(total<=limit_mib*1024**2,'native file-log budget exceeded')
    return total

class NativeEngine(BaseEngine):
    def __init__(self,root,out,env,expires,limits,lease_check,budget=None):
        def native_guard():
            lease_check()
            count=native_log_bytes(out,limits['log_mib'])
            self.peak['native_log_file_bytes']=max(self.peak.get('native_log_file_bytes',0),count)
        super().__init__(root,out,env,expires,limits,native_guard,budget=budget)
