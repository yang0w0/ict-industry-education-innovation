"""P06-only single Go invocation. Do not run this preparation-stage runner.

The routing fixture source is materialized into a fresh private candidate copy;
the product author's public source is never edited. No network/service startup.
"""
from __future__ import annotations

import time
RUNNER_STARTED_UNIX = time.time()
RUNNER_STARTED_MONOTONIC = time.monotonic()
MONOTONIC_DEADLINE = None
import argparse
import ctypes
from ctypes import wintypes
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PUBLIC_SOURCE = ROOT.parents[2] / "answer" / "ordinary-lifecycle-candidate-01" / "source"
CANDIDATE_ROOT = PUBLIC_SOURCE.parent
ORD_TESTS = ["TestOrdinaryLifecycleORD01", "TestOrdinaryLifecycleORD02", "TestOrdinaryLifecycleOracleNegativeControls"]
M3_TESTS = ["TestResponseCleanupClosesNormalEOFOnlyOnce", "TestResponseBackgroundReaderDrainHasCleanupDeadline", "TestResponseCloseWithReaderNilUsesCloseSemantics", "TestResponseCloseDrainsRemainingBody", "TestResponseCloseIsSafeOnNil", "TestCloseInBackgroundDoesNotWaitForTrailer"]
COMMAND = ["test", "-mod=readonly", "-p", "1", "-parallel", "1", "-count=1", "-timeout=120s", "-json", "./internal/backend", "./internal/api", "-run", "^(" + "|".join(ORD_TESTS + M3_TESTS) + ")$"]
CREATE_SUSPENDED = 0x00000004  # Win32 flag, not a subprocess export.


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(131072), b""):
            digest.update(chunk)
    return digest.hexdigest()


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def remaining(deadline):
    wall = deadline - time.time()
    return min(wall, MONOTONIC_DEADLINE - time.monotonic()) if MONOTONIC_DEADLINE is not None else wall


def owned(path):
    path = Path(path).resolve()
    require(path != ROOT and path.is_relative_to(ROOT), "destination outside fixture root")
    return path


def safe_relative(name):
    require("\\" not in name and "\x00" not in name, "noncanonical path separator/NUL")
    path = Path(name)
    require(bool(path.parts) and name == path.as_posix(), "empty/noncanonical manifest path")
    require(not path.is_absolute() and not path.drive and ".." not in path.parts, "unsafe manifest path")
    require(all(part not in ("", ".") and not part.endswith((" ", ".")) and not any(c in part for c in ':<>"|?*') for part in path.parts), "unsafe Windows path component")
    reserved = {"CON", "PRN", "AUX", "NUL", *["COM" + str(i) for i in range(1, 10)], *["LPT" + str(i) for i in range(1, 10)]}
    require(all(part.split(".")[0].upper() not in reserved for part in path.parts), "reserved Windows path component")
    return path


def reject_reparse(path):
    path = Path(path)
    for part in [path, *path.parents]:
        if part.exists():
            stat = part.lstat()
            require(not part.is_symlink() and not (getattr(stat, "st_file_attributes", 0) & 0x400), "reparse/symlink path refused")


def save(path, value):
    path = owned(path)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def verify_files(root, files):
    for name, info in files.items():
        expected = info if isinstance(info, str) else info["sha256"]
        require(sha(Path(root) / safe_relative(name)) == expected, "frozen file drift: " + name)


def resource_snapshot(path):
    class Memory(ctypes.Structure):
        _fields_ = [("dwLength", wintypes.DWORD), ("dwMemoryLoad", wintypes.DWORD)] + [(name, ctypes.c_uint64) for name in ["ullTotalPhys", "ullAvailPhys", "ullTotalPageFile", "ullAvailPageFile", "ullTotalVirtual", "ullAvailVirtual", "ullAvailExtendedVirtual"]]
    memory = Memory()
    memory.dwLength = ctypes.sizeof(memory)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GlobalMemoryStatusEx.argtypes = [ctypes.POINTER(Memory)]
    require(kernel.GlobalMemoryStatusEx(ctypes.byref(memory)), "memory snapshot unavailable")
    disk = shutil.disk_usage(path)
    return {"unix": time.time(), "volume_path": str(path), "disk_free_bytes": disk.free, "memory_available_bytes": memory.ullAvailPhys, "memory_total_bytes": memory.ullTotalPhys}


def resource_precheck(path, limits, copy_bytes, phase):
    required_fields = ["disk_free_bytes_min", "memory_available_bytes_min", "max_private_copy_bytes", "go_cache_growth_bytes_budget", "go_tmp_bytes_budget", "evidence_growth_bytes_budget", "return_free_disk_reserve_bytes"]
    require(all(isinstance(limits.get(k), int) and limits[k] > 0 for k in required_fields), "resource thresholds need explicit final request/grant freeze")
    require(copy_bytes <= limits["max_private_copy_bytes"], "copy exceeds signed resource budget")
    need = limits["return_free_disk_reserve_bytes"] + limits["go_cache_growth_bytes_budget"] + limits["go_tmp_bytes_budget"] + limits["evidence_growth_bytes_budget"] + copy_bytes
    snap = resource_snapshot(path)
    snap.update({"phase": phase, "remaining_planned_copy_bytes": copy_bytes, "required_free_disk_bytes": max(limits["disk_free_bytes_min"], need), "thresholds": limits})
    require(snap["disk_free_bytes"] >= snap["required_free_disk_bytes"], "insufficient disk/copy/cache/return reserve")
    require(snap["memory_available_bytes"] >= limits["memory_available_bytes_min"], "insufficient signed memory reserve")
    return snap


def affinity_precheck(limits):
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.GetCurrentProcess.restype = wintypes.HANDLE
    k.GetProcessAffinityMask.argtypes = [wintypes.HANDLE, ctypes.POINTER(ctypes.c_size_t), ctypes.POINTER(ctypes.c_size_t)]
    k.GetActiveProcessorGroupCount.restype = wintypes.WORD
    process, system = ctypes.c_size_t(), ctypes.c_size_t()
    require(k.GetActiveProcessorGroupCount() == 1, "multi-group CPU affinity is not supported by this frozen runner")
    require(k.GetProcessAffinityMask(k.GetCurrentProcess(), ctypes.byref(process), ctypes.byref(system)), "CPU affinity unavailable")
    mask = limits["job_cpu_affinity_mask"]
    require(isinstance(mask, int) and mask.bit_count() == 2 and mask & process.value == mask, "two signed logical CPUs unavailable")
    require(limits["job_memory_limit_bytes"] > 0 and limits["rss_sample_interval_ms"] >= 1000 and limits["runtime_guard_interval_ms"] >= 1000 and limits["go_test_log_bytes_budget"] > 0, "hard limits/monitor fields not frozen")
    return {"process_allowed_mask": process.value, "system_mask": system.value, "signed_job_mask": mask, "processor_groups": 1}


def actor_snapshot():
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.GetCurrentProcess.restype = wintypes.HANDLE
    handle = k.GetCurrentProcess()
    k.GetProcessTimes.argtypes = [wintypes.HANDLE, *([ctypes.POINTER(wintypes.FILETIME)] * 4)]
    created, exited, kernel, user = (wintypes.FILETIME() for _ in range(4))
    require(k.GetProcessTimes(handle, ctypes.byref(created), ctypes.byref(exited), ctypes.byref(kernel), ctypes.byref(user)), "actor creation/CPU identity unavailable")
    class Counters(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + [(name, ctypes.c_size_t) for name in ["PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage", "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage", "PrivateUsage"]]
    counters = Counters()
    counters.cb = ctypes.sizeof(counters)
    k.K32GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
    require(k.K32GetProcessMemoryInfo(handle, ctypes.byref(counters), ctypes.sizeof(counters)), "actor memory counters unavailable")
    number = lambda value: (value.dwHighDateTime << 32) | value.dwLowDateTime
    return {"pid": os.getpid(), "creation_filetime_100ns": number(created), "kernel_cpu_100ns": number(kernel), "user_cpu_100ns": number(user), "working_set_bytes": counters.WorkingSetSize, "peak_working_set_bytes": counters.PeakWorkingSetSize, "private_commit_bytes": counters.PrivateUsage, "outside_GoJob_commit_limit": True}


def bind_actor_affinity(limits):
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.GetCurrentProcess.restype = wintypes.HANDLE
    k.SetProcessAffinityMask.argtypes = [wintypes.HANDLE, ctypes.c_size_t]
    require(k.SetProcessAffinityMask(k.GetCurrentProcess(), limits["job_cpu_affinity_mask"]), "cannot bind runner actor to signed two-CPU mask")
    back = affinity_precheck(limits)
    require(back["process_allowed_mask"] == limits["job_cpu_affinity_mask"], "actor affinity readback mismatch")
    return {"affinity": back, "identity_and_cost": actor_snapshot()}


def tree_bytes(root):
    total = 0
    for path in Path(root).rglob("*"):
        try:
            info = path.stat()
        except FileNotFoundError:
            continue  # concurrent Go temp/cache rename; sample is not a peak
        if stat.S_ISREG(info.st_mode):
            total += info.st_size
    return total


def runtime_guard(out, limits):
    runtime = out / "runtime"
    log = out / "go-test.jsonl"
    values = {"cache_bytes": tree_bytes(runtime / "gocache"), "tmp_bytes": tree_bytes(runtime / "gotmp") + tree_bytes(runtime / "temp"), "evidence_bytes": tree_bytes(runtime / "evidence"), "log_bytes": log.stat().st_size if log.exists() else 0}
    values["evidence_bytes"] += values["log_bytes"] + sum(path.stat().st_size for path in out.iterdir() if path.is_file() and path.name != "go-test.jsonl")
    values["host"] = resource_snapshot(ROOT)
    values["violations"] = []
    for name, size, cap in [("cache", values["cache_bytes"], limits["go_cache_growth_bytes_budget"]), ("tmp", values["tmp_bytes"], limits["go_tmp_bytes_budget"]), ("evidence", values["evidence_bytes"], limits["evidence_growth_bytes_budget"]), ("log", values["log_bytes"], limits["go_test_log_bytes_budget"])]:
        if size > cap:
            values["violations"].append({"kind": name, "actual": size, "threshold": cap})
    if values["host"]["disk_free_bytes"] < limits["return_free_disk_reserve_bytes"] or values["host"]["memory_available_bytes"] < limits["memory_available_bytes_min"]:
        values["violations"].append({"kind": "host_reserve", "actual": values["host"]})
    return values


def copy_frozen(source, files, destination, deadline):
    source = Path(source).resolve()
    destination = owned(destination)
    require(not destination.exists(), "existing private stage refused")
    reject_reparse(source)
    require(source != destination and not source.is_relative_to(destination) and not destination.is_relative_to(source), "overlapping source/stage")
    destination.mkdir(parents=True)
    copied = {}
    for name, info in sorted(files.items()):
        require(remaining(deadline) > 15, "copy deadline reserve exhausted")
        relative = safe_relative(name)
        src, dst = source / relative, destination / relative
        reject_reparse(src)
        require(src.is_file(), "frozen source file missing: " + name)
        expected = info if isinstance(info, str) else info["sha256"]
        before = src.stat()
        digest = hashlib.sha256()
        dst.parent.mkdir(parents=True, exist_ok=True)
        with src.open("rb") as inp, dst.open("xb") as output:
            while True:
                require(remaining(deadline) > 15, "copy deadline reserve exhausted")
                chunk = inp.read(131072)
                if not chunk:
                    break
                digest.update(chunk)
                output.write(chunk)
        after = src.stat()
        require(before.st_size == after.st_size and before.st_mtime_ns == after.st_mtime_ns, "source changed during copy")
        require(digest.hexdigest() == expected and sha(dst) == expected, "source/stage SHA mismatch: " + name)
        if isinstance(info, dict) and "bytes" in info:
            require(before.st_size == info["bytes"], "source size mismatch: " + name)
        copied[name] = expected
    return copied


def stage_archive(archive, files, destination, deadline):
    destination = owned(destination)
    require(not destination.exists(), "existing source stage refused")
    reject_reparse(destination.parent)
    with zipfile.ZipFile(archive) as package:
        entries = package.infolist()
        names = [entry.filename for entry in entries]
        require(len(names) == len(set(name.casefold() for name in names)), "duplicate/case-colliding ZIP entry")
        require(set(names) == set(files), "sealed ZIP/map membership mismatch")
        for entry in entries:
            safe_relative(entry.filename)
            mode = entry.external_attr >> 16
            require(not entry.is_dir() and not stat.S_ISLNK(mode), "non-file ZIP entry refused")
            require(stat.S_IFMT(mode) in (0, stat.S_IFREG), "special ZIP file type refused")
            require(entry.file_size == files[entry.filename]["bytes"], "ZIP/map byte count mismatch")
        destination.mkdir(parents=True)
        result = {}
        for entry in entries:
            target = owned(destination / safe_relative(entry.filename))
            target.parent.mkdir(parents=True, exist_ok=True)
            digest = hashlib.sha256()
            with package.open(entry) as source, target.open("xb") as output:
                while True:
                    require(remaining(deadline) > 15, "sealed source staging deadline reserve exhausted")
                    chunk = source.read(131072)
                    if not chunk:
                        break
                    digest.update(chunk)
                    output.write(chunk)
            expected = files[entry.filename]["sha256"]
            require(digest.hexdigest() == expected and sha(target) == expected, "sealed source entry SHA mismatch")
            result[entry.filename] = expected
        return result


def process_inventory():
    # Read-only preflight/return evidence, never terminates pre-existing tasks.
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    class Entry(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", wintypes.LONG), ("dwFlags", wintypes.DWORD), ("szExeFile", wintypes.WCHAR * 260)]
    kernel.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    kernel.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(Entry)]
    kernel.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(Entry)]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel.CreateToolhelp32Snapshot(2, 0)
    require(handle not in (None, ctypes.c_void_p(-1).value), "process snapshot unavailable")
    result = []
    try:
        entry = Entry()
        entry.dwSize = ctypes.sizeof(entry)
        ok = kernel.Process32FirstW(handle, ctypes.byref(entry))
        require(ok, "process inventory incomplete")
        while ok:
            result.append({"pid": entry.th32ProcessID, "parent_pid": entry.th32ParentProcessID, "name": entry.szExeFile})
            ok = kernel.Process32NextW(handle, ctypes.byref(entry))
        require(ctypes.get_last_error() == 18, "process inventory ended before ERROR_NO_MORE_FILES")
    finally:
        require(kernel.CloseHandle(handle), "process inventory handle close failed")
    return result


def competing_processes(inventory, own_pid=None):
    return [p for p in inventory if p["pid"] != own_pid and (p["name"].lower() in {"go.exe", "compile.exe", "link.exe", "gateway.exe", "mock-backend.exe"} or p["name"].lower().endswith(".test.exe"))]


class WindowsJob:
    """Assign Go while suspended, before it can create a compiler/test child."""
    def __init__(self, limits):
        self.kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        class Basic(ctypes.Structure):
            _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64), ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t), ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD), ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD), ("SchedulingClass", wintypes.DWORD)]
        class IO(ctypes.Structure):
            _fields_ = [(name, ctypes.c_uint64) for name in ["ReadOperationCount", "WriteOperationCount", "OtherOperationCount", "ReadTransferCount", "WriteTransferCount", "OtherTransferCount"]]
        class Extended(ctypes.Structure):
            _fields_ = [("BasicLimitInformation", Basic), ("IoInfo", IO), ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]
        class Accounting(ctypes.Structure):
            _fields_ = [(name, ctypes.c_int64) for name in ["TotalUserTime", "TotalKernelTime", "ThisPeriodTotalUserTime", "ThisPeriodTotalKernelTime"]] + [(name, wintypes.DWORD) for name in ["TotalPageFaultCount", "TotalProcesses", "ActiveProcesses", "TotalTerminatedProcesses"]]
        self.accounting_type = Accounting
        self.extended_type = Extended
        k = self.kernel
        k.CreateJobObjectW.restype = wintypes.HANDLE
        k.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
        k.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
        k.QueryInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
        k.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        k.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
        k.CloseHandle.argtypes = [wintypes.HANDLE]
        k.ResumeThread.argtypes = [wintypes.HANDLE]
        k.ResumeThread.restype = wintypes.DWORD
        self.handle = k.CreateJobObjectW(None, None)
        require(bool(self.handle), "CreateJobObject failed")
        try:
            config = Extended()
            config.BasicLimitInformation.LimitFlags = 0x2000 | 0x10 | 0x200  # KILL_ON_CLOSE, AFFINITY, JOB_MEMORY
            config.BasicLimitInformation.Affinity = limits["job_cpu_affinity_mask"]
            config.JobMemoryLimit = limits["job_memory_limit_bytes"]
            require(k.SetInformationJobObject(self.handle, 9, ctypes.byref(config), ctypes.sizeof(config)), "job containment unavailable")
            observed = self.extended()
            require(observed["affinity_mask"] == limits["job_cpu_affinity_mask"] and observed["job_private_commit_limit_bytes"] == limits["job_memory_limit_bytes"] and observed["limit_flags"] & 0x2210 == 0x2210, "Job hard-limit readback mismatch")
        except BaseException:
            self.close()
            raise

    def active(self):
        account = self.accounting_type()
        require(self.kernel.QueryInformationJobObject(self.handle, 1, ctypes.byref(account), ctypes.sizeof(account), None), "job accounting unavailable")
        return account.ActiveProcesses

    def terminate(self):
        require(self.kernel.TerminateJobObject(self.handle, 124), "owned job termination failed")

    def extended(self):
        info = self.extended_type()
        require(self.kernel.QueryInformationJobObject(self.handle, 9, ctypes.byref(info), ctypes.sizeof(info), None), "job limits/commit high-water unavailable")
        return {"limit_flags": info.BasicLimitInformation.LimitFlags, "affinity_mask": info.BasicLimitInformation.Affinity, "job_private_commit_limit_bytes": info.JobMemoryLimit, "peak_job_private_commit_bytes": info.PeakJobMemoryUsed, "peak_process_private_commit_bytes": info.PeakProcessMemoryUsed}

    def pids(self):
        class PIDList(ctypes.Structure):
            _fields_ = [("assigned", wintypes.DWORD), ("listed", wintypes.DWORD), ("pids", ctypes.c_size_t * 128)]
        info = PIDList()
        require(self.kernel.QueryInformationJobObject(self.handle, 3, ctypes.byref(info), ctypes.sizeof(info), None), "job PID list unavailable/incomplete")
        require(info.assigned <= 128 and info.listed <= 128, "job PID inventory exceeded fixed budget")
        return list(info.pids[:info.listed])

    def rss_sample(self):
        class Counters(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + [(name, ctypes.c_size_t) for name in ["PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage", "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage", "PrivateUsage"]]
        k = self.kernel
        k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        k.OpenProcess.restype = wintypes.HANDLE
        k.K32GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
        k.IsProcessInJob.argtypes = [wintypes.HANDLE, wintypes.HANDLE, ctypes.POINTER(wintypes.BOOL)]
        rows, missed = [], []
        for pid in self.pids():
            handle = k.OpenProcess(0x410, False, pid)  # query + VM_READ
            if not handle:
                missed.append({"pid": pid, "error": ctypes.get_last_error()})
                continue
            try:
                member = wintypes.BOOL()
                if not k.IsProcessInJob(handle, self.handle, ctypes.byref(member)) or not member.value:
                    missed.append({"pid": pid, "error": "exited_or_PID_reused_outside_owned_job"})
                    continue
                info = Counters()
                info.cb = ctypes.sizeof(info)
                if k.K32GetProcessMemoryInfo(handle, ctypes.byref(info), ctypes.sizeof(info)):
                    rows.append({"pid": pid, "working_set_bytes": info.WorkingSetSize, "private_commit_bytes": info.PrivateUsage})
                else:
                    missed.append({"pid": pid, "error": ctypes.get_last_error()})
            finally:
                require(k.CloseHandle(handle), "RSS process handle close failed")
        current = set(self.pids())
        require(not any(row["pid"] in current for row in missed), "cannot sample an active owned process")
        return {"monotonic_elapsed_seconds": time.monotonic() - RUNNER_STARTED_MONOTONIC, "processes": rows, "exited_during_sampling": missed, "sum_working_set_bytes": sum(row["working_set_bytes"] for row in rows), "sum_private_commit_bytes": sum(row["private_commit_bytes"] for row in rows), "working_set_semantics": "sum across processes; shared pages may be counted repeatedly; sampled, not instantaneous peak"}

    def close(self):
        if self.handle:
            require(self.kernel.CloseHandle(self.handle), "job handle close failed")
            self.handle = None


def run_exact_go(go, stage, env, out, deadline, receipt, limits):
    import _winapi
    import msvcrt
    job = WindowsJob(limits)
    process = thread = None
    assigned = resumed = False
    receipt["monitor_samples"] = []
    try:
        receipt["job_hard_limits_readback"] = job.extended()
        with (out / "go-test.jsonl").open("wb") as log, open(os.devnull, "rb") as null:
            startup = subprocess.STARTUPINFO()
            startup.dwFlags = subprocess.STARTF_USESTDHANDLES | subprocess.STARTF_USESHOWWINDOW
            startup.wShowWindow = 0
            startup.hStdInput = msvcrt.get_osfhandle(null.fileno())
            startup.hStdOutput = startup.hStdError = msvcrt.get_osfhandle(log.fileno())
            inheritable = []
            try:
                for handle in [startup.hStdInput, startup.hStdOutput]:
                    os.set_handle_inheritable(handle, True)
                    inheritable.append(handle)
                process, thread, pid, _ = _winapi.CreateProcess(str(go), subprocess.list2cmdline([str(go), *COMMAND]), None, None, True, CREATE_SUSPENDED | subprocess.CREATE_NO_WINDOW, env, str(stage), startup)
                receipt["go_pid"] = pid
            finally:
                # Even failure here is covered by the outer process-handle
                # recovery. A not-yet-assigned suspended root is NOT an empty job.
                restore_errors = []
                for handle in inheritable:
                    try:
                        os.set_handle_inheritable(handle, False)
                    except BaseException as error:
                        restore_errors.append(repr(error))
                require(not restore_errors, "restore inherit flags failed: " + repr(restore_errors))
            receipt["job_assignment_attempted"] = True
            require(job.kernel.AssignProcessToJobObject(job.handle, process), "cannot assign suspended Go process")
            assigned = True
            receipt["resource_prechecks"].append(resource_precheck(ROOT, limits, 0, "immediately_before_assigned_Go_resume"))
            receipt["immediately_before_resume_processes"] = process_inventory()
            require(not competing_processes(receipt["immediately_before_resume_processes"], pid), "competing Go/service process appeared before resume")
            require(remaining(deadline) > 165, "total window Go/return reserve lost before resume")
            receipt["go_resume_attempted"] = True
            require(job.kernel.ResumeThread(thread) not in (0, 0xFFFFFFFF), "cannot resume assigned Go process")
            resumed = True
            receipt["go_resumed_after_job_assignment"] = True
            save(out / "RECEIPT.json", receipt)
            next_monitor = time.monotonic()
            while _winapi.WaitForSingleObject(process, 100) == 258:
                if remaining(deadline) <= 45:
                    receipt["forced"] = True
                    receipt["stop_reason"] = "whole_window_return_reserve"
                    job.terminate()
                    break
                if time.monotonic() >= next_monitor:
                    began = time.monotonic_ns()
                    sample = {"rss": job.rss_sample(), "commit": job.extended(), "actor_outside_Go_job": actor_snapshot()}
                    try:
                        sample["growth_guard"] = runtime_guard(out, limits)
                        if sample["growth_guard"]["violations"]:
                            receipt["forced"] = True
                            receipt["stop_reason"] = "resource_growth_or_host_reserve_guard"
                    except BaseException as error:
                        sample["guard_error"] = repr(error)
                        receipt["forced"] = True
                        receipt["stop_reason"] = "resource_growth_or_host_reserve_guard"
                    sample["monitor_overhead_ns"] = time.monotonic_ns() - began
                    receipt["monitor_samples"].append(sample)
                    require(len(receipt["monitor_samples"]) <= 320, "monitor fixed sample budget exhausted")
                    next_monitor = time.monotonic() + max(limits["rss_sample_interval_ms"], limits["runtime_guard_interval_ms"]) / 1000
                    if receipt["forced"]:
                        job.terminate()
                        break
            require(_winapi.WaitForSingleObject(process, min(5000, max(0, int((remaining(deadline)-15)*1000)))) == 0, "Go root has not exited")
            receipt["go_exit_code"] = _winapi.GetExitCodeProcess(process)
            until = time.monotonic() + min(5, max(0, remaining(deadline)-15))
            while job.active() and time.monotonic() < until:
                time.sleep(0.05)
            require(job.active() == 0, "owned job still has descendants")
    except BaseException as error:
        receipt["go_create_wait_error"] = repr(error)
        raise
    finally:
        errors = []
        receipt["go_process_assigned"] = True if assigned else None if receipt.get("job_assignment_attempted") else False
        receipt["go_process_resumed"] = True if resumed else None if receipt.get("go_resume_attempted") else False
        try:
            # Reap the explicit root HANDLE on EVERY branch, including errors
            # after CreateProcess but before Assign (or inherit-flag restoration).
            if process is not None:
                try:
                    if _winapi.GetExitCodeProcess(process) == 259:
                        receipt["forced"] = True
                        if assigned:
                            job.terminate()
                        else:
                            _winapi.TerminateProcess(process, 125)
                    wait_ms = min(5000, max(0, int((remaining(deadline)-10)*1000)))
                    exited = _winapi.WaitForSingleObject(process, wait_ms) == 0
                    receipt["explicit_root_handle_exited"] = exited
                    require(exited, "explicit Go root exit not proven")
                    receipt["go_exit_code"] = _winapi.GetExitCodeProcess(process)
                except BaseException as error:
                    receipt["explicit_root_handle_exited"] = None
                    errors.append("root cleanup UNKNOWN: " + repr(error))
            else:
                receipt["explicit_root_handle_exited"] = None
            try:
                if job.active():
                    receipt["forced"] = True
                    job.terminate()
                    until = time.monotonic() + min(5, max(0, remaining(deadline)-10))
                    while job.active() and time.monotonic() < until:
                        time.sleep(0.05)
                receipt["owned_job_active_on_return"] = job.active()
                receipt["owned_job_pids_on_return"] = job.pids()
                receipt["job_commit_high_water_return"] = job.extended()
                require(receipt["owned_job_active_on_return"] == 0 and not receipt["owned_job_pids_on_return"], "job descendants not proven empty")
            except BaseException as error:
                receipt["owned_job_active_on_return"] = None
                errors.append("job cleanup UNKNOWN: " + repr(error))
        finally:
            try:
                for handle in [process, thread]:
                    if handle is not None:
                        try:
                            _winapi.CloseHandle(handle)
                        except BaseException as error:
                            errors.append("process/thread handle close: " + repr(error))
            finally:
                try:
                    job.close()
                except BaseException as error:
                    errors.append("job handle close: " + repr(error))
        receipt["containment_cleanup_errors"] = errors
        require(not errors, "containment cleanup failed/unknown: " + repr(errors))

def main():
    global MONOTONIC_DEADLINE
    started = RUNNER_STARTED_UNIX
    parser = argparse.ArgumentParser()
    parser.add_argument("--grant", type=Path, required=True)
    parser.add_argument("--grant-sha256", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--execute", action="store_true", required=True)
    args = parser.parse_args()
    require(os.name == "nt", "Windows-only runner")
    require(sha(args.grant) == args.grant_sha256, "grant SHA mismatch")
    grant = read_json(args.grant)
    binding_path = ROOT / "BINDING.json"
    binding = read_json(binding_path)
    require(binding["state"] == "FROZEN_FOR_STATIC_REVIEW_NOT_RUN", "NOT_READY: actual candidate/fixture binding is not frozen")
    require(Path(sys.executable).resolve() == Path(binding["python_exe"]).resolve() and sha(sys.executable) == binding["python_exe_sha256"] and sys.version == binding["python_version"], "Python interpreter path/SHA/version mismatch")
    require(sys.maxsize > 2**32, "64-bit interpreter required for frozen Windows structures")
    require({"ORD-01.json", "ORD-02.json", "ORACLE-NEGATIVE-CONTROLS.json"}.issubset(binding["expected_artifacts"]), "required real fixture output set missing")
    require(grant["authority"] == "coordinator" and grant["state"] == "GRANTED" and grant["scope"] == "P06-ORDINARY-LIFECYCLE-01", "new explicit P06 grant required")
    require(grant["executor_thread_id"] == "01a1d356-98b8-7c51-b720-c7a844826d25", "ticket executor mismatch")
    require(grant["both_leads_static_review_accepted"] is True and len(grant["static_review_receipts"]) == 2, "two leads' static review not approved by new ticket")
    require({review["role"] for review in grant["static_review_receipts"]} == {"routing", "cache"}, "distinct routing/cache static reviews required")
    for review in grant["static_review_receipts"]:
        require(sha(review["path"]) == review["sha256"], "signed static-review receipt hash mismatch")
    require(Path(grant["root"]).resolve() == ROOT and grant["binding_sha256"] == sha(binding_path), "grant root/binding mismatch")
    require(grant["runner_sha256"] == sha(__file__) and grant["command_sha256"] == sha(ROOT / "COMMAND.json") and grant["config_sha256"] == sha(ROOT / "CONFIG.json"), "runner/command/config not identically signed")
    require(grant["python_exe"] == binding["python_exe"] and grant["python_exe_sha256"] == binding["python_exe_sha256"] and grant["python_version"] == binding["python_version"], "grant Python identity mismatch")
    require(grant["command"] == COMMAND and grant["allow_go"] is True, "exact one-command scope not granted")
    require(not any(grant.get(k, False) for k in ["allow_native", "allow_services", "allow_C32", "allow_race", "allow_fullGo"]), "broader scope refused")
    now = time.time()
    require(grant["not_before_unix"] <= started <= now < grant["expires_unix"] and 0 < grant["max_seconds"] <= 300, "invalid ticket time")
    deadline = min(grant["expires_unix"], started + grant["max_seconds"])
    MONOTONIC_DEADLINE = RUNNER_STARTED_MONOTONIC + grant["max_seconds"]
    require(remaining(deadline) >= 180, "insufficient total one-shot copy/build/test/return reserve")
    own_manifest = ROOT / "FIXTURE-FILES-SHA256.json"
    require(sha(own_manifest) == grant["fixture_manifest_sha256"], "fixture manifest not signed")
    own_files = read_json(own_manifest)
    for name, expected in own_files.items():
        require(sha(ROOT / safe_relative(name)) == expected, "fixture freeze mismatch: " + name)
    candidate_manifest = Path(binding["candidate_manifest_path"])
    require(sha(candidate_manifest) == binding["candidate_manifest_sha256"] == grant["candidate_manifest_sha256"], "candidate manifest mismatch")
    require(candidate_manifest.resolve() == (CANDIDATE_ROOT / "SOURCE-MAP.json").resolve(), "unexpected source-map path")
    archive = Path(binding["candidate_archive_path"])
    require(archive.resolve() == (CANDIDATE_ROOT / "delivery" / "source.zip").resolve(), "unexpected sealed archive path")
    require(sha(archive) == binding["candidate_archive_sha256"] == grant["candidate_archive_sha256"], "sealed archive not identically signed")
    source_map = read_json(candidate_manifest)
    require(isinstance(source_map["files"], list), "unsupported frozen map shape")
    candidate_files = {entry["path"]: entry for entry in source_map["files"]}
    require(len(candidate_files) == len(source_map["files"]) == 892 and "go.mod" in candidate_files, "candidate map membership invalid")
    require(binding["resource_limits"] == grant["resource_limits"], "resource thresholds not identically signed")
    limits = binding["resource_limits"]
    actual_affinity = affinity_precheck(limits)
    actor_bound = bind_actor_affinity(limits)
    seed_record = Path(binding["module_seed_manifest_path"])
    require(sha(seed_record) == binding["module_seed_manifest_sha256"], "module seed manifest mismatch")
    seed = read_json(seed_record)
    raw_files = {name.removeprefix("fixtures/"): value for name, value in own_files.items() if name.startswith("fixtures/")}
    require(raw_files and "CASES.json" in raw_files, "frozen raw fixtures missing")
    copy_bytes = sum(info["bytes"] for info in candidate_files.values())
    copy_bytes += sum(info["bytes"] for info in seed["files"].values())
    copy_bytes += sum((ROOT / "fixtures" / safe_relative(name)).stat().st_size for name in raw_files)
    copy_bytes += sum((ROOT / safe_relative(name)).stat().st_size for name in binding["overlays"].values())
    resources_before_consume = resource_precheck(ROOT, limits, copy_bytes, "before_ticket_consumption")
    go = Path(grant["go_exe"]).resolve()
    require(go == Path(binding["go_exe"]).resolve() and sha(go) == grant["go_exe_sha256"] == binding["go_exe_sha256"], "frozen toolchain path/SHA mismatch")
    inventory = process_inventory()
    conflicts = competing_processes(inventory)
    require(not conflicts, "pre-existing competing Go/service processes: " + repr(conflicts))
    out = owned(args.out)
    require(not out.exists(), "existing evidence directory refused")
    require(str(out) == grant["out"], "ticket output mismatch")
    require(remaining(deadline) > 180, "preflight used the signed total-window reserve")
    reject_reparse(out.parent)
    consumed = ROOT / "consumed"
    reject_reparse(consumed)
    consumed.mkdir(exist_ok=True)
    with (consumed / (args.grant_sha256 + ".json")).open("x", encoding="utf-8") as marker:
        json.dump({"grant": str(args.grant), "sha256": args.grant_sha256, "consumed_unix": now}, marker)
    out.mkdir(parents=True)
    receipt = {"status": "STARTED_SINGLE_CONSUMED_P06", "runner_pid": os.getpid(), "grant_sha256": args.grant_sha256, "binding_sha256": sha(binding_path), "command": [str(go), *COMMAND], "started_unix": started, "forced": False, "preflight_processes": inventory, "go_exit_code": None, "planned_copy_bytes": copy_bytes, "resource_prechecks": [resources_before_consume], "affinity_precheck": actual_affinity, "actor_bound": actor_bound, "hard_limits": {"job_kill_on_close": True, "job_CPU_affinity_mask": limits["job_cpu_affinity_mask"], "job_private_commit_limit_bytes": limits["job_memory_limit_bytes"], "process_RSS_hard_limit": None, "filesystem_quota": None, "log_hard_limit": None}, "concurrency_settings_not_CPU_hard_cap": {"GOMAXPROCS": 2, "build_p": 1, "test_parallel": 1}, "Python_and_monitor_outside_Go_job": True}
    save(out / "RECEIPT.json", receipt)
    case_checks_complete = False
    try:
        stage = out / "stage"
        receipt["candidate_archive_sha256"] = sha(archive)
        receipt["candidate_staged"] = stage_archive(archive, candidate_files, stage, deadline)
        for stage_name, fixture_name in binding["overlays"].items():
            target = owned(stage / safe_relative(stage_name))
            require(not target.exists(), "overlay would replace product file")
            source = ROOT / safe_relative(fixture_name)
            expected = own_files[fixture_name]
            raw = source.read_bytes()
            require(hashlib.sha256(raw).hexdigest() == expected, "overlay changed after initial preflight")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
            require(sha(target) == expected, "stage overlay SHA differs from signed fixture")
            receipt.setdefault("overlays", {})[stage_name] = expected
        runtime = out / "runtime"
        runtime.mkdir()
        require(Path(seed["seed"]).resolve() == (ROOT.parent / "runtime" / "modcache").resolve(), "foreign module seed refused")
        receipt["module_cache_files"] = copy_frozen(seed["seed"], seed["files"], runtime / "modcache", deadline)
        receipt["raw_fixtures_staged"] = copy_frozen(ROOT / "fixtures", raw_files, runtime / "fixtures", deadline)
        for name in ["gocache", "gopath", "gotmp", "temp", "evidence"]:
            (runtime / name).mkdir()
        env = {key: value for key, value in os.environ.items() if not key.upper().startswith(("GO", "CGO", "RC_ORD_"))}
        env.update(GOENV="off", GOTOOLCHAIN="local", GOWORK="off", GOFLAGS="", GOEXPERIMENT="", GOPRIVATE="", GONOPROXY="", GONOSUMDB="", GOVCS="*:off", GOTELEMETRY="off", GOMAXPROCS="2", CGO_ENABLED="0", GOOS="windows", GOARCH="amd64", GOAMD64="v1", GOPROXY="off", GOSUMDB="off", GOCACHE=str(runtime / "gocache"), GOPATH=str(runtime / "gopath"), GOMODCACHE=str(runtime / "modcache"), GOTMPDIR=str(runtime / "gotmp"), TEMP=str(runtime / "temp"), TMP=str(runtime / "temp"), RC_ORD_OUTPUT=str(runtime / "evidence"), RC_ORD_FIXTURE_DIR=str(runtime / "fixtures"), RC_ORD_CANDIDATE_MANIFEST_SHA256=binding["candidate_manifest_sha256"], RC_ORD_FIXTURE_MANIFEST_SHA256=grant["fixture_manifest_sha256"])
        receipt["frozen_go_environment"] = {key: value for key, value in env.items() if key.startswith(("GO", "CGO", "RC_ORD_"))}
        verify_files(ROOT, own_files)
        require(sha(archive) == binding["candidate_archive_sha256"] and sha(candidate_manifest) == binding["candidate_manifest_sha256"], "sealed archive/map drift before Go")
        verify_files(stage, candidate_files)
        verify_files(runtime / "fixtures", raw_files)
        for name, expected in receipt["overlays"].items():
            require(sha(stage / safe_relative(name)) == expected, "stage overlay drift before Go")
        receipt["resource_prechecks"].append(resource_precheck(ROOT, limits, 0, "before_Go_resume"))
        require(remaining(deadline) > 165, "not enough remaining total signed time for Go and return reserve")
        run_exact_go(go, stage, env, out, deadline, receipt, limits)
        require(receipt["go_exit_code"] == 0 and not receipt["forced"], "Go failed/forced; fixture completion not proven")
        test_events = [json.loads(line) for line in (out / "go-test.jsonl").read_text(encoding="utf-8-sig").splitlines() if line.strip()]
        passed = {(event.get("Package"), event.get("Test")) for event in test_events if event.get("Action") == "pass" and event.get("Test")}
        required = {(binding["module_path"] + "/internal/api", name) for name in ORD_TESTS} | {(binding["module_path"] + "/internal/backend", name) for name in M3_TESTS}
        require(required.issubset(passed), "one of the 2 ORD + oracle + 6 M3 roots/packages was missing/skipped/failed")
        receipt["actual_test_pass_names"] = sorted(passed)
        receipt["case_artifacts"] = {}
        for name, expected_status in binding["expected_artifacts"].items():
            path = runtime / "evidence" / safe_relative(name)
            case = read_json(path)
            require(case["case"] == name.removesuffix(".json"), "case ID/file mismatch")
            require(case["status"] == expected_status, "case not qualified: " + name)
            require(case["candidate_manifest_sha256"] == binding["candidate_manifest_sha256"] and case["fixture_manifest_sha256"] == grant["fixture_manifest_sha256"], "case provenance mismatch: " + name)
            require(not case.get("violations"), "case has preserved violations: " + name)
            require(all(task["done"] for task in case["tasks"].values()), "case has unjoined task: " + name)
            if case["case"] in {"ORD-01", "ORD-02", "ORD-02-NILERR-NEGATIVE"}:
                mandatory = {"reader_pool", "instance_concurrency", "guard", "work_ticket"}
                terminal = [account for account in case["accounts"] if account["applicability"] == "terminal"]
                require({account["kind"] for account in terminal} == mandatory and len(terminal) == 4, "real terminal account set missing/empty")
                require(all(account["acquired"] and account["held_before_trigger"] and not account["last_held"] and account["terminal_releases"] == 1 and account["generation"] > 0 for account in terminal), "real account positive-HOLD/terminal proof missing")
                work = next(account for account in terminal if account["kind"] == "work_ticket")
                require(work["positive_outstanding_before_trigger"] > 0, "zero-work account cannot count as coverage")
                transfers = [account for account in case["accounts"] if account["kind"] == "lease_reservation"]
                require(len(transfers) == 1 and transfers[0]["acquired"] and transfers[0]["transferred"] and transfers[0]["terminal_releases"] == 0 and not transfers[0]["last_held"], "real lease transfer/no-terminal-release proof missing")
                holds = {event["id"] for event in case["events"] if event["kind"] == "hold.proven"}
                require({"transport.cleanupEntered_allowComplete", "pump.actual_exit_entered_allowExit"}.issubset(holds), "two actual entered/still-held HOLD windows not proven")
                entries = [event for event in case["events"] if event["kind"] == "release.entry"]
                require(len(entries) == 4 and {event["fields"]["kind"] for event in entries} == mandatory, "actual return entry snapshots missing")
                for event in entries:
                    snap = event["fields"]["barriers"]
                    require(snap["entry_captured_before_observer_locks"] and snap["actual_resource_ids_match"] and snap["transport_task_done"] and not snap["transport_held"] and snap["m3_cleanup_owner_done"] and snap["pump_task_done"] and snap["pump_watcher_task_done"] and snap["pump_join_at_real_sut_site"], "early actual return preserved in entry snapshot")
            receipt["case_artifacts"][name] = sha(path)
        case_checks_complete = True
        receipt["status"] = "FIXTURE_CHECKS_COMPLETE_RETURN_PENDING"
    except BaseException as error:
        receipt["status"] = "FAIL_OR_INVALID_NO_RETRY"
        receipt["error"] = {"type": type(error).__name__, "message": str(error)[:2000]}
    finally:
        try:
            verify_files(ROOT, own_files)
            require(sha(archive) == binding["candidate_archive_sha256"] and sha(candidate_manifest) == binding["candidate_manifest_sha256"], "sealed archive/map drift after Go")
            if "candidate_staged" in receipt:
                verify_files(out / "stage", candidate_files)
            for name, expected in receipt.get("overlays", {}).items():
                require(sha(out / "stage" / safe_relative(name)) == expected, "stage overlay drift after Go")
            if (out / "runtime" / "fixtures").exists():
                verify_files(out / "runtime" / "fixtures", raw_files)
            receipt["freeze_after_execution"] = "UNCHANGED"
            receipt["resource_return"] = resource_snapshot(ROOT)
            if (out / "runtime" / "gocache").exists():
                receipt["go_cache_growth_bytes"] = tree_bytes(out / "runtime" / "gocache")
                require(receipt["go_cache_growth_bytes"] <= limits["go_cache_growth_bytes_budget"], "Go cache exceeded signed budget")
            if (out / "runtime" / "gotmp").exists():
                receipt["go_tmp_return_bytes"] = tree_bytes(out / "runtime" / "gotmp")
                require(receipt["go_tmp_return_bytes"] <= limits["go_tmp_bytes_budget"], "Go tmp exceeded signed budget at return")
            evidence_bytes = tree_bytes(out / "runtime" / "evidence") if (out / "runtime" / "evidence").exists() else 0
            evidence_bytes += sum(path.stat().st_size for path in out.iterdir() if path.is_file())
            receipt["evidence_and_log_return_bytes"] = evidence_bytes
            require(evidence_bytes <= limits["evidence_growth_bytes_budget"], "evidence/logs exceeded signed post-run soft budget")
            require(receipt["resource_return"]["disk_free_bytes"] >= limits["return_free_disk_reserve_bytes"], "return disk reserve lost")
            receipt["return_growth_guard"] = runtime_guard(out, limits)
            require(not receipt["return_growth_guard"]["violations"], "return cache/tmp/evidence/log/host reserve guard failed")
        except BaseException as error:
            receipt["status"] = "FAIL_OR_INVALID_NO_RETRY"
            receipt["return_freeze_resource_error"] = repr(error)
        try:
            receipt["return_processes"] = process_inventory()
            receipt["actor_return"] = actor_snapshot()
            require(receipt["actor_return"]["creation_filetime_100ns"] == receipt["actor_bound"]["identity_and_cost"]["creation_filetime_100ns"], "actor PID identity changed")
            receipt["actor_affinity_return"] = affinity_precheck(limits)
            require(receipt["actor_affinity_return"]["process_allowed_mask"] == limits["job_cpu_affinity_mask"], "actor affinity changed")
        except BaseException as error:
            receipt["status"] = "FAIL_OR_INVALID_NO_RETRY"
            receipt["return_process_actor_error"] = repr(error)
        receipt["finished_unix"] = time.time()
        receipt["total_window_seconds_used"] = time.monotonic() - RUNNER_STARTED_MONOTONIC
        receipt["wall_elapsed_seconds_diagnostic"] = receipt["finished_unix"] - started
        receipt["deadline_unix"] = deadline
        if remaining(deadline) < 0:
            receipt["status"] = "FAIL_OR_INVALID_NO_RETRY"
            receipt["window_overrun"] = True
        if case_checks_complete and receipt["status"] == "FIXTURE_CHECKS_COMPLETE_RETURN_PENDING" and not receipt["forced"] and receipt.get("owned_job_active_on_return") == 0 and receipt.get("explicit_root_handle_exited") is True:
            receipt["status"] = "PASS_TWO_ORD_FIXTURES_ONLY"
        receipt["actual_outcome_requires_all_fixture_joins"] = True
        samples = receipt.get("monitor_samples", [])
        active_samples = [sample["rss"]["sum_working_set_bytes"] for sample in samples if sample["rss"]["processes"]]
        receipt["sampled_job_working_set_peak_bytes"] = max(active_samples) if active_samples else None
        receipt["monitor_overhead_ns_total"] = sum(sample["monitor_overhead_ns"] for sample in samples)
        receipt["RSS_peak_semantics"] = "sampled per-job process working-set sum, shared pages may repeat; not instantaneous, whole-host, or whole-tree RSS hard cap; Python actor measured separately"
        save(out / "RECEIPT.json", receipt)
        if remaining(deadline) < 0:
            receipt["status"] = "FAIL_OR_INVALID_NO_RETRY"
            receipt["window_overrun"] = True
            receipt["finished_unix"] = time.time()
            receipt["total_window_seconds_used"] = time.monotonic() - RUNNER_STARTED_MONOTONIC
            save(out / "RECEIPT.json", receipt)
        print(json.dumps({k: receipt.get(k) for k in ["status", "go_exit_code", "forced", "owned_job_active_on_return", "error"]}, ensure_ascii=False))
    return 0 if receipt["status"] == "PASS_TWO_ORD_FIXTURES_ONLY" else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:
        print(json.dumps({"status": "NOT_READY_OR_PREFLIGHT_REFUSED", "type": type(error).__name__, "error": str(error)[:2000]}, ensure_ascii=False))
        sys.exit(2)
