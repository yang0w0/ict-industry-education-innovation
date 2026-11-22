"""Suspended-start Windows Job with retained root handle; no work on import."""
import ctypes as c
from ctypes import wintypes as w
import subprocess,time
K=c.WinDLL('kernel32',use_last_error=True);N=c.WinDLL('ntdll')
S=c.c_size_t
class Basic(c.Structure):_fields_=[('process_time',c.c_longlong),('job_time',c.c_longlong),('flags',w.DWORD),('min_ws',S),('max_ws',S),('active_limit',w.DWORD),('affinity',S),('priority',w.DWORD),('scheduling',w.DWORD)]
class IO(c.Structure):_fields_=[(x,c.c_ulonglong) for x in ('read_ops','write_ops','other_ops','read_bytes','write_bytes','other_bytes')]
class Extended(c.Structure):_fields_=[('basic',Basic),('io',IO),('process_memory',S),('job_memory',S),('peak_process_memory',S),('peak_job_memory',S)]
class Accounting(c.Structure):_fields_=[('user',c.c_longlong),('kernel',c.c_longlong),('period_user',c.c_longlong),('period_kernel',c.c_longlong),('page_faults',w.DWORD),('total',w.DWORD),('active',w.DWORD),('terminated',w.DWORD)]
class FT(c.Structure):_fields_=[('lo',w.DWORD),('hi',w.DWORD)]
K.CreateJobObjectW.argtypes=[c.c_void_p,w.LPCWSTR];K.CreateJobObjectW.restype=w.HANDLE
K.SetInformationJobObject.argtypes=[w.HANDLE,c.c_int,c.c_void_p,w.DWORD];K.SetInformationJobObject.restype=w.BOOL
K.QueryInformationJobObject.argtypes=[w.HANDLE,c.c_int,c.c_void_p,w.DWORD,c.c_void_p];K.QueryInformationJobObject.restype=w.BOOL
K.AssignProcessToJobObject.argtypes=[w.HANDLE,w.HANDLE];K.AssignProcessToJobObject.restype=w.BOOL
K.TerminateJobObject.argtypes=[w.HANDLE,w.UINT];K.TerminateJobObject.restype=w.BOOL
K.CloseHandle.argtypes=[w.HANDLE];K.GetCurrentProcess.restype=w.HANDLE
K.GetProcessAffinityMask.argtypes=[w.HANDLE,c.POINTER(S),c.POINTER(S)];K.GetProcessAffinityMask.restype=w.BOOL
K.GetProcessTimes.argtypes=[w.HANDLE,c.POINTER(FT),c.POINTER(FT),c.POINTER(FT),c.POINTER(FT)];K.GetProcessTimes.restype=w.BOOL
N.NtResumeProcess.argtypes=[w.HANDLE];N.NtResumeProcess.restype=c.c_long
def checked(ok):
    if not ok:raise c.WinError(c.get_last_error())
class Owned:
    def __init__(self,argv,cwd,env,log,console=False):
        self.job=K.CreateJobObjectW(None,None);checked(self.job);self.p=None;self.forced=False
        allowed=S();system=S();checked(K.GetProcessAffinityMask(K.GetCurrentProcess(),c.byref(allowed),c.byref(system)))
        bits=[1<<i for i in range(8*c.sizeof(S)) if allowed.value&(1<<i)][:2]
        info=Extended();info.basic.flags=0x2000|0x200|0x10;info.basic.affinity=sum(bits);info.job_memory=2*2**30
        checked(K.SetInformationJobObject(self.job,9,c.byref(info),c.sizeof(info)))
        self.limits=dict(cores=len(bits),affinity=sum(bits),job_private_memory_limit=info.job_memory,suspended_before_assignment=True)
        try:
            flags=0x4|(subprocess.CREATE_NEW_CONSOLE if console else subprocess.CREATE_NO_WINDOW)
            startup=subprocess.STARTUPINFO();startup.dwFlags|=subprocess.STARTF_USESHOWWINDOW;startup.wShowWindow=0
            self.p=subprocess.Popen(argv,cwd=cwd,env=env,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,creationflags=flags,startupinfo=startup)
            checked(K.AssignProcessToJobObject(self.job,int(self.p._handle)))
            birth,exit,kernel,user=FT(),FT(),FT(),FT();checked(K.GetProcessTimes(int(self.p._handle),c.byref(birth),c.byref(exit),c.byref(kernel),c.byref(user)))
            self.creation_filetime=(birth.hi<<32)|birth.lo
            code=N.NtResumeProcess(int(self.p._handle))
            if code!=0:raise RuntimeError(('NtResumeProcess',code))
        except BaseException:
            if self.p is not None:self.p.kill();self.p.wait(timeout=10)
            K.CloseHandle(self.job);self.job=None;raise
    def account(self):
        a=Accounting();checked(K.QueryInformationJobObject(self.job,1,c.byref(a),c.sizeof(a),None))
        e=Extended();checked(K.QueryInformationJobObject(self.job,9,c.byref(e),c.sizeof(e),None))
        return dict(total_processes=a.total,active_processes=a.active,terminated_processes=a.terminated,cpu_user_seconds=a.user/1e7,cpu_kernel_seconds=a.kernel/1e7,peak_private_memory_bytes=e.peak_job_memory)
    def wait(self,seconds):
        try:return self.p.wait(timeout=seconds)
        except subprocess.TimeoutExpired:self.forced=True;checked(K.TerminateJobObject(self.job,124));self.p.wait(timeout=10);raise
    def close(self):
        before=self.account();deadline=time.monotonic()+3
        while before['active_processes'] and time.monotonic()<deadline:
            time.sleep(.05);before=self.account()
        if before['active_processes']:
            self.forced=True;checked(K.TerminateJobObject(self.job,125));self.p.wait(timeout=10)
        after=self.account();out=dict(pid=self.p.pid,creation_filetime=self.creation_filetime,exit_code=self.p.poll(),forced=self.forced,job_before=before,job_after=after,limits=self.limits)
        K.CloseHandle(self.job);self.job=None;return out
