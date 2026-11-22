from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import planning_policy_trial as trial


@unittest.skipUnless(sys.platform == "linux" and Path("/dev/shm").is_dir(), "requires two Linux filesystems")
class PlanningSystemRunTest(unittest.TestCase):
    def test_two_arms_use_private_paths_and_hold_original_lock(self):
        self.exercise_pair(ubatch=False)

    def test_temporary_ranker_has_same_endpoint_and_lock_in_both_arms(self):
        self.exercise_pair(ubatch=True)

    def test_handoff_lease_wraps_only_native_execution_with_same_arms(self):
        self.exercise_pair(ubatch=True, observe=True)

    def test_handoff_lease_uses_original_ranker_without_relaunch(self):
        self.exercise_pair(ubatch=False, observe=True)

    def exercise_pair(self, *, ubatch, observe=False):
        import fcntl

        with tempfile.TemporaryDirectory(dir="/tmp") as system_tmp, tempfile.TemporaryDirectory(dir="/dev/shm") as data_tmp:
            base, data = Path(system_tmp), Path(data_tmp)
            if base.stat().st_dev == data.stat().st_dev:
                self.skipTest("requires two distinct devices")
            system = base / "routecache-c64-trials"
            root = system / "short-fixture"
            source = data / "resident-source"
            for path in (system, root, source):
                path.mkdir(mode=0o700)
            lock, receipt, inputs = data / "performance.lock", data / "receipt.json", data / "main.jsonl"
            lock.touch()
            receipt.write_text(json.dumps({"source_job": str(source)}), encoding="utf-8")
            inputs.write_bytes(b"fixture input\n")
            (source / "spec.json").write_text(json.dumps({"candidate_sha": trial.BASELINE,
                                                          "seed_protocol": "historical", "overlay": {}}), encoding="utf-8")
            ranker = {"endpoint": "http://127.0.0.1:18192/reranking", "timeout_ms": 1000}
            config = {"server": {}, "models": [{}], "cache": {"l3": {"vector_store": {}, "reranker": ranker}},
                      "metrics": {"latency_phases": {}}}
            config_bytes = json.dumps(config).encode()
            (source / "active.yaml").write_bytes(config_bytes)
            tokenizer = data / "tokenizer-source"
            tokenizer.mkdir()
            (tokenizer / "seed").write_bytes(b"cached tokenizer\n")
            expected_data = {path: path.read_bytes() for path in data.rglob("*") if path.is_file()}

            def holds_original_lock():
                with lock.open("rb") as rival:
                    with self.assertRaises(BlockingIOError):
                        fcntl.flock(rival, fcntl.LOCK_EX | fcntl.LOCK_NB)

            def prepare(plan):
                holds_original_lock()
                self.assertEqual(plan["candidate_sha"], trial.GATEWAY)
                (root / "active.yaml").write_bytes(config_bytes)
                os.environ["TIKTOKEN_CACHE_DIR"] = str(tokenizer)

            def save(name, value):
                (root / name).write_text(json.dumps(value), encoding="utf-8")

            calls, ranker_activity, leases, ranker_drains = [], [], [], []
            core = SimpleNamespace(ROOT=data)
            runtime = {"source": str(source)}

            def verify(campaign, *, expected_root, require_drained):
                holds_original_lock()
                self.assertEqual(expected_root, source)
                self.assertTrue(require_drained)
                return [], runtime, {"gpu_resident_models": 6, "services": {"reranker": {"gpu_index": 1}}}

            def native_run(cfg, role, input_path, output, concurrency, seconds, count, *, guard):
                holds_original_lock()
                guard()
                self.assertEqual((core.ROOT, Path.cwd(), input_path), (root, root, inputs))
                self.assertEqual((role, concurrency, seconds, count), ("G", 64, 300, 2000))
                self.assertEqual(leases, [output.parent.name] if observe else [])
                self.assertEqual(Path(tempfile.gettempdir()), root / "tmp")
                self.assertEqual((Path(os.environ["TIKTOKEN_CACHE_DIR"]) / "seed").read_bytes(), b"cached tokenizer\n")
                calls.append((output, os.environ.get(trial.POLICY_ENV)))
                output.mkdir()
                child = ('from pathlib import Path; import sys, tempfile; '
                         'Path(sys.argv[1]).write_text(str(Path.cwd()) + "\\n" + tempfile.gettempdir(), encoding="utf-8")')
                subprocess.run([sys.executable, "-B", "-c", child, str(output / "witness")], cwd=core.ROOT, check=True)

            def run_window(concurrency, role, tag, seconds):
                case = root / tag
                case.mkdir()
                import yaml

                arm = yaml.safe_load(Path(os.environ["ROUTECACHE_BENCH_CONFIG"]).read_bytes())
                l3 = arm["cache"]["l3"]
                if ubatch:
                    self.assertEqual(ranker_activity, [tag])
                    self.assertEqual(l3["reranker"]["endpoint"], "http://127.0.0.1:18193/reranking")
                else:
                    self.assertEqual(l3["reranker"]["endpoint"], "http://127.0.0.1:18192/reranking")
                arm["server"]["listen"] = "127.0.0.1:28093"
                arm["models"][0]["cache_revision"] = "joint4030-" + tag
                l3["knowledge_revision"] = "joint4030-20261117-" + tag
                l3["vector_store"]["collection"] = "joint4030_20261117_" + tag.replace("-", "_")
                arm["metrics"] = {"accept_timing": {"enabled": True, "capacity": 16384, "backlog_sample_interval_ms": 0},
                                  "latency_phases": {"capacity": 16384}}
                (case / "gateway.yaml").write_text(json.dumps(arm), encoding="utf-8")
                campaign.drained()
                self.assertFalse(leases)
                campaign.native.run({}, role, inputs, case / "native", concurrency, seconds, 20000)
                self.assertFalse(leases)
                campaign.drained()

            @contextmanager
            def capture(case, seconds, guard):
                self.assertEqual(seconds, 300)
                holds_original_lock()
                leases.append(case.name)
                try:
                    yield guard
                finally:
                    self.assertEqual(leases.pop(), case.name)

            @contextmanager
            def short_reranker(_campaign, work, resident, _label, case, window_config, _save, guard):
                holds_original_lock()
                self.assertEqual((work, resident, Path.cwd()), (root, source, root))
                self.assertEqual(window_config["cache"]["l3"]["reranker"]["endpoint"],
                                 "http://127.0.0.1:18193/reranking")
                guard()
                ranker_activity.append(case.name)
                try:
                    yield (lambda seconds, guard: capture(case, seconds, guard)) if observe else None
                finally:
                    self.assertEqual(ranker_activity.pop(), case.name)

            def resident_capture(src, config, engines, case, seconds, guard, *, results):
                self.assertEqual((src, config, engines, results), (source, runtime, [], {}))
                return capture(case, seconds, guard)

            def drain_original(current, *ports):
                holds_original_lock()
                self.assertIs(current, campaign)
                ranker_drains.extend(ports)

            campaign = SimpleNamespace(native=SimpleNamespace(core=core, run=native_run), run_window=run_window,
                                       request=lambda path: (None, b'{"result":{"collections":[],"points_count":64}}'),
                                       stop_frontend=holds_original_lock, drained=holds_original_lock)
            modules = {"campaign": campaign,
                       "resident_services": SimpleNamespace(DATA_DISK=data, RECEIPT=receipt, flag=None, verify=verify),
                       "extra_reranker": SimpleNamespace(ORIGINAL_PORT=18192, drain_rerankers=drain_original),
                       "planning_handoff": SimpleNamespace(capture_handoff=resident_capture),
                       "run_pair": SimpleNamespace(BENCH=data, LOCK=lock, ROOT=root, prepare_assets=prepare,
                                                   save=save, status=lambda *_args, **_kwargs: None)}
            cwd, tempdir = Path.cwd(), tempfile.tempdir
            previous_umask = os.umask(0o077)
            try:
                with patch.dict(sys.modules, modules), patch.dict(os.environ), patch.object(sys, "path", sys.path.copy()), \
                        patch.object(trial, "SYSTEM_TRIALS", system), patch.object(trial, "INPUT", trial.sha(inputs)), \
                        patch.object(trial, "preflight", return_value=[]), \
                        patch.object(trial, "measured_space", return_value={"output_free_bytes": 7_000_000_000,
                                                                          "resident_data_free_bytes": 400_000_000}), \
                        patch.object(trial, "arm_report"), patch.object(trial, "pair_report", return_value={}):
                    alternate = (dict(short_arm_env={"ub512": {}, "ub1024": {}}, summary=lambda *_: None,
                                      short_reranker=short_reranker) if ubatch else {})
                    if observe and not ubatch:
                        alternate = dict(short_arm_env={"no-spec-off": {}, "no-spec-on": {}}, summary=lambda *_: None,
                                         short_handoff={})
                    trial.run("short", trial.GATEWAY, None, None, root, system_output=True, **alternate)
            finally:
                os.umask(previous_umask)

            self.assertEqual((core.ROOT, Path.cwd(), tempfile.tempdir, campaign.native.run), (data, cwd, tempdir, native_run))
            self.assertEqual([policy for _, policy in calls], [trial.POLICY if (ubatch or observe) else None, trial.POLICY])
            self.assertIs(campaign.drained, holds_original_lock)
            self.assertEqual(ranker_drains, [18192] * 5 if observe and not ubatch else [])
            self.assertFalse(ranker_activity)
            for output, _ in calls:
                self.assertTrue(output.is_relative_to(root))
                self.assertEqual((output / "witness").read_text().splitlines(), [str(root), str(root / "tmp")])
            self.assertEqual({path: path.read_bytes() for path in data.rglob("*") if path.is_file()}, expected_data)
            with lock.open("rb") as released:
                fcntl.flock(released, fcntl.LOCK_EX | fcntl.LOCK_NB)
