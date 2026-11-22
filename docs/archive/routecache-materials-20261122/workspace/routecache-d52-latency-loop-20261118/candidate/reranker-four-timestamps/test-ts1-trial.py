from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from ts1_trial import ARM, PROBE_ORDINAL, measurement, planning_adapter, probe_chain, reranker_adapter, scope_adapter
from ts1_runtime import CUPTI_LIBRARY, CUPTI_TRACE, HOST_PHASE_ABI, HOST_PHASE_PROVIDERS, SERVER_TRACE, TS1Trace, owned, phase_provider_env


class TS1TrialTests(unittest.TestCase):
    def test_only_owned_fresh_clone_gets_probe_environment(self):
        with TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            library = root / CUPTI_LIBRARY
            library.write_bytes(b"fixture")
            trace = TS1Trace(library, root / CUPTI_TRACE, "ab" * 16, latency=True, launch_api=True,
                             max_bytes=owned.CUPTI_EXPANDED_MAX_BYTES, binary_sha256="ab" * 32)
            env = trace.environment(root, {})
            self.assertEqual(env["LD_PRELOAD"], str(library))
            self.assertEqual(env["ROUTECACHE_TS1_SCOPE"], trace.token)
            self.assertEqual(env["ROUTECACHE_TS1_SERVER_FILE"], str(root / SERVER_TRACE))
            with self.assertRaisesRegex(RuntimeError, "private clone"):
                trace.environment(root, {"ROUTECACHE_TS1_SCOPE": trace.token})
            with self.assertRaisesRegex(RuntimeError, "private clone"):
                trace.environment(root, {next(iter(HOST_PHASE_PROVIDERS)): "/fixture/preload"})
            with self.assertRaisesRegex(RuntimeError, "explicit submission"):
                replace(trace, latency=False).environment(root, {})
            (root / SERVER_TRACE).touch()
            with self.assertRaisesRegex(RuntimeError, "fresh traces"):
                trace.environment(root, {})

    def test_small_probe_requires_tagged_tasks_in_real_correlated_batches(self):
        tag = dict(lane="lookup", ordinal=PROBE_ORDINAL)
        rows = [
            dict(event="body", mono_ns=1, **tag),
            dict(event="enqueue", mono_ns=2, task=3, doc=0, **tag),
            dict(event="batch_start", mono_ns=3, batch=4, tid=5, complete=True, correlation=True,
                 members=[dict(task=3, slot=0, tokens=7)]),
            dict(event="batch_end", mono_ns=6, batch=4, tid=5, result=0),
            dict(event="http_terminal", mono_ns=7, status="completed", **tag),
        ]
        with TemporaryDirectory() as directory:
            trace = Path(directory) / SERVER_TRACE
            cupti = trace.with_name(CUPTI_TRACE)
            launch = [4, 9, 5, "driver", "cuGraphLaunch", "launch", 4, 5, 10, 11, 0]
            span = dict(event="ts1_batch", batch_id=4, tid=5, start_ns=2, end_ns=7, api_count=1)
            cupti.write_text(json.dumps(dict(event="ts1_api", v=launch)) + "\n" + json.dumps(span) + "\n")
            trace.write_text("".join(json.dumps(row) + "\n" for row in rows))
            self.assertTrue(probe_chain(trace, cupti, 1)["passed"])
            rows[2]["correlation"] = False
            trace.write_text("".join(json.dumps(row) + "\n" for row in rows))
            self.assertFalse(probe_chain(trace, cupti, 1)["passed"])
            rows[2]["correlation"] = True
            trace.write_text("".join(json.dumps(row) + "\n" for row in rows))
            launch[2] = 99
            cupti.write_text(json.dumps(dict(event="ts1_api", v=launch)) + "\n" + json.dumps(span) + "\n")
            self.assertFalse(probe_chain(trace, cupti, 1)["passed"])

    def test_staged_adapters_only_change_the_private_sources(self):
        root = Path(__file__).resolve().parents[2]
        names = {"runner/planning_policy_trial.py": planning_adapter, "runner/extra_reranker.py": reranker_adapter,
                 "candidate/reranker-cupti/scope.py": scope_adapter}
        for name, adapter in names.items():
            original = (root / name).read_text(encoding="utf-8")
            self.assertNotEqual(adapter(original), original)
            compile(adapter(original), name, "exec")
        self.assertEqual(ARM, "capture")

    def test_host_phase_resolves_only_the_pinned_provider_paths_and_digests(self):
        receipt = Path(__file__).resolve().parents[2] / "analysis" / HOST_PHASE_ABI
        libraries = {item["path"]: item["sha256"] for item in json.loads(receipt.read_bytes())["libraries"].values()}
        providers = phase_provider_env(libraries, receipt)
        self.assertEqual(set(providers), set(HOST_PHASE_PROVIDERS))
        libraries[providers["ROUTECACHE_TS1_HOST_LLAMA_PROVIDER"]] = "0" * 64
        with self.assertRaisesRegex(RuntimeError, "host-phase provider differs"):
            phase_provider_env(libraries, receipt)

    def test_failed_pressure_canary_prevents_measurement_clone_start(self):
        root = Path("latency-loop-ts2")
        case = root / "latency-loop-ts2-capture"
        endpoint = {"endpoint": "http://127.0.0.1:18193/rerank", "model": "fixture"}
        result = {"passed": False, "scoped_kernels": 99_999}
        save = Mock()
        with patch("resident_reranker_position_trial._reranker", return_value=endpoint), \
                patch("reranker_position_evidence.probe_payloads", return_value=[{}] * 8), \
                patch("ts1_trial.planning.read", return_value={"probes": [{}] * 8}), \
                patch("ts1_canary.independent_canary", return_value=result), \
                patch("extra_reranker.temporary_reranker") as measurement_clone:
            with self.assertRaisesRegex(ValueError, "pressure canary failed"):
                with measurement("ab" * 16, "a" * 64)(Mock(), root, root, ARM, case, {}, save, Mock(), lock=Mock()):
                    self.fail("C64 must not start after a failed pressure canary")
        measurement_clone.assert_not_called()
        save.assert_called_once_with(f"{case.name}-ts1-pressure-canary.safe.json", result)


if __name__ == "__main__":
    unittest.main()
