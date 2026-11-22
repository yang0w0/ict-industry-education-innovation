"""Recover only receipt-bound surviving children after controller cleanup failed."""
import argparse
import ctypes
import datetime as dt
import json
import os
from pathlib import Path
import subprocess
from ctypes import wintypes
import harness as h
from console_control_v5 import interrupt_owned_console

parser=argparse.ArgumentParser();parser.add_argument('--folder',required=True);args=parser.parse_args()
folder=(h.OUT/args.folder).resolve();assert folder.is_relative_to((h.OUT/'epoch-v5').resolve()) and folder.name.startswith('dependencies-t')
started=json.loads((folder/'started.json').read_text(encoding='utf-8'));pids=[x['pid'] for x in started]
predicate=' OR '.join(f'ProcessId={pid}' for pid in pids)
script="[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false); @(Get-CimInstance Win32_Process -Filter '"+predicate+"' | ForEach-Object { [pscustomobject]@{pid=$_.ProcessId;image=$_.ExecutablePath;command_line=$_.CommandLine;created=$_.CreationDate.ToUniversalTime().ToString('o')} }) | ConvertTo-Json -Compress"
probe=subprocess.run(['powershell','-NoProfile','-Command',script],capture_output=True,encoding='utf-8-sig',timeout=60,creationflags=subprocess.CREATE_NO_WINDOW)
assert probe.returncode==0,probe.stderr
live=json.loads(probe.stdout) if probe.stdout.strip() else [];live=[live] if isinstance(live,dict) else live
live={x['pid']:x for x in live}
begin=dt.datetime.strptime(folder.name.rsplit('-',1)[1],'%Y%m%dT%H%M%S%fZ').replace(tzinfo=dt.timezone.utc).timestamp()-2
end=(folder/'started.json').stat().st_mtime+2
k=ctypes.WinDLL('kernel32',use_last_error=True)
k.OpenProcess.argtypes=[wintypes.DWORD,wintypes.BOOL,wintypes.DWORD];k.OpenProcess.restype=wintypes.HANDLE
k.WaitForSingleObject.argtypes=[wintypes.HANDLE,wintypes.DWORD];k.WaitForSingleObject.restype=wintypes.DWORD
k.GetExitCodeProcess.argtypes=[wintypes.HANDLE,ctypes.POINTER(wintypes.DWORD)]
k.TerminateProcess.argtypes=[wintypes.HANDLE,wintypes.UINT];k.CloseHandle.argtypes=[wintypes.HANDLE]
k.GetProcessTimes.argtypes=[wintypes.HANDLE,ctypes.POINTER(wintypes.FILETIME),ctypes.POINTER(wintypes.FILETIME),ctypes.POINTER(wintypes.FILETIME),ctypes.POINTER(wintypes.FILETIME)]
rows=[]
for item in reversed(started):
    pid=item['pid'];actual=live.get(pid)
    if actual is None:rows.append(dict(role=item['role'],pid=pid,already_exited=True));continue
    assert os.path.samefile(actual['image'],item['command'][0])
    assert actual['command_line']==subprocess.list2cmdline(item['command']),actual
    created=dt.datetime.fromisoformat(actual['created']).timestamp();assert begin<=created<=end
    handle=k.OpenProcess(0x1000|0x100000|0x0001,False,pid);assert handle
    try:
        times=[wintypes.FILETIME() for _ in range(4)]
        assert k.GetProcessTimes(handle,*(ctypes.byref(value) for value in times))
        native_created=((times[0].dwHighDateTime<<32)|times[0].dwLowDateTime)/10000000-11644473600
        assert abs(native_created-created)<.01,'process identity changed after CIM verification'
        code=wintypes.DWORD();assert k.GetExitCodeProcess(handle,ctypes.byref(code))
        signal=None;forced=False
        if code.value==259:
            signal=interrupt_owned_console(pid)
            if k.WaitForSingleObject(handle,18000)==258:
                assert k.TerminateProcess(handle,1);forced=True;assert k.WaitForSingleObject(handle,5000)==0
        assert k.GetExitCodeProcess(handle,ctypes.byref(code))
        rows.append(dict(role=item['role'],pid=pid,identity=actual,verified_image_command_creation=True,
            interrupt_helper_exit=signal,forced=forced,exit_code=code.value))
    finally:k.CloseHandle(handle)
h.save(folder/'closed-recovery.json',dict(original_controller='interrupt helper startup exceeded legacy5s timeout',recovered=rows,
    at_utc=dt.datetime.now(dt.timezone.utc).isoformat(),unrelated_processes_touched=False))
print(json.dumps(dict(recovered=rows)))
