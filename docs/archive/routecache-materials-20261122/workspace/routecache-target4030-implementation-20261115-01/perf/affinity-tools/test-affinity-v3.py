"""Fake-clock/process startup regressions; never create/set a real process."""
import json
from dataclasses import replace
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

from . import affinity_v3 as affinity
from .test_affinity_v2 import FakeAPI, OWNER, ROOT, CHILD

PRE = "owned descendants changed; recapture exact identities before binding"
POST = "descendant set changed during binding; window is not admitted"


class Clock:
    def __init__(self):
        self.value, self.sleeps = 0.0, []
    def now(self):
        return self.value
    def wall(self):
        return 1_000_000_000 + int(self.value * 1_000_000_000)
    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.value += seconds


def changed(reason=PRE):
    try:
        raise affinity.base.AffinityError(reason)
    except affinity.base.AffinityError as cause:
        raise affinity.OwnershipError("owned binding failed closed", {"cause": {"error": reason}}) from cause


def capture(process, records, api, role):
    _, owned, evidence = affinity.previous.birth_fenced_snapshot(ROOT, api, "fake_capture")
    return affinity.OwnedTree(OWNER, ROOT, tuple(owned.values()), "fake-only", tuple(evidence))


class StartupTests(unittest.TestCase):
    def environment(self):
        manager = tempfile.TemporaryDirectory(prefix="affinity-v3-test-", dir=Path(__file__).resolve().parent)
        self.addCleanup(manager.cleanup)
        folder = Path(manager.name).resolve()
        self.assertTrue(folder.is_relative_to(Path(__file__).resolve().parent))
        return SimpleNamespace(pid=ROOT.pid), SimpleNamespace(folder=folder, processes=[]), Clock(), FakeAPI()

    def bind(self, process, arm, clock, api):
        return affinity.bounded_startup_bind(process, "aiperf", arm, "shared", {"groups": {"A": {"mask": 19}}}, api,
            dry_run=False, clock=clock.now, wall_ns=clock.wall, sleeper=clock.sleep)

    def test_post_set_true_fork_rollback_then_exact_recapture_succeeds(self):
        process, arm, clock, api = self.environment()
        api.inject_on_set = True
        with mock.patch.object(affinity, "capture_owned_popen", side_effect=capture) as captured:
            result = self.bind(process, arm, clock, api)
        self.assertEqual(result["startup_attempt_count"], 2)
        self.assertEqual(captured.call_count, 2)
        self.assertEqual(clock.sleeps, [.05])
        attempts = [json.loads(line) for line in (arm.folder / "affinity-startup-attempts.jsonl").read_text().splitlines()]
        self.assertEqual(attempts[0]["exact_tree_change_reason"], POST)
        self.assertEqual(attempts[0]["rollback_status"], "VERIFIED_RESTORED")
        self.assertTrue(all(item["actual_restored_mask"] == item["original_mask"] for item in attempts[0]["set_rollback_events"] if item["phase"] == "rollback"))
        self.assertEqual({member["pid"] for member in result["members"]}, {ROOT.pid, CHILD.pid, 701})

    def test_pre_set_change_retries_without_claiming_rollback(self):
        process, arm, clock, api = self.environment()
        real = affinity.apply_owned_tree
        calls = []
        def apply(*args, **kwargs):
            calls.append(1)
            if len(calls) == 1:
                changed(PRE)
            return real(*args, **kwargs)
        with mock.patch.object(affinity, "capture_owned_popen", side_effect=capture), mock.patch.object(affinity, "apply_owned_tree", side_effect=apply):
            result = self.bind(process, arm, clock, api)
        self.assertEqual(result["startup_attempt_count"], 2)
        first = json.loads((arm.folder / "affinity-startup-attempts.jsonl").read_text().splitlines()[0])
        self.assertEqual(first["rollback_status"], "NOT_NEEDED_NO_SET")

    def test_five_attempt_cap_never_restarts_process(self):
        process, arm, clock, api = self.environment()
        with mock.patch.object(affinity, "capture_owned_popen", side_effect=capture), mock.patch.object(affinity, "apply_owned_tree", side_effect=lambda *a, **k: changed(PRE)) as applied:
            with self.assertRaises(affinity.OwnershipError):
                self.bind(process, arm, clock, api)
        self.assertEqual(applied.call_count, 5)
        self.assertEqual(clock.sleeps, [.05] * 4)
        self.assertFalse(api.set_calls)

    def test_unknown_birth_or_rights_or_pid_error_stops_immediately(self):
        for text in ("unknown creation", "OpenProcess error=5", "PID creation mismatch", PRE + " extra"):
            process, arm, clock, api = self.environment()
            error = affinity.OwnershipError(text, {"pid": 301, "ppid": ROOT.pid})
            with mock.patch.object(affinity, "capture_owned_popen", side_effect=error) as captured:
                with self.assertRaises(affinity.OwnershipError):
                    self.bind(process, arm, clock, api)
            self.assertEqual(captured.call_count, 1)
            self.assertFalse(clock.sleeps)
            self.assertFalse(api.set_calls)

    def test_unwrapped_or_lookalike_error_is_not_retryable(self):
        for error in (affinity.base.AffinityError(PRE), OSError(POST), affinity.OwnershipError(PRE, {"cause": {"error": PRE}})):
            self.assertIsNone(affinity.exact_tree_change(error))

    def test_bad_rollback_readback_never_retries(self):
        process, arm, clock, api = self.environment()
        api.inject_on_set = True
        original_affinity = api.affinity
        def observed(handle):
            if handle == CHILD.pid and len(api.set_calls) >= 3:
                return 62, 63
            return original_affinity(handle)
        api.affinity = observed
        with mock.patch.object(affinity, "capture_owned_popen", side_effect=capture) as captured:
            with self.assertRaises(affinity.OwnershipError):
                self.bind(process, arm, clock, api)
        self.assertEqual(captured.call_count, 1)
        self.assertFalse(clock.sleeps)

    def test_no_attempt_begins_at_or_after_two_second_deadline(self):
        process, arm, clock, api = self.environment()
        starts = []
        def apply(*args, **kwargs):
            starts.append(clock.now())
            clock.value += .45
            changed(PRE)
        with mock.patch.object(affinity, "capture_owned_popen", side_effect=capture), mock.patch.object(affinity, "apply_owned_tree", side_effect=apply):
            with self.assertRaises(affinity.OwnershipError):
                self.bind(process, arm, clock, api)
        self.assertTrue(all(start < 2 for start in starts))
        self.assertLessEqual(len(starts), 5)

    def test_late_success_is_rejected_not_admitted(self):
        process, arm, clock, api = self.environment()
        real = affinity.apply_owned_tree
        def slow(*args, **kwargs):
            result = real(*args, **kwargs)
            clock.value += 2.01
            return result
        with mock.patch.object(affinity, "capture_owned_popen", side_effect=capture) as captured, mock.patch.object(affinity, "apply_owned_tree", side_effect=slow):
            with self.assertRaises(affinity.OwnershipError):
                self.bind(process, arm, clock, api)
        self.assertEqual(captured.call_count, 1)
        final = json.loads((arm.folder / "affinity-receipts.jsonl").read_text().splitlines()[-1])
        self.assertEqual(final["status"], "FAIL_CLOSED")
        self.assertGreater(final["startup_elapsed_seconds"], 2)

    def test_changed_root_instance_on_recapture_is_never_authorized(self):
        process, arm, clock, api = self.environment()
        captures = []
        def recapture(*args):
            result = capture(*args)
            captures.append(1)
            return replace(result, root=replace(ROOT, created_filetime_100ns=ROOT.created_filetime_100ns + 1)) if len(captures) > 1 else result
        with mock.patch.object(affinity, "capture_owned_popen", side_effect=recapture), mock.patch.object(affinity, "apply_owned_tree", side_effect=lambda *a, **k: changed(PRE)) as applied:
            with self.assertRaises(affinity.OwnershipError):
                self.bind(process, arm, clock, api)
        self.assertEqual(len(captures), 2)
        self.assertEqual(applied.call_count, 1)
        self.assertFalse(api.set_calls)


if __name__ == "__main__":
    unittest.main(verbosity=2)
