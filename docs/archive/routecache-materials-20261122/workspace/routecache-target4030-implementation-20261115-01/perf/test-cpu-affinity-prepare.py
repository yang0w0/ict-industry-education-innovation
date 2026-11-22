"""Offline wrapper tests; actual Windows affinity binding is never called."""
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

sys.dont_write_bytecode = True
import prepare_cpu_affinity as cpu


class CPUWrapperTests(unittest.TestCase):
    def manifest(self):
        return {"affinity_plan": {"groups": {"A": {"mask": 19}, "B": {"mask": 44}}},
                "affinity_plan_sha256": "plan", "affinity_tool_sha256": "tool"}

    def sample(self, folder, actual=19, error=None):
        arm = SimpleNamespace(arm={"cpu_affinity_profile": "shared"}, folder=folder,
                              processes=[("embedding", SimpleNamespace(pid=201), ["synthetic-unit"])])
        observed = {"members": [{"pid": 201, "created_filetime_100ns": 12345, "parent_pid": 101, "before_mask": actual}]}
        capture = mock.patch.object(cpu.affinity, "capture_owned_popen", side_effect=error, return_value=object())
        apply = mock.patch.object(cpu.affinity, "apply_owned_tree", return_value=observed)
        with capture, apply as applied:
            result = cpu.sample_owned_affinity(arm, self.manifest(), object())
            if error is None:
                self.assertTrue(applied.call_args.kwargs["dry_run"])
            return result

    def test_actual_sample_uses_read_only_values_not_inheritance_guess(self):
        with tempfile.TemporaryDirectory(prefix="cpu-wrapper-test-", dir=cpu.HERE) as name:
            folder = Path(name).resolve()
            self.assertTrue(folder.is_relative_to(cpu.HERE.resolve()))
            result = self.sample(folder)
            member = result["records"][0]["members"][0]
            self.assertEqual(member["sampled_actual_mask"], 19)
            self.assertTrue(member["exact_full_group"])
            self.assertTrue(member["within_planned_group"])
            self.assertIn("unsampled", result["records"][0]["child_inheritance_status"])
            self.assertFalse(result["exclusive_host_cpu_claim"])

    def test_missing_child_identity_remains_unknown(self):
        with tempfile.TemporaryDirectory(prefix="cpu-wrapper-test-", dir=cpu.HERE) as name:
            folder = Path(name).resolve()
            self.assertTrue(folder.is_relative_to(cpu.HERE.resolve()))
            result = self.sample(folder, error=RuntimeError("child exited before identity proof"))
            self.assertEqual(result["records"][0]["status"], "UNKNOWN")
            self.assertEqual(result["records"][0]["child_inheritance_status"], "UNKNOWN")

    def test_observed_outside_group_rejects_window(self):
        with tempfile.TemporaryDirectory(prefix="cpu-wrapper-test-", dir=cpu.HERE) as name:
            folder = Path(name).resolve()
            self.assertTrue(folder.is_relative_to(cpu.HERE.resolve()))
            with self.assertRaisesRegex(RuntimeError, "escaped"):
                self.sample(folder, actual=63)
            record = json.loads((folder / "affinity-samples.jsonl").read_text(encoding="utf-8").splitlines()[0])
            self.assertTrue(record["any_observed_outside_planned_group"])

    def test_bind_dispatches_per_window_profile_without_starting_processes(self):
        calls = []
        class Arm:
            def sample(self):
                return {"original": True}

        runner = SimpleNamespace(Arm=Arm)
        hook = {}

        def factory(profile, *args, **kwargs):
            self.assertFalse(kwargs["dry_run"])
            return lambda process, role, arm: calls.append((profile, role))

        def base_bind(root, manifest, owned_start_hook=None):
            hook["value"] = owned_start_hook
            return runner, None, None

        with mock.patch.object(cpu.affinity, "make_start_hook", side_effect=factory), mock.patch.object(cpu.affinity, "WindowsAPI", return_value=object()):
            cpu.bind_affinity_modules(None, base_bind, None, self.manifest())
        for profile in ("shared", "disjoint"):
            hook["value"](object(), "gateway", SimpleNamespace(arm={"cpu_affinity_profile": profile}))
        self.assertEqual(calls, [("shared", "gateway"), ("disjoint", "gateway")])

    def test_no_execute_flag_never_touches_runtime(self):
        with mock.patch.object(cpu, "module_v2", side_effect=AssertionError("runtime forbidden")):
            with self.assertRaises(ValueError):
                cpu.run(SimpleNamespace(execute=False))


if __name__ == "__main__":
    unittest.main(verbosity=2)
