"""Bounded console signalling without the legacy five-second Python startup limit."""
import subprocess
import sys

CODE="""import ctypes,sys,time
k=ctypes.WinDLL('kernel32',use_last_error=True)
Handler=ctypes.WINFUNCTYPE(ctypes.c_bool,ctypes.c_uint)
h=Handler(lambda event: True)
k.FreeConsole()
if not k.AttachConsole(int(sys.argv[1])): sys.exit(2)
k.SetConsoleCtrlHandler(h,True)
ok=k.GenerateConsoleCtrlEvent(1,0)
time.sleep(.15)
k.FreeConsole()
sys.exit(0 if ok else 3)
"""

def interrupt_owned_console(pid):
    try:
        result=subprocess.run([sys.executable,'-c',CODE,str(pid)],stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW,timeout=30)
        return result.returncode
    except subprocess.TimeoutExpired:return 124
