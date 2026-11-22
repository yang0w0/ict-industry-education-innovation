"""Private Windows CPU-contention diagnostic; import and CLI never set affinity.

Actual binding is available only through an explicit owned-process Python API.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from contextlib import contextmanager
import ctypes
from ctypes import wintypes
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys

sys.dont_write_bytecode = True
SCHEMA = "routecache-owned-affinity-v1"
SEMANTIC_ROLES = frozenset({"embedding", "reranker", "qdrant"})
GATEWAY_ROLES = frozenset({"gateway", "baseline", "aiperf", "mock-1", "mock-2", "mock-3", "mock-4"})


class AffinityError(RuntimeError):
    pass


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()).hexdigest()


def file_sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def parse_core_records(data, pointer_bytes=8):
    """Parse variable-size SYSTEM_LOGICAL_PROCESSOR_INFORMATION_EX records.

    PROCESSOR_RELATIONSHIP GroupCount remains at byte 22, GroupMask at 24;
    newer RelativePerformance/RelativeEfficiency replace reserved bytes only.
    """
    if pointer_bytes != 8:
        raise AffinityError("64-bit Python is required; WOW64 masks are not admissible")
    offset, cores = 0, []
    while offset < len(data):
        if len(data) - offset < 8:
            raise AffinityError("truncated logical processor record header")
        relationship, size = struct.unpack_from("<II", data, offset)
        if size < 8 or offset + size > len(data):
            raise AffinityError("invalid logical processor record size")
        if relationship != 0 or size < 48:
            raise AffinityError("unexpected or incomplete processor-core relationship")
        flags, efficiency = struct.unpack_from("<BB", data, offset + 8)
        count = struct.unpack_from("<H", data, offset + 30)[0]
        if count != 1 or size != 32 + 16 * count:
            raise AffinityError("core spans multiple processor groups or has an unsupported record layout")
        mask, group = struct.unpack_from("<QH", data, offset + 32)
        logical = [bit for bit in range(64) if mask & (1 << bit)]
        if not logical or bool(flags & 1) != (len(logical) > 1):
            raise AffinityError("empty core mask or inconsistent SMT evidence")
        cores.append({"group": group, "mask": mask, "mask_hex": hex(mask),
                      "logical_processors": logical, "smt_count": len(logical),
                      "hardware_smt_flag": bool(flags & 1), "efficiency_class": efficiency})
        offset += size
    if not cores:
        raise AffinityError("no physical cores reported")
    cores.sort(key=lambda c: (c["group"], c["logical_processors"][0]))
    for index, core in enumerate(cores):
        core["core_index"] = index
    return cores


def build_balanced_plan(topology):
    """Use every reported whole core; never silently drop an unpaired core."""
    if topology["pointer_bits"] != 64 or topology["active_processor_groups"] != 1:
        raise AffinityError("only a single processor group and native 64-bit masks are supported")
    buckets, seen, union = defaultdict(list), set(), 0
    for core in topology["cores"]:
        mask = core["mask"]
        if core["group"] != 0 or mask <= 0 or mask >= 1 << 64 or union & mask:
            raise AffinityError("overlapping, empty, out-of-range or multi-group physical core masks")
        if core["core_index"] in seen or mask.bit_count() != core["smt_count"]:
            raise AffinityError("duplicate core identity or inconsistent logical processor count")
        seen.add(core["core_index"])
        union |= mask
        buckets[(core["efficiency_class"], core["smt_count"])].append(core)
    if not buckets or union != topology["system_affinity_mask"]:
        raise AffinityError("core topology does not exactly cover the active system affinity mask")
    groups = {name: {"mask": 0, "core_indices": [], "classes": []} for name in ("A", "B")}
    for (efficiency, smt), cores in sorted(buckets.items()):
        if len(cores) % 2:
            raise AffinityError(f"cannot balance efficiency_class={efficiency}, smt_count={smt}: {len(cores)} physical cores")
        ordered = sorted(cores, key=lambda core: core["logical_processors"][0])
        for index, core in enumerate(ordered):
            group = groups["A" if index % 2 == 0 else "B"]
            group["mask"] |= core["mask"]
            group["core_indices"].append(core["core_index"])
        for group in groups.values():
            group["classes"].append({"efficiency_class": efficiency, "smt_count_per_core": smt,
                                     "physical_cores": len(cores) // 2, "logical_processors": (len(cores) // 2) * smt})
    for group in groups.values():
        group["mask_hex"] = hex(group["mask"])
        group["physical_cores"] = len(group["core_indices"])
        group["logical_processors"] = group["mask"].bit_count()
    if not groups["A"]["mask"] or groups["A"]["mask"] & groups["B"]["mask"]:
        raise AffinityError("empty or overlapping disjoint groups")
    return {"schema": SCHEMA, "topology_sha256": digest(topology), "processor_group": 0,
            "groups": groups, "profiles": {
                "shared": {"semantic": "A", "gateway_load": "A"},
                "disjoint": {"semantic": "A", "gateway_load": "B"}},
            "exclusive_host_cpu_claim": False,
            "comparison_scope": "new matched shared/disjoint windows only; historical unaffinitized windows are not causal controls"}


def target_group(profile, role):
    if profile not in ("shared", "disjoint"):
        raise AffinityError("unknown affinity profile")
    if role in SEMANTIC_ROLES:
        return "A"
    if role in GATEWAY_ROLES:
        return "A" if profile == "shared" else "B"
    raise AffinityError(f"unrecognized owned-process role: {role}")


@dataclass(frozen=True)
class ProcessIdentity:
    pid: int
    created_filetime_100ns: int
    parent_pid: int


@dataclass(frozen=True)
class OwnedTree:
    """Root-supplied exact creation-time authorization, checked again by handle."""
    owner: ProcessIdentity
    root: ProcessIdentity
    members: tuple[ProcessIdentity, ...]
    provenance: str = "root_supplied_verified_owned_pid_tree"


def descendant_ids(root_pid, snapshot):
    included = {root_pid}
    while True:
        found = {pid for pid, parent in snapshot.items() if parent in included and pid not in included}
        if not found:
            return included
        included.update(found)


class WindowsAPI:
    def __init__(self):
        if os.name != "nt" or ctypes.sizeof(ctypes.c_void_p) != 8:
            raise AffinityError("native 64-bit Windows Python is required")
        self.kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        k = self.kernel
        k.GetLogicalProcessorInformationEx.argtypes = [wintypes.DWORD, ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD)]
        k.GetLogicalProcessorInformationEx.restype = wintypes.BOOL
        k.GetActiveProcessorGroupCount.argtypes = []
        k.GetActiveProcessorGroupCount.restype = wintypes.WORD
        k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        k.OpenProcess.restype = wintypes.HANDLE
        k.CloseHandle.argtypes = [wintypes.HANDLE]
        k.CloseHandle.restype = wintypes.BOOL
        k.GetProcessId.argtypes = [wintypes.HANDLE]
        k.GetProcessId.restype = wintypes.DWORD
        k.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
        k.GetProcessTimes.restype = wintypes.BOOL
        k.GetProcessAffinityMask.argtypes = [wintypes.HANDLE, ctypes.POINTER(ctypes.c_size_t), ctypes.POINTER(ctypes.c_size_t)]
        k.GetProcessAffinityMask.restype = wintypes.BOOL
        k.SetProcessAffinityMask.argtypes = [wintypes.HANDLE, ctypes.c_size_t]
        k.SetProcessAffinityMask.restype = wintypes.BOOL
        k.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        k.WaitForSingleObject.restype = wintypes.DWORD
        k.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
        k.CreateToolhelp32Snapshot.restype = wintypes.HANDLE

        class ProcessEntry(ctypes.Structure):
            _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                        ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                        ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", wintypes.LONG), ("dwFlags", wintypes.DWORD),
                        ("szExeFile", wintypes.WCHAR * 260)]
        self.ProcessEntry = ProcessEntry
        for name in ("Process32FirstW", "Process32NextW"):
            function = getattr(k, name)
            function.argtypes = [wintypes.HANDLE, ctypes.POINTER(ProcessEntry)]
            function.restype = wintypes.BOOL

    def fail(self, operation):
        raise AffinityError(f"{operation} failed; Win32 error={ctypes.get_last_error()}")

    @contextmanager
    def opened(self, pid, writable=False):
        # Query + synchronize only for dry-run; no SET_INFORMATION permission.
        rights = 0x1000 | 0x0400 | 0x100000 | (0x0200 if writable else 0)
        handle = self.kernel.OpenProcess(rights, False, pid)
        if not handle:
            self.fail("OpenProcess")
        try:
            yield handle
        finally:
            self.kernel.CloseHandle(handle)

    def handle_identity(self, handle, parent_pid):
        if self.kernel.WaitForSingleObject(handle, 0) != 258:
            raise AffinityError("owned process exited or liveness cannot be proved")
        values = [wintypes.FILETIME() for _ in range(4)]
        if not self.kernel.GetProcessTimes(handle, *[ctypes.byref(value) for value in values]):
            self.fail("GetProcessTimes")
        pid = self.kernel.GetProcessId(handle)
        if not pid:
            self.fail("GetProcessId")
        created = values[0].dwLowDateTime | (values[0].dwHighDateTime << 32)
        return ProcessIdentity(pid, created, parent_pid)

    def process_snapshot(self):
        handle = self.kernel.CreateToolhelp32Snapshot(2, 0)
        if not handle or handle == ctypes.c_void_p(-1).value:
            self.fail("CreateToolhelp32Snapshot")
        try:
            entry, rows = self.ProcessEntry(), {}
            entry.dwSize = ctypes.sizeof(entry)
            if not self.kernel.Process32FirstW(handle, ctypes.byref(entry)):
                self.fail("Process32FirstW")
            while True:
                rows[int(entry.th32ProcessID)] = int(entry.th32ParentProcessID)
                if not self.kernel.Process32NextW(handle, ctypes.byref(entry)):
                    if ctypes.get_last_error() != 18:
                        self.fail("Process32NextW")
                    return rows
        finally:
            self.kernel.CloseHandle(handle)

    def affinity(self, handle):
        process, system = ctypes.c_size_t(), ctypes.c_size_t()
        if not self.kernel.GetProcessAffinityMask(handle, ctypes.byref(process), ctypes.byref(system)):
            self.fail("GetProcessAffinityMask")
        if not process.value or not system.value:
            raise AffinityError("zero or cross-group process affinity is unsupported")
        return process.value, system.value

    def set_affinity(self, handle, mask):
        if not self.kernel.SetProcessAffinityMask(handle, mask):
            self.fail("SetProcessAffinityMask")

    def topology(self):
        size = wintypes.DWORD()
        if self.kernel.GetLogicalProcessorInformationEx(0, None, ctypes.byref(size)) or ctypes.get_last_error() != 122 or not size.value:
            self.fail("GetLogicalProcessorInformationEx sizing")
        buffer = ctypes.create_string_buffer(size.value)
        if not self.kernel.GetLogicalProcessorInformationEx(0, buffer, ctypes.byref(size)):
            self.fail("GetLogicalProcessorInformationEx")
        groups = int(self.kernel.GetActiveProcessorGroupCount())
        with self.opened(os.getpid()) as handle:
            _, system = self.affinity(handle)
        return {"api": "GetLogicalProcessorInformationEx(RelationProcessorCore)", "pointer_bits": 64,
                "active_processor_groups": groups, "system_affinity_mask": system,
                "cores": parse_core_records(buffer.raw[:size.value])}


def registered_popen_record(process, arm_processes, role=None):
    records = [item for item in arm_processes if isinstance(item, (list, tuple)) and len(item) == 3 and item[1] is process]
    if not isinstance(process, subprocess.Popen) or len(records) != 1:
        raise AffinityError("root process is not a uniquely Arm-registered real Popen object")
    name, _, args = records[0]
    if not isinstance(args, (list, tuple)) or not isinstance(process.args, (list, tuple)) or list(args) != list(process.args):
        raise AffinityError("Popen args do not match their owned Arm registration")
    if role is not None and name != role:
        raise AffinityError("hook role differs from the owned Arm registration")
    return records[0]


def capture_owned_popen(process, arm_processes, api=None, role=None):
    """The exact live Popen and its retained handle are required, not a PID/name."""
    api = api or WindowsAPI()
    registered_popen_record(process, arm_processes, role)
    if process.poll() is not None:
        raise AffinityError("Arm-registered process has already exited")
    snapshot = api.process_snapshot()
    if snapshot.get(process.pid) != os.getpid():
        raise AffinityError("Popen process is not a direct child of the current runner")
    root = api.handle_identity(int(process._handle), os.getpid())
    if root.pid != process.pid:
        raise AffinityError("Popen handle does not identify its PID")
    with api.opened(os.getpid()) as handle:
        owner = api.handle_identity(handle, snapshot.get(os.getpid(), 0))
    members = []
    for pid in sorted(descendant_ids(root.pid, snapshot)):
        with api.opened(pid) as handle:
            identity = api.handle_identity(handle, snapshot[pid])
        if pid == root.pid and identity != root:
            raise AffinityError("owned root PID was reused")
        members.append(identity)
    return OwnedTree(owner, root, tuple(members), "arm_registered_popen_retained_handle")


def apply_owned_tree(authorization, mask, *, dry_run=True, api=None):
    """Validate all exact identities before any write, with held process handles.

    Root owns the supplied authorization. New/unlisted descendants fail closed;
    no unrelated process is ever selected by image name, port or broad filter.
    """
    api = api or WindowsAPI()
    if not isinstance(authorization, OwnedTree) or mask <= 0 or mask >= 1 << 64:
        raise AffinityError("missing exact owned-tree authorization or invalid mask")
    members = {item.pid: item for item in authorization.members}
    if len(members) != len(authorization.members) or members.get(authorization.root.pid) != authorization.root:
        raise AffinityError("duplicate or missing authorized root/member")
    if authorization.owner.pid in members or authorization.root.parent_pid != authorization.owner.pid:
        raise AffinityError("tree includes the runner or root has an unrelated owner")
    snapshot = api.process_snapshot()
    if descendant_ids(authorization.root.pid, snapshot) != set(members):
        raise AffinityError("owned descendants changed; recapture exact identities before binding")
    held, changes, rows = [], [], []
    try:
        for identity in (authorization.owner, *authorization.members):
            if snapshot.get(identity.pid) != identity.parent_pid:
                raise AffinityError("owned process parent identity changed")
            manager = api.opened(identity.pid, writable=(not dry_run and identity.pid != authorization.owner.pid))
            handle = manager.__enter__()
            held.append((identity, handle, manager))
            if api.handle_identity(handle, identity.parent_pid) != identity:
                raise AffinityError("owned process creation FILETIME mismatch; possible PID reuse")
        for identity in authorization.members:
            parent = authorization.owner if identity.pid == authorization.root.pid else members.get(identity.parent_pid)
            if parent is None or identity.created_filetime_100ns < parent.created_filetime_100ns:
                raise AffinityError("unproved parent chain or child predates its authorized parent")
        targets = sorted(held[1:], key=lambda row: (row[0].pid != authorization.root.pid, row[0].created_filetime_100ns))
        for identity, handle, _ in targets:
            before, system = api.affinity(handle)
            if mask & ~system:
                raise AffinityError("requested mask lies outside the current system affinity")
            rows.append({**asdict(identity), "before_mask": before, "before_mask_hex": hex(before),
                         "target_mask": mask, "target_mask_hex": hex(mask), "actual_after_mask": None})
        if not dry_run:
            for row, (_, handle, _) in zip(rows, targets):
                api.set_affinity(handle, mask)
                changes.append((handle, row["before_mask"]))
                after, _ = api.affinity(handle)
                row["actual_after_mask"] = after
                if after != mask:
                    raise AffinityError("post-set process affinity verification failed")
            if descendant_ids(authorization.root.pid, api.process_snapshot()) != set(members):
                raise AffinityError("descendant set changed during binding; window is not admitted")
        return {"schema": SCHEMA, "at_utc": utc_now(), "dry_run": dry_run,
                "set_calls": 0 if dry_run else len(changes), "owner": asdict(authorization.owner),
                "root": asdict(authorization.root), "provenance": authorization.provenance,
                "members": rows, "future_children_inherit_parent_affinity": True,
                "startup_before_hook_is_unmeasured": True, "exclusive_host_cpu_claim": False}
    except Exception:
        # All rollback handles remain bound to the already-validated owned
        # instances, even if their numeric PIDs exit/recycle in the meantime.
        rollback_errors = []
        for handle, before in reversed(changes):
            try:
                api.set_affinity(handle, before)
            except Exception as error:
                rollback_errors.append(str(error))
        if rollback_errors:
            raise AffinityError("binding failed and owned-handle rollback was incomplete: " + "; ".join(rollback_errors))
        raise
    finally:
        for _, _, manager in reversed(held):
            manager.__exit__(None, None, None)


def make_start_hook(profile, plan, expected_plan_sha256, expected_tool_sha256, *, dry_run=True):
    """Return hook(process, role, arm), for an independently frozen experiment.

    Existing cache/threads/slots campaigns must leave their hook disabled.
    """
    if digest(plan) != expected_plan_sha256 or file_sha(__file__) != expected_tool_sha256:
        raise AffinityError("affinity plan/tool differs from the frozen new experiment manifest")
    api = WindowsAPI()
    if build_balanced_plan(api.topology()) != plan:
        raise AffinityError("live hardware topology no longer matches the frozen plan")
    target_group(profile, "gateway")

    def hook(process, role, arm):
        group = target_group(profile, role)
        authorization = capture_owned_popen(process, arm.processes, api, role)
        try:
            receipt = apply_owned_tree(authorization, plan["groups"][group]["mask"], dry_run=dry_run, api=api)
            receipt.update(profile=profile, role=role, group=group, plan_sha256=expected_plan_sha256, tool_sha256=expected_tool_sha256)
        except Exception as error:
            receipt = {"schema": SCHEMA, "at_utc": utc_now(), "profile": profile, "role": role, "group": group,
                       "status": "FAIL_CLOSED", "dry_run": dry_run, "error": str(error), "root": asdict(authorization.root)}
            with (Path(arm.folder) / "affinity-receipts.jsonl").open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(receipt, ensure_ascii=True) + "\n")
            raise
        with (Path(arm.folder) / "affinity-receipts.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(receipt, ensure_ascii=True) + "\n")
    return hook


def read_only_self_probe(api):
    """Exercise Windows handle/FILETIME/snapshot wrappers without any setter."""
    snapshot = api.process_snapshot()
    pid = os.getpid()
    if pid not in snapshot:
        raise AffinityError("observer is missing from the read-only process snapshot")
    with api.opened(pid) as handle:
        identity = api.handle_identity(handle, snapshot[pid])
        process_mask, system_mask = api.affinity(handle)
    return {**asdict(identity), "process_affinity_mask": process_mask, "system_affinity_mask": system_mask,
            "process_affinity_changed": False, "observation_only_not_an_authorized_target": True}


def main():
    parser = argparse.ArgumentParser(description="Read-only Windows physical-core/SMT/efficiency topology and balanced affinity plan")
    parser.add_argument("--out", type=Path, help="JSON dry-run receipt; no PID or apply option is provided")
    args = parser.parse_args()
    result = {"schema": SCHEMA, "at_utc": utc_now(), "dry_run": True, "set_calls": 0,
              "exclusive_host_cpu_claim": False, "status": "UNKNOWN"}
    code = 0
    try:
        api = WindowsAPI()
        topology = api.topology()
        result["topology"] = topology
        result["read_only_observer"] = read_only_self_probe(api)
        result["plan"] = build_balanced_plan(topology)
        result["plan_sha256"] = digest(result["plan"])
        result["status"] = "READY_NOT_EXECUTED"
    except Exception as error:
        result.update(status="FAIL_CLOSED", error=str(error))
        code = 2
    text = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    print(text, end="")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
