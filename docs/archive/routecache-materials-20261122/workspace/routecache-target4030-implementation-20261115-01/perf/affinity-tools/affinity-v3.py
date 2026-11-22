"""Startup-only bounded recapture after exact, fully rolled-back tree changes.

No process/window is restarted. Immutable v2/v1 still authorize and apply every
attempt. All other errors stop immediately; successful late binding is rejected.
"""
from contextlib import contextmanager
from dataclasses import asdict
import json
from pathlib import Path
import time

from . import affinity_v2 as previous

SCHEMA = "routecache-owned-affinity-v3"
base = previous.base
WindowsAPI = previous.WindowsAPI
OwnedTree = previous.OwnedTree
OwnershipError = previous.OwnershipError
AffinityError = previous.AffinityError
capture_owned_popen = previous.capture_owned_popen
apply_owned_tree = previous.apply_owned_tree
build_balanced_plan = previous.build_balanced_plan
target_group = previous.target_group
digest = previous.digest
file_sha = previous.file_sha
utc_now = previous.utc_now

MAX_ATTEMPTS = 5
STARTUP_BUDGET_SECONDS = 2.0
RETRY_INTERVAL_SECONDS = .05
TREE_CHANGE_ERRORS = frozenset({
    "owned descendants changed; recapture exact identities before binding",
    "descendant set changed during binding; window is not admitted",
})


def exact_tree_change(error):
    cause = error.__cause__
    if not isinstance(error, OwnershipError) or type(cause) is not base.AffinityError:
        return None
    text = str(cause)
    if text in TREE_CHANGE_ERRORS and error.evidence.get("cause") == {"error": text}:
        return text
    return None


class AttemptAPI:
    """Observe known owned-handle Set/rollback calls without widening ownership."""
    def __init__(self, api, wall_ns):
        self.api, self.wall_ns = api, wall_ns
        self.pids, self.initial, self.forward = {}, {}, set()
        self.events = []

    def __getattr__(self, name):
        return getattr(self.api, name)

    @staticmethod
    def key(handle):
        return handle if isinstance(handle, int) else handle.value

    @contextmanager
    def opened(self, pid, writable=False):
        with self.api.opened(pid, writable=writable) as handle:
            key = self.key(handle)
            self.pids[key] = pid
            try:
                yield handle
            finally:
                self.pids.pop(key, None)

    def affinity(self, handle):
        current, system = self.api.affinity(handle)
        self.initial.setdefault(self.key(handle), current)
        return current, system

    def set_affinity(self, handle, mask):
        key = self.key(handle)
        rollback = key in self.forward
        event = {"pid": self.pids.get(key), "phase": "rollback" if rollback else "set",
                 "requested_mask": mask, "original_mask": self.initial.get(key),
                 "at_wall_ns": self.wall_ns(), "status": "STARTED", "actual_restored_mask": None}
        self.events.append(event)
        if key not in self.pids or key not in self.initial:
            raise AffinityError("startup observer lacks validated owned-handle context")
        if rollback and mask != self.initial[key]:
            raise AffinityError("rollback mask differs from original captured mask")
        try:
            self.api.set_affinity(handle, mask)
            if rollback:
                actual, _ = self.api.affinity(handle)
                event["actual_restored_mask"] = actual
                if actual != mask:
                    raise AffinityError("startup rollback readback did not restore original mask")
            else:
                self.forward.add(key)
            event.update(status="SUCCESS", completed_wall_ns=self.wall_ns())
        except Exception as error:
            event.update(status="FAIL", error=str(error), completed_wall_ns=self.wall_ns())
            raise

    def rollback_status(self):
        sets = [event for event in self.events if event["phase"] == "set"]
        if not sets:
            return "NOT_NEEDED_NO_SET"
        if any(event["status"] != "SUCCESS" for event in self.events):
            return "UNPROVED_OR_FAILED"
        for event in sets:
            if not any(item["phase"] == "rollback" and item["pid"] == event["pid"] and
                       item["actual_restored_mask"] == event["original_mask"] and item["status"] == "SUCCESS"
                       for item in self.events):
                return "UNPROVED_OR_FAILED"
        return "VERIFIED_RESTORED"


def append_receipt(arm, filename, value):
    with (Path(arm.folder) / filename).open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(value, ensure_ascii=True) + "\n")


def bounded_startup_bind(process, role, arm, profile, plan, api, *, dry_run=False,
                         clock=None, wall_ns=None, sleeper=None, frozen_hashes=None):
    clock, wall_ns, sleeper = clock or time.monotonic, wall_ns or time.time_ns, sleeper or time.sleep
    begin = clock()
    deadline = begin + STARTUP_BUDGET_SECONDS
    group = target_group(profile, role)
    expected_root, attempts = None, []
    last_error = None
    for index in range(1, MAX_ATTEMPTS + 1):
        if clock() >= deadline:
            break
        tracked, authorization = AttemptAPI(api, wall_ns), None
        attempt_begin = clock()
        row = {"schema": SCHEMA, "at_utc": utc_now(), "profile": profile, "role": role,
               "root_pid": process.pid, "attempt": index, "dry_run": dry_run,
               "startup_elapsed_seconds": clock() - begin, "status": "STARTED"}
        row.update(frozen_hashes or {})
        try:
            authorization = capture_owned_popen(process, arm.processes, tracked, role)
            if expected_root is None:
                expected_root = authorization.root
            elif authorization.root != expected_root:
                raise OwnershipError("root instance changed across startup attempts", {"expected": asdict(expected_root), "observed": asdict(authorization.root)})
            result = apply_owned_tree(authorization, plan["groups"][group]["mask"], dry_run=dry_run, api=tracked)
        except Exception as error:
            last_error = error
            reason = exact_tree_change(error)
            rollback = tracked.rollback_status()
            eligible = reason is not None and rollback in ("NOT_NEEDED_NO_SET", "VERIFIED_RESTORED")
            remaining = deadline - clock()
            retry = eligible and index < MAX_ATTEMPTS and remaining >= RETRY_INTERVAL_SECONDS
            row.update(status="FAILED_ATTEMPT", root=asdict(authorization.root) if authorization else None,
                       error=str(error), failure_evidence=getattr(error, "evidence", {"error_type": type(error).__name__}),
                       exact_tree_change_reason=reason, rollback_status=rollback, set_rollback_events=tracked.events,
                       attempt_elapsed_seconds=clock() - attempt_begin, attempt_complete_startup_elapsed_seconds=clock() - begin,
                       retry=retry, remaining_budget_seconds=max(0.0, remaining),
                       decision="RECAPTURE_SAME_POPEN" if retry else "FAIL_CLOSED")
            attempts.append(row)
            append_receipt(arm, "affinity-startup-attempts.jsonl", row)
            if not retry:
                break
            sleeper(RETRY_INTERVAL_SECONDS)
            continue
        completed = clock()
        wall_completed = wall_ns()
        row.update(status="SUCCESS" if completed <= deadline else "REJECTED_STARTUP_DEADLINE",
                   root=asdict(authorization.root), binding_complete_wall_ns=wall_completed,
                   binding_complete_elapsed_seconds=completed - begin,
                   attempt_elapsed_seconds=completed - attempt_begin,
                   set_rollback_events=tracked.events,
                   rollback_status="NOT_NEEDED_SUCCESS" if completed <= deadline else "SAFE_OWNED_TEARDOWN_REQUIRED_NO_RETRY",
                   retry=False)
        attempts.append(row)
        append_receipt(arm, "affinity-startup-attempts.jsonl", row)
        if completed > deadline:
            last_error = AffinityError("binding completed beyond startup admission budget")
            break
        result.update(schema=SCHEMA, status="SUCCESS", profile=profile, role=role, group=group,
                      binding_complete_wall_ns=wall_completed, startup_elapsed_seconds=completed - begin,
                      startup_attempt_count=index, max_attempts=MAX_ATTEMPTS, startup_budget_seconds=STARTUP_BUDGET_SECONDS,
                      retry_interval_seconds=RETRY_INTERVAL_SECONDS, startup_only=True,
                      measurement_admission="REQUIRES_POST_ANALYSIS_FIRST_REQUEST_GUARD")
        result.update(frozen_hashes or {})
        append_receipt(arm, "affinity-receipts.jsonl", result)
        if clock() > deadline:
            last_error = AffinityError("startup receipt completion exceeded admission budget")
            break
        return result
    failed = {"schema": SCHEMA, "at_utc": utc_now(), "status": "FAIL_CLOSED", "profile": profile, "role": role,
              "root_pid": process.pid, "root": asdict(expected_root) if expected_root else None,
              "attempt_count": len(attempts), "startup_elapsed_seconds": clock() - begin,
              "max_attempts": MAX_ATTEMPTS, "startup_budget_seconds": STARTUP_BUDGET_SECONDS,
              "error": str(last_error) if last_error else "startup admission budget expired before another attempt",
              "process_or_window_restarted": False, "requires_original_owned_teardown": True}
    failed.update(frozen_hashes or {})
    append_receipt(arm, "affinity-receipts.jsonl", failed)
    raise OwnershipError("bounded startup binding failed closed", failed) from last_error


def make_start_hook(profile, plan, expected_plan_sha256, expected_tool_sha256, *,
                    expected_v2_tool_sha256, expected_base_tool_sha256, dry_run=True):
    if (digest(plan) != expected_plan_sha256 or file_sha(__file__) != expected_tool_sha256 or
            file_sha(previous.__file__) != expected_v2_tool_sha256 or file_sha(base.__file__) != expected_base_tool_sha256):
        raise AffinityError("v3 plan/tool/immutable v2/v1 dependency differs from manifest")
    api = WindowsAPI()
    if build_balanced_plan(api.topology()) != plan:
        raise AffinityError("live topology differs from frozen plan")
    target_group(profile, "gateway")

    def hook(process, role, arm):
        return bounded_startup_bind(process, role, arm, profile, plan, api, dry_run=dry_run,
            frozen_hashes={"plan_sha256": expected_plan_sha256, "tool_sha256": expected_tool_sha256,
                           "v2_tool_sha256": expected_v2_tool_sha256, "base_tool_sha256": expected_base_tool_sha256})
    return hook
