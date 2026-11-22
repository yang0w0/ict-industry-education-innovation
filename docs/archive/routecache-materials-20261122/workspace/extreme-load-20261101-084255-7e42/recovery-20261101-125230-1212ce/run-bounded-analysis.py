"""Run the local capture analyzer in a Windows Job with a process memory limit."""
import ctypes
from ctypes import wintypes
import json
from pathlib import Path
import subprocess
import sys
import time

class Basic(ctypes.Structure):
    _fields_ = [('PerProcessUserTimeLimit', ctypes.c_longlong), ('PerJobUserTimeLimit', ctypes.c_longlong),
                ('LimitFlags', wintypes.DWORD), ('MinimumWorkingSetSize', ctypes.c_size_t),
                ('MaximumWorkingSetSize', ctypes.c_size_t), ('ActiveProcessLimit', wintypes.DWORD),
                ('Affinity', ctypes.c_size_t), ('PriorityClass', wintypes.DWORD), ('SchedulingClass', wintypes.DWORD)]
class IO(ctypes.Structure):
    _fields_ = [(x, ctypes.c_ulonglong) for x in ('ReadOperationCount', 'WriteOperationCount', 'OtherOperationCount',
                                                  'ReadTransferCount', 'WriteTransferCount', 'OtherTransferCount')]
class Extended(ctypes.Structure):
    _fields_ = [('BasicLimitInformation', Basic), ('IoInfo', IO), ('ProcessMemoryLimit', ctypes.c_size_t),
                ('JobMemoryLimit', ctypes.c_size_t), ('PeakProcessMemoryUsed', ctypes.c_size_t), ('PeakJobMemoryUsed', ctypes.c_size_t)]

def main():
    if len(sys.argv) != 3:
        raise SystemExit('usage: run_bounded_analysis.py CAPTURE_RUN_DIR OUTPUT_JSON')
    run, out = Path(sys.argv[1]), Path(sys.argv[2])
    analyzer = Path(__file__).with_name('analyze_native_capture.py')
    capture = run / 'native-stack/native-capture'
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateJobObjectW.restype = wintypes.HANDLE
    kernel.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    job = kernel.CreateJobObjectW(None, None)
    if not job:
        raise ctypes.WinError(ctypes.get_last_error())
    limits = Extended()
    limits.BasicLimitInformation.LimitFlags = 0x100 | 0x2000
    limits.ProcessMemoryLimit = 256 * 1024 * 1024
    if not kernel.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
        raise ctypes.WinError(ctypes.get_last_error())
    args = [sys.executable, str(analyzer), '--capture', str(capture / 'native-events.jsonl.gz'), '--summary',
            str(capture / 'capture-summary.json'), '--stages', str(run / 'events.jsonl'), '--output', str(out)]
    started = time.monotonic()
    proc = subprocess.Popen(args)
    try:
        if not kernel.AssignProcessToJobObject(job, wintypes.HANDLE(proc._handle)):
            proc.kill()
            proc.wait()
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            rc = proc.wait(timeout=130)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
            rc = 'timeout'
    finally:
        kernel.CloseHandle(job)
    if not out.exists():
        with out.open('x', encoding='utf-8') as f:
            json.dump({'complete': False, 'error': 'analyzer process failed before writing result',
                       'returncode': rc, 'events_processed': None, 'raw_bytes_processed': None,
                       'last_sequence': None}, f)
    print(json.dumps({'returncode': rc, 'elapsed_seconds': round(time.monotonic()-started, 3),
                      'process_memory_limit_bytes': limits.ProcessMemoryLimit, 'output': str(out)}))
    if rc != 0:
        raise SystemExit(1)

if __name__ == '__main__':
    main()
