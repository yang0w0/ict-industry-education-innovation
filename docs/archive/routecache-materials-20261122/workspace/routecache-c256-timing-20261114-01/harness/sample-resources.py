import ctypes as c,json,sys,time
from ctypes import wintypes as w
from pathlib import Path
r=Path(sys.argv[1]).resolve()
k=c.WinDLL('kernel32',use_last_error=True);ps=c.WinDLL('psapi',use_last_error=True)
k.OpenProcess.argtypes=[w.DWORD,w.BOOL,w.DWORD];k.OpenProcess.restype=w.HANDLE
k.CloseHandle.argtypes=[w.HANDLE]
class FT(c.Structure):_fields_=[('lo',w.DWORD),('hi',w.DWORD)]
class MEM(c.Structure):_fields_=[('cb',w.DWORD),('faults',w.DWORD),('peak',c.c_size_t),('rss',c.c_size_t),('qpp',c.c_size_t),('qpu',c.c_size_t),('qnp',c.c_size_t),('qnu',c.c_size_t),('page',c.c_size_t),('peakpage',c.c_size_t),('private',c.c_size_t)]
k.GetProcessTimes.argtypes=[w.HANDLE,c.POINTER(FT),c.POINTER(FT),c.POINTER(FT),c.POINTER(FT)]
ps.GetProcessMemoryInfo.argtypes=[w.HANDLE,c.POINTER(MEM),w.DWORD]
val=lambda x:(x.hi<<32)|x.lo
deadline=time.monotonic()+360
with (r/'resources.jsonl').open('x',encoding='utf-8') as f:
    while time.monotonic()<deadline and not (r/'execution.json').exists():
        rows=[]
        try:items=json.loads((r/'processes.json').read_text('utf-8'))
        except (OSError,ValueError):items=[]
        for item in items:
            h=k.OpenProcess(0x1000|0x10,False,item['pid'])
            if not h:continue
            try:
                birth,exit,kern,user=FT(),FT(),FT(),FT();mem=MEM();mem.cb=c.sizeof(mem)
                times=bool(k.GetProcessTimes(h,c.byref(birth),c.byref(exit),c.byref(kern),c.byref(user)))
                memory=bool(ps.GetProcessMemoryInfo(h,c.byref(mem),c.sizeof(mem)))
                rows.append(dict(name=item['name'],pid=item['pid'],creation_filetime=val(birth) if times else None,rss=mem.rss if memory else None,private_bytes=mem.private if memory else None,cpu_user_seconds=val(user)/1e7 if times else None,cpu_kernel_seconds=val(kern)/1e7 if times else None))
            finally:k.CloseHandle(h)
        f.write(json.dumps(dict(unix=time.time(),processes=rows))+'\n');f.flush();time.sleep(1)
