"""One coordinator-owned run of the unchanged functional suite, after performance.

Preparation does not execute this file. Usage: python run_functional_regression.py --run
The 600-second work deadline is followed by bounded, handle-owned cleanup.
"""
import argparse
import ctypes
from ctypes import wintypes
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import time
import traceback
import uuid

sys.dont_write_bytecode = True
import psutil

ROOT = Path(__file__).resolve().parent
BENCH = ROOT / "bench"
CONFIG = ROOT / "functional-regression.gateway.yaml"
ADMIN_CONFIG = ROOT / "functional-regression.admin.gateway.yaml"
MANIFEST_SHA = "7ede8b3530fc92e45e54ad8302624de2f7ba69066fbd601f63912e5a38a161fa"
CONFIG_SHA = "5aba7b5a43dd3cc6e2b76111b2c6c1ae9e775f9991a45e19fcc25c512b195cb5"
ADMIN_CONFIG_SHA = "cd3a1cad49057e992ac4d08440924e81aed66a226513efc9e08aba6dcdd95ae5"
PORTS = [9001, 9002, 9003, 19590]
LOCKS = [BENCH / "runtime.lock.json", ROOT / "recovery-runtime.lock.json"]
FUNCTIONAL_LOCK = ROOT / "functional-regression.runtime.lock.json"
INVOCATION = ROOT / "functional-regression.invocation.json"
RETRY_INVOCATION = ROOT / "functional-regression.retry-02.invocation.json"
ADMIN_RETRY_INVOCATION = ROOT / "functional-regression.retry-03.invocation.json"
V2_RECEIPT_SHA = "4b85da10d94d54091d1191cdb9c47613053ce912fa6568c1ca55cd22285151be"
V2_INVOCATION_SHA = "dcebfcfa7e7b7d6e70bf71b6d01a616b9eae6291a5e69e459e4ca31c80237aad"
V2_LOG_SHA = "39ffd786d5cd910d54f2a8e63be9e56108b410e5a4adb1e8bfb366c7f8946ba9"
V1_RECEIPT_SHA = "86799b92d3c69c06dcffd4c4a75f89949fe660412d4e23ae0ed7b660df3c5876"
V1_INVOCATION_SHA = "080e8ddbb77e731be02d3a428b6fc988d55bf4388db71a376963ced8a84a89e0"
REPLACEMENT = ROOT / "runs-recovery-01" / "C128_CAND_FEEDBACK_ONLY"
WORK_SECONDS = 600
CLEANUP_SECONDS = 35


def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def write(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def exclusive(path, value):
    with Path(path).open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)


def no_performance_lock():
    occupied = [str(p) for p in LOCKS if p.exists()]
    if occupied:
        raise RuntimeError("performance/recovery still owns runtime: " + ", ".join(occupied))


def performance_gate(manifest):
    no_performance_lock()
    if len(manifest["arms"]) != 18 or len({a["name"] for a in manifest["arms"]}) != 18:
        raise RuntimeError("expected exactly 18 distinct logical benchmark groups")
    protocol_path = ROOT / "recovery-protocol.json"
    protocol = read(protocol_path) if protocol_path.exists() else None
    if protocol and protocol["manifest_sha256"] != MANIFEST_SHA:
        raise RuntimeError("recovery protocol refers to another manifest")
    allowed = {a["name"]: (BENCH / "runs" / a["name"]).resolve() for a in manifest["arms"]}
    if protocol:
        for name, folder in protocol.get("target_directories", {}).items():
            expected = REPLACEMENT.resolve() if name == "C128_CAND_FEEDBACK_ONLY" else allowed.get(name)
            if expected is None or Path(folder).resolve() != expected:
                raise RuntimeError("unapproved recovery directory: " + str(folder))
    groups = []
    for arm in manifest["arms"]:
        original = allowed[arm["name"]] / "receipt.json"
        chosen = original
        if not original.exists() or read(original).get("state") != "complete":
            if arm["name"] != "C128_CAND_FEEDBACK_ONLY":
                raise RuntimeError("logical group incomplete: " + arm["name"])
            if protocol and Path(protocol["analysis_mapping"]["successful_replacement"]).resolve() != REPLACEMENT.resolve():
                raise RuntimeError("replacement mapping is outside the approved directory")
            chosen = REPLACEMENT / "receipt.json"
        receipt = read(chosen)
        if receipt.get("state") != "complete":
            raise RuntimeError("logical group incomplete: " + arm["name"])
        for key in ("name", "concurrency", "mode", "candidate", "semantic", "gateway_binary"):
            if receipt.get(key) != arm.get(key):
                raise RuntimeError("benchmark receipt identity differs: " + arm["name"] + "/" + key)
        if set(receipt.get("ports_free", [])) != set([19401, 19402, 19403, 19404, 19490, 19491, 19433, 19434, 19481, 19482]):
            raise RuntimeError("benchmark group not cleanly closed: " + arm["name"])
        groups.append(dict(name=arm["name"], receipt=str(chosen), sha256=sha(chosen), replacement=chosen != original))
    no_performance_lock()
    return groups


def listeners():
    return [dict(port=c.laddr.port, address=c.laddr.ip, pid=c.pid)
            for c in psutil.net_connections(kind="tcp")
            if c.status == psutil.CONN_LISTEN and c.laddr.port in PORTS]


def ports_empty():
    found = listeners()
    if found:
        raise RuntimeError("refusing occupied functional ports: " + json.dumps(found))
    for port in PORTS:
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", port))


class Handles:
    """Keep original Windows handles, including any captured suite descendants."""
    def __init__(self, folder, owned):
        if os.name != "nt":
            raise RuntimeError("this reviewed runner requires Windows process handles")
        self.folder, self.owned = folder, owned
        self.records, self.events, self.unproven = [], [], []
        self.k = ctypes.WinDLL("kernel32", use_last_error=True)
        self.k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        self.k.OpenProcess.restype = wintypes.HANDLE
        self.k.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
        self.k.GetProcessTimes.restype = wintypes.BOOL
        self.k.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        self.k.WaitForSingleObject.restype = wintypes.DWORD
        self.k.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
        self.k.TerminateProcess.restype = wintypes.BOOL
        self.k.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        self.k.GetExitCodeProcess.restype = wintypes.BOOL
        self.k.CloseHandle.argtypes = [wintypes.HANDLE]
        self.k.CloseHandle.restype = wintypes.BOOL

    def creation(self, handle):
        times = [wintypes.FILETIME() for _ in range(4)]
        if not self.k.GetProcessTimes(handle, *[ctypes.byref(t) for t in times]):
            raise ctypes.WinError(ctypes.get_last_error())
        return (times[0].dwHighDateTime << 32) | times[0].dwLowDateTime

    def exited(self, record):
        status = self.k.WaitForSingleObject(record["_handle"], 0)
        if status not in (0, 258):
            raise ctypes.WinError(ctypes.get_last_error())
        return status == 0

    def current_matches(self, record):
        if self.exited(record):
            return False
        handle = self.k.OpenProcess(0x1000 | 0x100000, False, record["pid"])
        if not handle:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            return self.creation(handle) == record["creation_filetime_100ns"]
        finally:
            self.k.CloseHandle(handle)

    def add_root(self, name, proc, command):
        handle = int(proc._handle)
        stamp = self.creation(handle)
        entry = dict(name=name, pid=proc.pid, creation_filetime_100ns=stamp,
                     creation_unix=stamp / 1e7 - 11644473600, command=command,
                     kind="root", forced=False, _handle=handle, _popen=proc, _close_handle=False)
        self.records.append(entry)  # Register before subsequent verification can fail.
        actual = Path(psutil.Process(proc.pid).exe()).resolve()
        if not self.current_matches(entry) or actual != Path(command[0]).resolve():
            raise RuntimeError("owned process identity mismatch: " + name)
        entry["actual_exe"] = str(actual)
        self.persist()
        return entry

    def capture_descendants(self, root):
        if self.exited(root):
            return
        if not self.current_matches(root):
            if self.exited(root):
                return
            raise RuntimeError("suite root identity changed")
        known = {(r["pid"], r["creation_filetime_100ns"]) for r in self.records}
        try:
            children = psutil.Process(root["pid"]).children(recursive=True)
        except psutil.NoSuchProcess:
            if self.exited(root):
                return
            raise
        for child in children:
            handle = None
            try:
                handle = self.k.OpenProcess(0x1000 | 0x100000 | 0x1, False, child.pid)
                if not handle:
                    if not child.is_running():
                        continue
                    raise ctypes.WinError(ctypes.get_last_error())
                stamp = self.creation(handle)
                if (child.pid, stamp) in known:
                    continue
                # A reused parent PID would be newer than its supposed child.
                node, child_stamp, lineage = child, stamp, []
                while node.pid != root["pid"]:
                    parent = node.parent()
                    if parent is None or parent.pid in lineage or len(lineage) > 64:
                        raise RuntimeError("unproven descendant lineage")
                    parent_stamp = round((parent.create_time() + 11644473600) * 1e7)
                    if parent_stamp > child_stamp + 10000:
                        raise RuntimeError("reused descendant parent PID")
                    lineage.append(parent.pid)
                    node, child_stamp = parent, parent_stamp
                if abs(node.create_time() - root["creation_unix"]) > 0.001:
                    raise RuntimeError("descendant ancestor identity differs")
                if not self.current_matches(root):
                    if self.exited(root):
                        self.events.append(dict(event="suite_exited_during_descendant_capture", pid=child.pid))
                        return
                    raise RuntimeError("descendant root identity changed")
                self.records.append(dict(name="suite-descendant", pid=child.pid,
                    creation_filetime_100ns=stamp, creation_unix=stamp / 1e7 - 11644473600,
                    kind="descendant", parent_chain=lineage, actual_exe=child.exe(), forced=False,
                    _handle=handle, _close_handle=True))
                handle = None
            except (RuntimeError, OSError, psutil.Error) as exc:
                # Parent chains race with short-lived Go processes. An unproven
                # candidate is diagnostic data, never permission to signal/kill.
                if handle and self.exited({"_handle": handle}):
                    self.events.append(dict(event="transient_descendant_exited_before_capture", pid=child.pid, diagnostic=repr(exc)))
                    continue
                try:
                    if not child.is_running():
                        self.events.append(dict(event="transient_descendant_exited_before_capture", pid=child.pid, diagnostic=repr(exc)))
                        continue
                except psutil.Error:
                    pass
                try:
                    stamp = self.creation(handle) if handle else None
                except OSError:
                    self.k.CloseHandle(handle)
                    handle, stamp = None, None
                key = (child.pid, stamp)
                if not any((r["pid"], r.get("creation_filetime_100ns")) == key for r in self.unproven):
                    try:
                        created = child.create_time()
                    except (psutil.Error, OSError):
                        created = None
                    self.unproven.append(dict(pid=child.pid, creation_filetime_100ns=stamp,
                        creation_unix=created, reason=repr(exc), observer_root_pid=root["pid"],
                        ownership="UNPROVEN_DO_NOT_SIGNAL_OR_KILL", _handle=handle))
                    handle = None
            finally:
                if handle:
                    self.k.CloseHandle(handle)
        self.persist()

    def unproven_snapshot(self):
        rows = []
        for record in self.unproven:
            row = {k: v for k, v in record.items() if not k.startswith("_")}
            if record["_handle"]:
                row["still_alive"] = not self.exited(record)
                row["original_handle_creation_matches"] = self.creation(record["_handle"]) == record["creation_filetime_100ns"]
            else:
                try:
                    current = psutil.Process(record["pid"]).create_time()
                    row["current_creation_unix"] = current
                    row["still_alive"] = None if record["creation_unix"] is None else abs(current - record["creation_unix"]) <= 0.001
                except psutil.NoSuchProcess:
                    row["still_alive"] = False
                except (psutil.Error, OSError) as exc:
                    row.update(still_alive=None, recheck_error=repr(exc))
            row["final_state"] = "EXITED" if row["still_alive"] is False else "UNKNOWN_UNOWNED_STILL_ALIVE_OR_UNQUERYABLE"
            rows.append(row)
        return rows

    def persist(self):
        for record in self.records:
            record["exited"] = self.exited(record)
            if record["exited"]:
                code = wintypes.DWORD()
                if self.k.GetExitCodeProcess(record["_handle"], ctypes.byref(code)):
                    record["exit_code_native"] = code.value
        write(self.folder / "owned-processes.json", [{k: v for k, v in r.items() if not k.startswith("_")} for r in self.records])
        write(self.folder / "ownership-events.json", self.events)
        write(self.folder / "unproven-descendants.json", self.unproven_snapshot())

    def close(self):
        begin = time.monotonic()
        errors = []
        for record in reversed(self.records):
            if record["kind"] != "root" or self.exited(record):
                continue
            try:
                if not self.current_matches(record):
                    raise RuntimeError("identity changed; refusing PID signal")
                record["interrupt_helper_exit"] = self.owned.interrupt_owned_console(record["pid"], timeout=3)
            except BaseException as exc:
                errors.append(dict(pid=record["pid"], step="interrupt", error=repr(exc)))
        graceful_until = min(begin + CLEANUP_SECONDS - 7, time.monotonic() + 15)
        while time.monotonic() < graceful_until and any(not self.exited(r) for r in self.records):
            time.sleep(0.1)
        for record in reversed(self.records):
            if self.exited(record):
                continue
            try:
                # Terminate the original native handle, never a numeric PID/tree.
                if not self.k.TerminateProcess(record["_handle"], 1):
                    raise ctypes.WinError(ctypes.get_last_error())
                record["forced"] = True
            except BaseException as exc:
                errors.append(dict(pid=record["pid"], step="terminate_original_handle", error=repr(exc)))
        until = begin + CLEANUP_SECONDS
        while time.monotonic() < until and any(not self.exited(r) for r in self.records):
            time.sleep(0.1)
        self.persist()
        all_exited = all(self.exited(r) for r in self.records)
        unproven = self.unproven_snapshot()
        unproven_closed = all(r["still_alive"] is False for r in unproven)
        for record in self.records:
            if record.get("_popen") is not None:
                record["_popen"].poll()
            if record["_close_handle"]:
                self.k.CloseHandle(record["_handle"])
        for record in self.unproven:
            if record["_handle"]:
                self.k.CloseHandle(record["_handle"])
        return dict(all_registered_handles_exited=all_exited, seconds=time.monotonic() - begin,
                    forced=any(r["forced"] for r in self.records), errors=errors,
                    unproven_descendants_all_exited=unproven_closed, unproven_descendants=unproven,
                    descendant_scope="captured proven descendants; not a claim of remote work release")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", help="explicit coordinator-only execution")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--retry-incomplete-v1", action="store_true", help="coordinator-authorized retry of the preserved v1 lineage-guard interruption only")
    parser.add_argument("--retry-admin-fixture-v2", action="store_true", help="coordinator-authorized retry of the two preserved v2 admin-fixture 403 failures only")
    parser.add_argument("--pwsh", type=Path)
    parser.add_argument("--go", type=Path)
    args = parser.parse_args()
    if not args.run:
        parser.error("preparation only unless the coordinator explicitly supplies --run")
    if args.retry_incomplete_v1 and args.retry_admin_fixture_v2:
        parser.error("select exactly one explicitly authorized recovery")
    attempt = "03" if args.retry_admin_fixture_v2 else ("02" if args.retry_incomplete_v1 else "01")
    out = (args.out or ROOT / ("functional-regression-" + attempt)).resolve()
    runtime_config = ADMIN_CONFIG if args.retry_admin_fixture_v2 else CONFIG
    runtime_config_sha = ADMIN_CONFIG_SHA if args.retry_admin_fixture_v2 else CONFIG_SHA
    if out.parent != ROOT or not out.name.startswith("functional-regression-"):
        raise SystemExit("output must be a fresh functional-regression-* direct child of artifact root")
    out.mkdir(exist_ok=False)
    token = uuid.uuid4().hex
    started, wall_started = time.monotonic(), time.time()
    deadline = started + WORK_SECONDS
    receipt = dict(state="starting", token=token, started_unix=wall_started, work_deadline_seconds=WORK_SECONDS,
                   cleanup_budget_seconds=CLEANUP_SECONDS, invoked_run_all=False, run_all_exit_code=None,
                   source_and_benchmark_modified=False, stdout_stderr="combined complete binary log")
    arm = handles = None
    phase_events, log_offset, carry = [], 0, b""
    lock_owned = False

    def check_time():
        if time.monotonic() >= deadline:
            raise TimeoutError("600-second functional work deadline reached")
        no_performance_lock()

    def save_receipt():
        receipt["elapsed_seconds"] = time.monotonic() - started
        write(out / "functional-receipt.json", receipt)

    def consume_titles():
        nonlocal log_offset, carry
        path = arm.folder / "run-all.log"
        if not path.exists():
            return
        with path.open("rb") as stream:
            stream.seek(log_offset)
            chunk = stream.read()
            log_offset = stream.tell()
        lines = (carry + chunk).split(b"\n")
        carry = lines.pop()
        for raw in lines:
            line = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", raw.decode("utf-8", errors="replace")).strip()
            if line.startswith("########") or line.startswith("---"):
                phase_events.append(dict(title=line, observed_elapsed_seconds=time.monotonic() - started,
                                         observation="stdout arrival; includes buffering/scheduling lag"))
        write(out / "suite-title-observations.json", phase_events)

    try:
        invocation = INVOCATION
        prior_v2 = None
        if args.retry_admin_fixture_v2:
            prior_path = ROOT / "functional-regression-02/functional-receipt.json"
            prior_log = ROOT / "functional-regression-02/runs/functional-regression/run-all.log"
            if sha(prior_path) != V2_RECEIPT_SHA or sha(RETRY_INVOCATION) != V2_INVOCATION_SHA or sha(prior_log) != V2_LOG_SHA:
                raise RuntimeError("preserved v2 setup failure evidence changed")
            prior_v2 = read(prior_path)
            if not (prior_v2.get("state") == "failed" and prior_v2.get("invoked_run_all") is True and
                    prior_v2.get("run_all_exit_code") == 1 and prior_v2.get("closure_pass") is True and
                    prior_v2.get("frozen_inputs_unchanged_after") is True and prior_v2.get("cleanup", {}).get("forced") is False and
                    prior_v2.get("inputs", {}).get("config_sha256") == CONFIG_SHA):
                raise RuntimeError("admin-fixture retry requires the exact closed v2 setup failure")
            log = prior_log.read_text(encoding="utf-8")
            summary = log.rsplit("################ 汇总 ################", 1)[-1]
            suites = re.findall(r"^\s*\[(PASS|FAIL)\]\s+(.+?)\s*$", summary, re.MULTILINE)
            failed = {name for status, name in suites if status == "FAIL"}
            if len(suites) != 10 or failed != {"p3-prefix.ps1", "p4-reliability.ps1"} or sum(status == "PASS" for status, name in suites) != 8:
                raise RuntimeError("v2 failures differ from the two authorized setup failures")
            detail_failures = [line.strip() for line in log.splitlines() if "[FAIL]" in line and not re.search(r"\[FAIL\]\s+p[34]-(?:prefix|reliability)\.ps1\s*$", line)]
            if len(detail_failures) != 2 or not all("403" in line for line in detail_failures) or not any("/debug/affinity" in line for line in detail_failures) or not any("/debug/ratelimit" in line for line in detail_failures):
                raise RuntimeError("v2 contains a failure beyond the known admin 403 setup errors")
            invocation = ADMIN_RETRY_INVOCATION
            receipt["retry_of_admin_fixture_v2"] = dict(receipt_sha256=V2_RECEIPT_SHA, invocation_sha256=V2_INVOCATION_SHA,
                log_sha256=V2_LOG_SHA, prior_suite_pass=False, authorization="explicit coordinator instruction",
                fixture_only_change="auth.allow_admin_with_api_key=true for dedicated loopback fixture")
        if args.retry_incomplete_v1:
            prior_path = ROOT / "functional-regression-01/functional-receipt.json"
            if sha(prior_path) != V1_RECEIPT_SHA or sha(INVOCATION) != V1_INVOCATION_SHA:
                raise RuntimeError("preserved v1 interruption evidence changed")
            prior = read(prior_path)
            if not (prior.get("state") == "failed" and prior.get("error") == "RuntimeError('unproven descendant lineage')" and
                    prior.get("invoked_run_all") is True and prior.get("run_all_exit_code") is None and
                    prior.get("closure_pass") is True and prior.get("frozen_inputs_unchanged_after") is True):
                raise RuntimeError("retry authorization only covers the known incomplete v1 guard interruption")
            invocation = RETRY_INVOCATION
            receipt["retry_of_incomplete_v1"] = dict(receipt_sha256=V1_RECEIPT_SHA, invocation_sha256=V1_INVOCATION_SHA,
                                                     prior_suite_pass=False, authorization="explicit coordinator instruction")
        if invocation.exists():
            raise RuntimeError("this authorized functional invocation already occurred; evidence retained")
        if sha(BENCH / "manifest.json") != MANIFEST_SHA or sha(CONFIG) != CONFIG_SHA or sha(runtime_config) != runtime_config_sha:
            raise RuntimeError("frozen manifest or prepared functional configuration changed")
        manifest = read(BENCH / "manifest.json")
        receipt["performance_gate"] = performance_gate(manifest)
        if sha(manifest["source_snapshot_path"]) != manifest["source_snapshot_sha256"]:
            raise RuntimeError("candidate source snapshot receipt changed")
        ports_empty()
        source = Path(manifest["source"]).resolve()
        candidate = Path(manifest["candidate_binary"]).resolve()
        mocks = [Path(p) for p in manifest["artifacts"] if Path(p).name == "mock-backend.exe"]
        if len(mocks) != 1:
            raise RuntimeError("expected one explicitly pinned Mock binary")
        mock = mocks[0]
        for binary in (candidate, mock):
            if sha(binary) != manifest["artifacts"][str(binary)]:
                raise RuntimeError("pinned binary changed: " + str(binary))
        if prior_v2 and any(prior_v2["inputs"].get(key) != expected for key, expected in {
                "manifest_sha256": MANIFEST_SHA, "candidate_sha256": sha(candidate), "mock_sha256": sha(mock),
                "run_all_sha256": sha(source / "tests/run-all.ps1")}.items()):
            raise RuntimeError("admin-fixture recovery must use the identical candidate, Mock and official suite")
        for name, digest in manifest["harness_sha256"].items():
            if sha(BENCH / name) != digest:
                raise RuntimeError("frozen benchmark harness changed: " + name)
        for name, digest in manifest["candidate_source_snapshot"]["changed_files"].items():
            if sha(source / name) != digest:
                raise RuntimeError("frozen candidate source changed: " + name)
        pwsh = (args.pwsh or Path(shutil.which("pwsh") or "missing-pwsh")).resolve()
        go = (args.go or Path(os.environ.get("MAAS_GATEWAY_GO_BIN") or shutil.which("go") or "missing-go")).resolve()
        if not pwsh.is_file() or not go.is_file():
            raise RuntimeError("validated PowerShell7 and Go executables are required")
        receipt["inputs"] = dict(manifest_sha256=MANIFEST_SHA, config_sha256=runtime_config_sha,
                                 candidate_sha256=sha(candidate), mock_sha256=sha(mock),
                                 run_all_sha256=sha(source / "tests/run-all.ps1"), runner_sha256=sha(__file__))
        exclusive(FUNCTIONAL_LOCK, dict(token=token, pid=os.getpid(), started_unix=wall_started, output=str(out)))
        lock_owned = True
        for folder in (out / "runs", out / "temp", out / "checks"):
            folder.mkdir()
        sys.path.insert(0, str(BENCH))
        spec = importlib.util.spec_from_file_location("functional_benchmark_support", BENCH / "run.py")
        support = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(support)
        if Path(sys.modules["prepare"].__file__).resolve() != (BENCH / "prepare.py").resolve():
            raise RuntimeError("unexpected imported prepare module")
        support.R = out  # In-memory output relocation only; never call Arm.execute.
        arm = support.Arm(dict(name="functional-regression", concurrency=0, semantic=False, candidate=True))
        handles = Handles(out, support.owned)
        for key in list(arm.env):
            if key.lower() in ("http_proxy", "https_proxy", "all_proxy") or key.upper().startswith("AIPERF_"):
                arm.env.pop(key)
        arm.env.update(MAAS_GATEWAY_PROJECT_ROOT=str(source), MAAS_GATEWAY_ARTIFACTS_ROOT=str(out / "checks"),
                       MAAS_GATEWAY_GO_BIN=str(go), GATEWAY_BASE="http://127.0.0.1:19590",
                       GATEWAY_KEY="sk-dev-local-only", GATEWAY_MODEL="qwen2.5-14b-instruct", CONCURRENCY="50",
                       NO_PROXY="127.0.0.1,localhost,::1", no_proxy="127.0.0.1,localhost,::1", PYTHONDONTWRITEBYTECODE="1",
                       PATH=str(go.parent) + os.pathsep + str(pwsh.parent) + os.pathsep + arm.env.get("PATH", arm.env.get("Path", "")))
        local_config = arm.folder / "gateway.yaml"
        local_config.write_bytes(runtime_config.read_bytes())
        wrapper = arm.folder / "run-functional-utf8.ps1"
        wrapper.write_text(
            "param([Parameter(Mandatory=$true)][string]$OfficialScript)\n"
            "[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)\n"
            "$OutputEncoding = [Console]::OutputEncoding\n"
            "& $OfficialScript\n"
            "exit $LASTEXITCODE\n", encoding="utf-8")
        suite_command = [str(pwsh), "-NoProfile", "-File", str(wrapper), "-OfficialScript", str(source / "tests/run-all.ps1")]
        receipt["utf8_wrapper"] = dict(path=str(wrapper), sha256=sha(wrapper), official_script_unchanged=True)

        def start_owned(name, command):
            check_time()
            process = arm.start(name, command)
            return process, handles.add_root(name, process, [str(x) for x in command])

        def ready(port, path, record):
            until = min(deadline, time.monotonic() + 30)
            while time.monotonic() < until:
                check_time()
                if not handles.current_matches(record):
                    raise RuntimeError("owned listener process exited or changed")
                found = [r for r in listeners() if r["port"] == port]
                if found:
                    if any(r["pid"] != record["pid"] or r["address"] != "127.0.0.1" for r in found):
                        raise RuntimeError("listener belongs to another process: " + str(found))
                    try:
                        result = support.request(port, path, timeout=min(2, max(0.1, deadline - time.monotonic())))
                        if result["status"] == 200:
                            return found
                    except (OSError, ValueError):
                        pass
                time.sleep(0.15)
            raise TimeoutError("owned readiness timeout: " + str(port) + path)

        receipt["listeners"] = []
        service_records = {}
        for index, latency, tpot in ((1, 120, 8), (2, 260, 14), (3, 360, 12)):
            process, record = start_owned("mock-" + str(index), [mock, "-addr", "127.0.0.1:" + str(9000 + index),
                "-node-id", "mock-" + chr(96 + index), "-model-name", "mock", "-base-latency-ms", str(latency),
                "-tpot-ms", str(tpot), "-queue-threshold", "16", "-max-inflight", "200"])
            receipt["listeners"].extend(ready(9000 + index, "/health", record))
            service_records[9000 + index] = record
        check_time()
        if not handles.current_matches(service_records[9003]) or any(r["pid"] != service_records[9003]["pid"] for r in listeners() if r["port"] == 9003):
            raise RuntimeError("Mock admin endpoint identity changed")
        support.request(9003, "/admin/down", method="POST", timeout=2)
        process, gateway_record = start_owned("gateway", [candidate, "-config", local_config, "-listen", "127.0.0.1:19590"])
        receipt["listeners"].extend(ready(19590, "/readyz", gateway_record))
        service_records[19590] = gateway_record

        def verify_services():
            found = listeners()
            for port, record in service_records.items():
                rows = [row for row in found if row["port"] == port]
                if not handles.current_matches(record) or not rows or any(row["pid"] != record["pid"] or row["address"] != "127.0.0.1" for row in rows):
                    raise RuntimeError("owned service/listener identity changed: " + str(port))

        verify_services()
        receipt["startup_seconds"] = time.monotonic() - started
        check_time()
        # Permanent once-only marker: failures do not license an automatic rerun.
        exclusive(invocation, dict(token=token, pid=os.getpid(), output=str(out), started_unix=time.time(),
                                   command=suite_command))
        suite, suite_record = start_owned("run-all", suite_command)
        receipt["invoked_run_all"] = True
        receipt["state"] = "running"
        save_receipt()
        while suite.poll() is None:
            check_time()
            verify_services()
            handles.capture_descendants(suite_record)
            consume_titles()
            time.sleep(0.2)
        consume_titles()
        receipt["run_all_exit_code"] = suite.returncode
        receipt["state"] = "complete" if suite.returncode == 0 else "failed"
        receipt["work_seconds"] = time.monotonic() - started
    except BaseException as exc:
        receipt.update(state="failed", error=repr(exc), traceback=traceback.format_exc(), work_seconds=time.monotonic() - started)
    finally:
        if arm is not None:
            suites = [proc for name, proc, command in arm.processes if name == "run-all"]
            receipt["invoked_run_all"] = bool(suites)
            if suites and receipt["run_all_exit_code"] is None:
                receipt["run_all_exit_code"] = suites[0].poll()
        if handles is not None:
            try:
                receipt["cleanup"] = handles.close()
            except BaseException as exc:
                receipt["cleanup"] = dict(all_registered_handles_exited=False, error=repr(exc), traceback=traceback.format_exc())
        if arm is not None:
            for log in arm.logs:
                log.close()
        try:
            receipt["remaining_functional_listeners"] = listeners()
        except BaseException as exc:
            receipt["remaining_functional_listeners"] = None
            receipt["listener_check_error"] = repr(exc)
        clean = (receipt.get("cleanup", {}).get("all_registered_handles_exited") is True and
                 receipt.get("cleanup", {}).get("unproven_descendants_all_exited") is True and
                 receipt["remaining_functional_listeners"] == [])
        if receipt.get("cleanup", {}).get("unproven_descendants_all_exited") is False:
            receipt["closure_classification"] = "UNKNOWN_UNOWNED_DESCENDANT_STILL_ALIVE_OR_UNQUERYABLE"
        receipt["closure_pass"] = clean
        if receipt.get("invoked_run_all") and not clean:
            receipt["state"] = "failed"
        if lock_owned:
            if clean and read(FUNCTIONAL_LOCK).get("token") == token:
                FUNCTIONAL_LOCK.unlink()
            else:
                receipt["functional_lock_retained"] = True
        receipt["finished_unix"] = time.time()
        try:
            unchanged = sha(BENCH / "manifest.json") == MANIFEST_SHA and sha(CONFIG) == CONFIG_SHA and sha(runtime_config) == runtime_config_sha
            if "manifest" in locals() and "source" in locals():
                unchanged = unchanged and all(sha(source / name) == digest for name, digest in manifest["candidate_source_snapshot"]["changed_files"].items())
                unchanged = unchanged and all(sha(BENCH / name) == digest for name, digest in manifest["harness_sha256"].items())
            receipt["frozen_inputs_unchanged_after"] = unchanged
            if not unchanged:
                receipt["source_and_benchmark_modified"] = True
                receipt["state"] = "failed"
        except BaseException as exc:
            receipt["frozen_inputs_unchanged_after"] = None
            receipt["source_verification_error"] = repr(exc)
            receipt["state"] = "failed"
        for index, event in enumerate(phase_events):
            end = phase_events[index + 1]["observed_elapsed_seconds"] if index + 1 < len(phase_events) else receipt.get("work_seconds", time.monotonic() - started)
            event["observed_seconds_until_next_title"] = max(0, end - event["observed_elapsed_seconds"])
        write(out / "suite-title-observations.json", phase_events)
        save_receipt()
    print(json.dumps(dict(state=receipt["state"], run_all_exit_code=receipt["run_all_exit_code"],
                          closure_pass=receipt["closure_pass"], elapsed_seconds=receipt["elapsed_seconds"], output=str(out)), ensure_ascii=False), flush=True)
    raise SystemExit(0 if receipt["state"] == "complete" and receipt["closure_pass"] else 1)


if __name__ == "__main__":
    main()
