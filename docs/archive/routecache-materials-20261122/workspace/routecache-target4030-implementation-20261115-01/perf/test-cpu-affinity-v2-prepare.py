"""Offline v2 wrapper boundary checks; no process or Windows setter call."""
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

import prepare_cpu_affinity_v2 as wrapper


class WrapperTests(unittest.TestCase):
    def test_factory_binds_both_frozen_tool_versions(self):
        manifest = {"affinity_plan": {}, "affinity_plan_sha256": "plan", "affinity_tool_sha256": "new",
                    "affinity_base_tool_sha256": "frozen-base"}
        calls = []
        class Arm:
            def sample(self):
                return {}
        def factory(profile, plan, plan_sha, tool_sha, **kwargs):
            calls.append((profile, plan_sha, tool_sha, kwargs))
            return lambda *unused: None
        with mock.patch.object(wrapper.affinity, "make_start_hook", side_effect=factory), mock.patch.object(wrapper.affinity, "WindowsAPI", return_value=object()):
            wrapper.bind_affinity_modules(None, lambda *a, **k: (SimpleNamespace(Arm=Arm), None, None), None, manifest)
        self.assertEqual({call[0] for call in calls}, {"shared", "disjoint"})
        self.assertTrue(all(call[3]["expected_base_tool_sha256"] == "frozen-base" and call[3]["dry_run"] is False for call in calls))

    def test_sample_unknown_retains_candidate_pid_evidence(self):
        root = Path(__file__).resolve().parent
        with tempfile.TemporaryDirectory(prefix="affinity-v2-wrapper-test-", dir=root) as name:
            folder = Path(name).resolve()
            self.assertTrue(folder.is_relative_to(root))
            arm = SimpleNamespace(arm={"cpu_affinity_profile": "disjoint"}, folder=folder,
                                  processes=[("reranker", SimpleNamespace(pid=30812), [])])
            manifest = {"affinity_plan": {"groups": {"A": {"mask": 19}}}, "affinity_plan_sha256": "plan"}
            error = wrapper.affinity.OwnershipError("unknown candidate", {"pid": 999, "ppid": 30812, "win32_error": 5})
            with mock.patch.object(wrapper.affinity, "capture_owned_popen", side_effect=error):
                result = wrapper.sample_owned_affinity(arm, manifest, object())
            self.assertEqual(result["records"][0]["status"], "UNKNOWN")
            self.assertEqual(result["records"][0]["failure_evidence"]["pid"], 999)
            self.assertEqual(result["records"][0]["failure_evidence"]["ppid"], 30812)

    def test_no_execute_flag_never_enters_frozen_runner(self):
        with mock.patch.object(wrapper.previous, "module_v2", side_effect=AssertionError("runtime forbidden")):
            with self.assertRaises(ValueError):
                wrapper.run(SimpleNamespace(execute=False))


if __name__ == "__main__":
    unittest.main(verbosity=2)
