#!/usr/bin/env python3
# --- 模块边界声明 ---
# 模块: M14 压测与材料工具 (tools/)
# 职责: 只读采集整机、显卡及指定进程资源，输出独立 JSONL。
# 接口文档: docs/interfaces/tooling.md
# ---

"""Independent Windows/Linux resource sampler; never controls measured processes."""

import argparse
import csv
import ctypes
import ctypes.wintypes as wintypes
import io
import json
import math
import os
from pathlib import Path
import platform
import re
import shutil
import stat
import subprocess
import sys
import time


def cpu_rate(previous, current, seconds):
    """CPU counter is in 100 ns units; 100% means one logical processor."""
    if previous is None or current is None or seconds <= 0 or current < previous:
        return None
    return (current - previous) / 10_000_000 / seconds * 100


def network_rates(previous, current, seconds):
    """Only compare the same interface set with monotonic byte counters."""
    if previous is None or current is None or seconds <= 0 or previous.keys() != current.keys():
        return None
    received = sent = 0
    for name, (rx, tx) in current.items():
        old_rx, old_tx = previous[name]
        if rx < old_rx or tx < old_tx:
            return None
        received += rx - old_rx
        sent += tx - old_tx
    return {"received_bytes_per_second": received / seconds, "sent_bytes_per_second": sent / seconds}


def parse_linux_network(text):
    interfaces = {}
    for line in text.splitlines():
        if ":" not in line:
            continue
        name, values = line.split(":", 1)
        parts = values.split()
        if not name.strip() or len(parts) < 16:
            raise ValueError("invalid network counters")
        rx, tx = int(parts[0]), int(parts[8])
        if rx < 0 or tx < 0:
            raise ValueError("negative network counter")
        interfaces[name.strip()] = (rx, tx)
    if not interfaces:
        raise ValueError("missing network counters")
    return interfaces


def _linux_network():
    try:
        return parse_linux_network(Path("/proc/net/dev").read_text(encoding="ascii"))
    except (OSError, UnicodeError, ValueError):
        return None


class _WinIfRow(ctypes.Structure):
    _fields_ = [("name", wintypes.WCHAR * 256)] + [
        (name, wintypes.DWORD) for name in ("index", "type", "mtu", "speed", "physical_length")
    ] + [("physical_address", ctypes.c_ubyte * 8)] + [
        (name, wintypes.DWORD) for name in (
            "admin_status", "oper_status", "last_change", "received", "in_unicast", "in_nonunicast",
            "in_discards", "in_errors", "in_unknown", "sent", "out_unicast", "out_nonunicast",
            "out_discards", "out_errors", "out_queue", "description_length")
    ] + [("description", ctypes.c_ubyte * 256)]


def _windows_network():
    try:
        iphelper = ctypes.WinDLL("iphlpapi", use_last_error=True)
        get_table = iphelper.GetIfTable
        get_table.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.ULONG), wintypes.BOOL]
        get_table.restype = wintypes.DWORD
        size = wintypes.ULONG(0)
        if get_table(None, ctypes.byref(size), False) != 122 or size.value < 4:
            return None
        buf = ctypes.create_string_buffer(size.value)
        if get_table(buf, ctypes.byref(size), False) != 0:
            return None
        count = ctypes.cast(buf, ctypes.POINTER(wintypes.DWORD)).contents.value
        offset = ctypes.sizeof(wintypes.DWORD)
        if offset + count * ctypes.sizeof(_WinIfRow) > len(buf):
            return None
        rows = (_WinIfRow * count).from_buffer(buf, offset)
        return {int(row.index): (int(row.received), int(row.sent)) for row in rows} or None
    except (OSError, AttributeError, ValueError, OverflowError):
        return None


def identity_status(identities, label, current):
    if label not in identities:
        identities[label] = current["identity"] if current else None
    if identities[label] is None:
        return "initial_identity_unavailable"
    if current is None:
        return "process_unavailable"
    if current["identity"] != identities[label]:
        return "process_identity_changed"
    return "ok"


def open_new_output(path):
    path = Path(path)
    if not path.is_absolute():
        raise ValueError("output path must be absolute")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    return os.fdopen(fd, "w", encoding="utf8", newline="\n")


def _number(value):
    try:
        result = float(value.strip())
        return result if math.isfinite(result) and result >= 0 else None
    except ValueError:
        return None


def parse_gpu_csv(text):
    rows = []
    for fields in csv.reader(io.StringIO(text), skipinitialspace=True):
        if len(fields) != 9:
            raise ValueError("invalid GPU telemetry row")
        index = _number(fields[0])
        if index is None or int(index) != index:
            raise ValueError("invalid GPU index")
        rows.append({
            "index": int(index),
            "name": fields[1].strip() or None,
            "driver_version": fields[2].strip() or None,
            "utilization_percent": _number(fields[3]),
            "memory_utilization_percent": _number(fields[4]),
            "memory_used_mib": _number(fields[5]),
            "memory_total_mib": _number(fields[6]),
            "power_watts": _number(fields[7]),
            "temperature_celsius": _number(fields[8]),
        })
    return rows


def read_gpu(enabled, timeout):
    if not enabled:
        return {"status": "disabled", "devices": []}
    command = shutil.which("nvidia-smi")
    if not command:
        return {"status": "unavailable", "reason": "nvidia_smi_missing", "devices": []}
    try:
        args = [command, "--query-gpu=index,name,driver_version,utilization.gpu,utilization.memory,memory.used,memory.total,power.draw,temperature.gpu", "--format=csv,noheader,nounits"]
        result = subprocess.run(args, capture_output=True, text=True, timeout=timeout,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=False)
        if result.returncode:
            return {"status": "unavailable", "reason": "nvidia_smi_failed", "devices": []}
        devices = parse_gpu_csv(result.stdout)
        return {"status": "ok" if devices else "unavailable", "devices": devices}
    except (OSError, subprocess.TimeoutExpired, UnicodeError, ValueError):
        return {"status": "unavailable", "reason": "gpu_query_failed", "devices": []}


def _linux_system():
    try:
        fields = Path("/proc/stat").read_text(encoding="ascii").splitlines()[0].split()
        if fields[0] != "cpu" or len(fields) < 5:
            return None
        values = [int(x) for x in fields[1:9]]
        return {"idle": values[3] + (values[4] if len(values) > 4 else 0), "total": sum(values)}
    except (OSError, ValueError, IndexError):
        return None


def cpu_model():
    if sys.platform == "win32":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
                return winreg.QueryValueEx(key, "ProcessorNameString")[0].strip() or None
        except (OSError, TypeError):
            return None
    if sys.platform.startswith("linux"):
        try:
            for line in Path("/proc/cpuinfo").read_text(encoding="utf8").splitlines():
                key, sep, value = line.partition(":")
                if sep and key.strip() in ("model name", "Hardware"):
                    return value.strip() or None
        except (OSError, UnicodeError):
            pass
    return None


def _linux_memory():
    try:
        values = {}
        for line in Path("/proc/meminfo").read_text(encoding="ascii").splitlines():
            key, _, rest = line.partition(":")
            if key in ("MemTotal", "MemAvailable"):
                values[key] = int(rest.split()[0]) * 1024
        return {"total_bytes": values.get("MemTotal"), "available_bytes": values.get("MemAvailable")}
    except (OSError, ValueError, IndexError):
        return {"total_bytes": None, "available_bytes": None}


def parse_linux_stat(raw):
    end = raw.rfind(")")
    if end < 0:
        raise ValueError("invalid proc stat")
    fields = raw[end + 2:].split()
    return {"cpu_ticks": int(fields[11]) + int(fields[12]),
            "identity": fields[19], "rss_pages": int(fields[21])}


def _linux_process(pid):
    try:
        root = Path("/proc") / str(pid)
        stat = parse_linux_stat((root / "stat").read_text(encoding="ascii"))
        rss = stat["rss_pages"] * os.sysconf("SC_PAGE_SIZE")
        cpu = stat["cpu_ticks"] * 10_000_000 // os.sysconf("SC_CLK_TCK")
        io = {}
        try:
            for line in (root / "io").read_text(encoding="ascii").splitlines():
                key, _, value = line.partition(":")
                if key in ("read_bytes", "write_bytes"):
                    io[key] = int(value.strip())
        except (OSError, ValueError):
            pass
        after = parse_linux_stat((root / "stat").read_text(encoding="ascii"))
        if after["identity"] != stat["identity"]:
            return None
        return {"identity": stat["identity"], "cpu_100ns": cpu, "working_set_bytes": rss,
                "private_commit_bytes": None, "io_read_bytes": io.get("read_bytes"),
                "io_write_bytes": io.get("write_bytes")}
    except (OSError, ValueError, IndexError):
        return None


class _WinMemory(ctypes.Structure):
    _fields_ = [("length", wintypes.DWORD), ("load", wintypes.DWORD),
                ("total", ctypes.c_ulonglong), ("available", ctypes.c_ulonglong),
                ("total_page", ctypes.c_ulonglong), ("available_page", ctypes.c_ulonglong),
                ("total_virtual", ctypes.c_ulonglong), ("available_virtual", ctypes.c_ulonglong),
                ("extended", ctypes.c_ulonglong)]


class _WinProcessMemory(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD)] + [
        (name, ctypes.c_size_t) for name in ("peak_rss", "rss", "peak_paged", "paged", "peak_nonpaged", "nonpaged", "commit", "peak_commit")]


class _WinIO(ctypes.Structure):
    _fields_ = [(name, ctypes.c_ulonglong) for name in ("read_ops", "write_ops", "other_ops", "read_bytes", "write_bytes", "other_bytes")]


def _filetime(value):
    return (value.dwHighDateTime << 32) | value.dwLowDateTime


def _windows_api():
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
    kernel.GetProcessIoCounters.argtypes = [wintypes.HANDLE, ctypes.POINTER(_WinIO)]
    psapi = ctypes.WinDLL("psapi", use_last_error=True)
    psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(_WinProcessMemory), wintypes.DWORD]
    return kernel, psapi


def _windows_system(kernel):
    idle, kernel_time, user = wintypes.FILETIME(), wintypes.FILETIME(), wintypes.FILETIME()
    if not kernel.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel_time), ctypes.byref(user)):
        return None
    return {"idle": _filetime(idle), "total": _filetime(kernel_time) + _filetime(user)}


def _windows_memory(kernel):
    state = _WinMemory()
    state.length = ctypes.sizeof(state)
    if not kernel.GlobalMemoryStatusEx(ctypes.byref(state)):
        return {"total_bytes": None, "available_bytes": None}
    return {"total_bytes": state.total, "available_bytes": state.available}


def _windows_process(pid, kernel, psapi):
    handle = kernel.OpenProcess(0x1010, False, pid)
    if not handle:
        return None
    try:
        created, exited, kt, ut = (wintypes.FILETIME() for _ in range(4))
        if not kernel.GetProcessTimes(handle, ctypes.byref(created), ctypes.byref(exited), ctypes.byref(kt), ctypes.byref(ut)):
            return None
        memory = _WinProcessMemory()
        memory.cb = ctypes.sizeof(memory)
        mem_ok = psapi.GetProcessMemoryInfo(handle, ctypes.byref(memory), memory.cb)
        io = _WinIO()
        io_ok = kernel.GetProcessIoCounters(handle, ctypes.byref(io))
        return {"identity": str(_filetime(created)), "cpu_100ns": _filetime(kt) + _filetime(ut),
                "working_set_bytes": memory.rss if mem_ok else None,
                "private_commit_bytes": memory.commit if mem_ok else None,
                "io_read_bytes": io.read_bytes if io_ok else None,
                "io_write_bytes": io.write_bytes if io_ok else None}
    finally:
        kernel.CloseHandle(handle)


def _valid_pid(raw):
    return bool(raw and len(raw) <= 10 and raw.isascii() and raw.isdigit() and 0 < int(raw) <= 0xFFFFFFFF)


def _process_arg(value):
    label, sep, raw = value.partition("=")
    if not sep or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", label) or not _valid_pid(raw):
        raise argparse.ArgumentTypeError("process must be LABEL=positive_PID")
    return label, int(raw)


def _process_file_arg(value):
    label, sep, raw = value.partition("=")
    if not sep or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", label) or not Path(raw).is_absolute():
        raise argparse.ArgumentTypeError("process file must be LABEL=absolute_path")
    return label, Path(raw)


def read_pid_file(path):
    try:
        flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(path, flags)
        with os.fdopen(fd, "r", encoding="ascii") as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                return None, "pid_file_invalid"
            value = stream.read(65).strip()
    except FileNotFoundError:
        return None, "pid_file_pending"
    except (OSError, UnicodeError):
        return None, "pid_file_unavailable"
    if not _valid_pid(value):
        return None, "pid_file_invalid"
    return int(value), None


def _positive(value):
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        raise argparse.ArgumentTypeError("must be a positive finite number")
    return number


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path, help="new absolute JSONL output path")
    parser.add_argument("--interval", required=True, type=_positive, help="sampling interval in seconds")
    parser.add_argument("--duration", required=True, type=_positive, help="total sampling duration in seconds")
    parser.add_argument("--process", action="append", type=_process_arg, default=[], help="LABEL=PID; repeat for each owned process")
    parser.add_argument("--process-file", action="append", type=_process_file_arg, default=[], help="LABEL=absolute_PID_file; publish after monitor starts")
    parser.add_argument("--gpu", choices=("auto", "off"), default="auto")
    args = parser.parse_args(argv)
    labels = [label for label, _ in args.process] + [label for label, _ in args.process_file]
    if len(set(labels)) != len(labels):
        parser.error("process labels must be unique")
    if any(path.exists() for _, path in args.process_file):
        parser.error("process files must not exist before sampling starts")
    if sys.platform == "win32":
        kernel, psapi = _windows_api()
        system = lambda: _windows_system(kernel)
        memory = lambda: _windows_memory(kernel)
        process = lambda pid: _windows_process(pid, kernel, psapi)
        network = _windows_network
    elif sys.platform.startswith("linux"):
        system, memory, process = _linux_system, _linux_memory, _linux_process
        network = _linux_network
    else:
        parser.error("supported systems are Windows and Linux")
    try:
        output = open_new_output(args.output)
    except (OSError, ValueError):
        parser.exit(2, "resource monitor: output could not be created (absolute, new path required)\n")
    prior_system, previous, identities = None, {}, {}
    previous_network, previous_network_at = None, None
    bindings = dict(args.process)
    pid_files = dict(args.process_file)
    started = time.monotonic()
    hardware = {"cpu_model": cpu_model(), "logical_processors": os.cpu_count(),
                "os": platform.system(), "os_release": platform.release()}
    try:
        with output:
            while True:
                now = time.monotonic()
                wall_start = time.time_ns()
                counters = system()
                overall = None
                if counters and prior_system:
                    total = counters["total"] - prior_system["total"]
                    idle = counters["idle"] - prior_system["idle"]
                    if total > 0 and 0 <= idle <= total:
                        overall = 100 * (1 - idle / total)
                prior_system = counters
                network_counters = network()
                network_seconds = now - previous_network_at if previous_network_at is not None else 0
                network_rate = network_rates(previous_network, network_counters, network_seconds)
                network_interfaces = {}
                for name, values in (network_counters or {}).items():
                    prior = {name: previous_network[name]} if previous_network and name in previous_network else None
                    rate = network_rates(prior, {name: values}, network_seconds)
                    network_interfaces[str(name)] = {"received_bytes": values[0], "sent_bytes": values[1],
                                                     "received_bytes_per_second": rate["received_bytes_per_second"] if rate else None,
                                                     "sent_bytes_per_second": rate["sent_bytes_per_second"] if rate else None}
                network_sample = {"status": "ok" if network_counters is not None else "unavailable",
                                  "interface_count": len(network_counters) if network_counters is not None else None,
                                  "semantics": "sum_of_interface_counters_may_double_count_virtual_adapters",
                                  "interfaces": network_interfaces,
                                  "received_bytes_per_second": network_rate["received_bytes_per_second"] if network_rate else None,
                                  "sent_bytes_per_second": network_rate["sent_bytes_per_second"] if network_rate else None}
                previous_network, previous_network_at = network_counters, now
                procs = {}
                for label in labels:
                    if label not in bindings:
                        pid, reason = read_pid_file(pid_files[label])
                        if reason:
                            procs[label] = {"available": False, "reason": reason}
                            continue
                        bindings[label] = pid
                    pid = bindings[label]
                    current = process(pid)
                    status = identity_status(identities, label, current)
                    if status != "ok":
                        procs[label] = {"available": False, "reason": status, "pid": pid}
                        continue
                    prev = previous.get(label)
                    rate = cpu_rate(prev[0], current["cpu_100ns"], now - prev[1]) if prev else None
                    previous[label] = (current["cpu_100ns"], now)
                    del current["identity"]
                    current.update(available=True, cpu_percent_one_core=rate, pid=pid)
                    procs[label] = current
                try:
                    disk = shutil.disk_usage(args.output.parent)
                    disk_result = {"total_bytes": disk.total, "free_bytes": disk.free}
                except OSError:
                    disk_result = {"total_bytes": None, "free_bytes": None}
                row = {"schema": "routecache_resource_sample_v1", "wall_unix_ns": wall_start,
                       "elapsed_ns": int((now - started) * 1_000_000_000), "system_cpu_percent": overall,
                       "hardware": hardware, "memory": memory(), "disk": disk_result, "network": network_sample, "processes": procs,
                       "gpu": read_gpu(args.gpu == "auto", min(2.0, args.interval))}
                sample_end = time.monotonic()
                row["sampling_duration_ns"] = int((sample_end - now) * 1_000_000_000)
                row["sampling_end_elapsed_ns"] = int((sample_end - started) * 1_000_000_000)
                row["target_duration_ns"] = int(args.duration * 1_000_000_000)
                row["completed"] = sample_end - started >= args.duration
                output.write(json.dumps(row, separators=(",", ":"), allow_nan=False) + "\n")
                output.flush()
                if row["completed"]:
                    break
                remaining = args.duration - (time.monotonic() - started)
                if remaining <= 0:
                    continue
                time.sleep(min(args.interval, remaining))
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
