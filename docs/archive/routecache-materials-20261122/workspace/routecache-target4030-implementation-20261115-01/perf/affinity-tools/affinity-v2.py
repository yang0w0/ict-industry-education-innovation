"""Birth-fenced owned affinity v2; immutable affinity.py remains a dependency.

PPID alone is candidate discovery, never proof of process-instance ownership.
Only exact creation FILETIME evidence can exclude an older PPID candidate.
"""
from contextlib import contextmanager
import ctypes
from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path

from . import affinity as base

SCHEMA = "routecache-owned-affinity-v2"
ProcessIdentity = base.ProcessIdentity
build_balanced_plan = base.build_balanced_plan
parse_core_records = base.parse_core_records
target_group = base.target_group
digest = base.digest
file_sha = base.file_sha
utc_now = base.utc_now
AffinityError = base.AffinityError


class OwnershipError(AffinityError):
    def __init__(self, message, evidence):
        self.evidence = evidence
        super().__init__(message + "; evidence=" + json.dumps(evidence, sort_keys=True, ensure_ascii=True))


@dataclass(frozen=True)
class OwnedTree(base.OwnedTree):
    candidate_evidence: tuple = ()


class WindowsAPI(base.WindowsAPI):
    def limited_identity(self, pid, parent_pid):
        """Read exact birth time without QUERY_INFORMATION/SYNCHRONIZE/SET.

        This is not a liveness/admission result. Genuine retained descendants
        still undergo base handle liveness and exact identity checks before Set.
        """
        rights = 0x1000  # PROCESS_QUERY_LIMITED_INFORMATION only.
        handle = self.kernel.OpenProcess(rights, False, pid)
        if not handle:
            details = {"pid": pid, "ppid": parent_pid, "stage": "query_limited_creation",
                       "requested_rights": hex(rights), "win32_error": ctypes.get_last_error(),
                       "created_filetime_100ns": None, "ownership": "UNKNOWN"}
            # Public psutil has an NT-query fallback on AccessDenied. Its float
            # seconds are useful failure evidence, never exact ownership proof.
            try:
                import psutil
                process = psutil.Process(pid)
                details["psutil_creation_diagnostic"] = {"created_unix_seconds": repr(process.create_time()),
                    "psutil_version": psutil.__version__, "precision": "float_seconds", "used_for_ownership": False}
            except Exception as error:
                details["psutil_creation_diagnostic"] = {"status": "UNKNOWN", "error_type": type(error).__name__}
            raise OwnershipError("cannot establish candidate creation time", details)
        try:
            values = [base.wintypes.FILETIME() for _ in range(4)]
            if not self.kernel.GetProcessTimes(handle, *[ctypes.byref(value) for value in values]):
                raise OwnershipError("GetProcessTimes failed for candidate", {"pid": pid, "ppid": parent_pid,
                    "stage": "query_limited_creation", "requested_rights": hex(rights), "win32_error": ctypes.get_last_error(),
                    "created_filetime_100ns": None, "ownership": "UNKNOWN"})
            actual_pid = self.kernel.GetProcessId(handle)
            created = values[0].dwLowDateTime | (values[0].dwHighDateTime << 32)
            if actual_pid != pid or created <= 0:
                raise OwnershipError("candidate handle identity is invalid", {"pid": pid, "ppid": parent_pid,
                    "actual_pid": actual_pid, "created_filetime_100ns": created, "stage": "query_limited_creation"})
            return ProcessIdentity(pid, created, parent_pid)
        finally:
            self.kernel.CloseHandle(handle)


def birth_fenced_snapshot(root, api, stage):
    """Return the complete current subtree after excluding proven old edges.

    Do not traverse a proven stale ancestor's branch: it belongs to an older
    parent instance, not to this newly retained root. Unknowns always abort.
    """
    snapshot = api.process_snapshot()
    if snapshot.get(root.pid) != root.parent_pid:
        raise OwnershipError("retained root parent changed", {"pid": root.pid, "ppid": snapshot.get(root.pid),
            "expected_ppid": root.parent_pid, "stage": stage, "ownership": "UNKNOWN"})
    try:
        current = api.limited_identity(root.pid, snapshot[root.pid])
    except Exception as error:
        raise OwnershipError("cannot revalidate retained root birth", {"root": asdict(root), "stage": stage,
            "cause": getattr(error, "evidence", {"error": str(error)})}) from error
    if current != root:
        raise OwnershipError("root PID creation identity changed", {"root": asdict(root), "observed": asdict(current), "stage": stage})
    owned, pending, evidence, excluded = {root.pid: root}, [root.pid], [], set()
    while pending:
        parent_pid = pending.pop(0)
        parent = owned[parent_pid]
        for pid in sorted(pid for pid, ppid in snapshot.items() if ppid == parent_pid and pid != root.pid):
            if pid in owned:
                raise OwnershipError("cycle in candidate parent chain", {"pid": pid, "ppid": parent_pid, "stage": stage})
            witness = {"pid": pid, "ppid": parent_pid, "parent_created_filetime_100ns": parent.created_filetime_100ns,
                       "root_created_filetime_100ns": root.created_filetime_100ns, "stage": stage}
            try:
                identity = api.limited_identity(pid, parent_pid)
            except Exception as error:
                witness.update(status="UNKNOWN", reason="candidate_birth_unproved",
                               cause=getattr(error, "evidence", {"error": str(error)}))
                raise OwnershipError("candidate ownership unknown; subtree is not admitted", {
                    "candidate": witness, "prior_candidate_evidence": evidence}) from error
            if identity.pid != pid or identity.parent_pid != parent_pid:
                raise OwnershipError("candidate identity does not match discovery", {**witness, "observed": asdict(identity)})
            witness.update(created_filetime_100ns=identity.created_filetime_100ns,
                           source="GetProcessTimes_PROCESS_QUERY_LIMITED_INFORMATION", exact_filetime=True)
            if identity.created_filetime_100ns < parent.created_filetime_100ns:
                witness.update(status="EXCLUDED", reason="stale_ppid_before_parent", branch_traversed=False)
                excluded.add(pid)
            else:
                witness.update(status="RETAINED", reason="birth_at_or_after_verified_parent")
                owned[pid] = identity
                pending.append(pid)
            evidence.append(witness)
    filtered = {pid: parent for pid, parent in snapshot.items() if pid not in excluded}
    return filtered, owned, evidence


def capture_owned_popen(process, arm_processes, api=None, role=None):
    api = api or WindowsAPI()
    base.registered_popen_record(process, arm_processes, role)
    if process.poll() is not None:
        raise OwnershipError("owned root already exited", {"pid": process.pid, "role": role, "stage": "capture_root"})
    snapshot = api.process_snapshot()
    if snapshot.get(process.pid) != os.getpid():
        raise OwnershipError("Popen root is not a direct child of runner", {"pid": process.pid,
            "ppid": snapshot.get(process.pid), "runner_pid": os.getpid(), "stage": "capture_root"})
    root = api.handle_identity(int(process._handle), os.getpid())
    if root.pid != process.pid:
        raise OwnershipError("Popen retained handle identifies another PID", {"pid": process.pid, "observed": asdict(root)})
    try:
        owner = api.limited_identity(os.getpid(), snapshot.get(os.getpid(), 0))
        _, owned, evidence = birth_fenced_snapshot(root, api, "capture_birth_fence")
    except Exception as error:
        raise OwnershipError("owned tree capture failed before affinity", {"pid": root.pid, "ppid": root.parent_pid,
            "root": asdict(root), "role": role, "stage": "capture", "set_calls": 0,
            "cause": getattr(error, "evidence", {"error": str(error)})}) from error
    return OwnedTree(owner, root, tuple(owned.values()), "v2_retained_popen_exact_birth_fenced_tree", tuple(evidence))


class BirthFencedAPI:
    def __init__(self, api, authorization):
        self.api, self.authorization = api, authorization
        self.evidence = list(getattr(authorization, "candidate_evidence", ()))

    def __getattr__(self, name):
        return getattr(self.api, name)

    def process_snapshot(self):
        filtered, _, evidence = birth_fenced_snapshot(self.authorization.root, self.api, "apply_birth_fence")
        self.evidence.extend(evidence)
        return filtered

    @contextmanager
    def opened(self, pid, writable=False):
        try:
            with self.api.opened(pid, writable=writable) as handle:
                yield handle
        except Exception as error:
            raise OwnershipError("verified owned handle operation failed", {"pid": pid,
                "ppid": next((identity.parent_pid for identity in (self.authorization.owner, *self.authorization.members) if identity.pid == pid), None),
                "stage": "owned_handle_binding" if writable else "owned_handle_query",
                "requested_rights": hex(0x1000 | 0x0400 | 0x100000 | (0x0200 if writable else 0)),
                "cause": getattr(error, "evidence", {"error": str(error)}),
                "candidate_evidence": self.evidence}) from error


def apply_owned_tree(authorization, mask, *, dry_run=True, api=None):
    if not isinstance(authorization, base.OwnedTree):
        raise OwnershipError("missing creation-time owned tree authorization", {"stage": "authorize", "set_calls": 0})
    fenced = BirthFencedAPI(api or WindowsAPI(), authorization)
    try:
        result = base.apply_owned_tree(authorization, mask, dry_run=dry_run, api=fenced)
    except Exception as error:
        raise OwnershipError("owned binding failed closed", {"root": asdict(authorization.root),
            "candidate_evidence": fenced.evidence, "cause": getattr(error, "evidence", {"error": str(error)})}) from error
    result.update(schema=SCHEMA, candidate_evidence=fenced.evidence,
                  stale_candidate_policy="only exact birth-before-verified-parent excluded; unknown fails closed")
    return result


def make_start_hook(profile, plan, expected_plan_sha256, expected_tool_sha256, *,
                    expected_base_tool_sha256, dry_run=True):
    if digest(plan) != expected_plan_sha256 or file_sha(__file__) != expected_tool_sha256 or file_sha(base.__file__) != expected_base_tool_sha256:
        raise AffinityError("v2 affinity plan/tool/base dependency differs from frozen manifest")
    api = WindowsAPI()
    if build_balanced_plan(api.topology()) != plan:
        raise AffinityError("live hardware topology differs from frozen plan")
    target_group(profile, "gateway")

    def hook(process, role, arm):
        authorization = None
        try:
            group = target_group(profile, role)
            authorization = capture_owned_popen(process, arm.processes, api, role)
            receipt = apply_owned_tree(authorization, plan["groups"][group]["mask"], dry_run=dry_run, api=api)
            receipt.update(profile=profile, role=role, group=group, plan_sha256=expected_plan_sha256,
                           tool_sha256=expected_tool_sha256, base_tool_sha256=expected_base_tool_sha256)
        except Exception as error:
            receipt = {"schema": SCHEMA, "at_utc": utc_now(), "status": "FAIL_CLOSED", "profile": profile,
                       "role": role, "root_pid": getattr(process, "pid", None), "dry_run": dry_run,
                       "root": asdict(authorization.root) if authorization else None,
                       "error": str(error), "failure_evidence": getattr(error, "evidence", {"error_type": type(error).__name__})}
            with (Path(arm.folder) / "affinity-receipts.jsonl").open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(receipt, ensure_ascii=True) + "\n")
            raise
        with (Path(arm.folder) / "affinity-receipts.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(receipt, ensure_ascii=True) + "\n")
    return hook
