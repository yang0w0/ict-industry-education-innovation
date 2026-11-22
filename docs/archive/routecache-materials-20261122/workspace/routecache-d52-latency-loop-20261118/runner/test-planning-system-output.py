import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import planning_policy_trial as trial


class PlanningSystemOutputTest(unittest.TestCase):
    @unittest.skipUnless(sys.platform == "linux" and Path("/dev/shm").is_dir(), "requires Linux filesystem devices")
    def test_canonical_private_job_requires_real_other_device_and_fresh_outputs(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as storage, tempfile.TemporaryDirectory(dir="/dev/shm") as data:
            base = Path(storage) / "system-jobs"
            base.mkdir(mode=0o700)
            root = base / "latency-loop-new"
            root.mkdir(mode=0o700)
            (root / "candidate.bin").write_bytes(b"staged")
            with patch.object(trial, "SYSTEM_TRIALS", base):
                trial.system_job(root, Path(data))
                trial.check_writable(root)
                self.assertEqual({p.name for p in root.iterdir()}, {"candidate.bin"})
                with self.assertRaisesRegex(ValueError, "separate"):
                    trial.system_job(root, base)
                root.chmod(0o755)
                with self.assertRaisesRegex(ValueError, "0700"):
                    trial.system_job(root, Path(data))
                root.chmod(0o700)
                alias = base / "other-job"
                alias.symlink_to(root, target_is_directory=True)
                with self.assertRaisesRegex(ValueError, "canonical"):
                    trial.system_job(alias, Path(data))
                old = root / "all-results.json"
                old.write_bytes(b"existing archive")
                with self.assertRaisesRegex(ValueError, "fresh"):
                    trial.system_job(root, Path(data))
                self.assertEqual(old.read_bytes(), b"existing archive")

    def test_capacity_checks_output_and_resident_filesystems(self):
        root, data = Path("output"), Path("resident")
        space = {"output_free_bytes": trial.OUTPUT_START_BYTES["full"],
                 "resident_data_free_bytes": trial.RESIDENT_RESERVE_BYTES}
        with patch.object(trial, "measured_space", return_value=space) as measured:
            self.assertEqual(trial.free_space(root, data, trial.OUTPUT_START_BYTES["full"]), space)
            measured.assert_called_once_with(root, data)
            space["resident_data_free_bytes"] -= 1
            with self.assertRaisesRegex(ValueError, "Resident data disk"):
                trial.free_space(root, data, trial.OUTPUT_RESERVE_BYTES)
            space["output_free_bytes"] = trial.OUTPUT_RESERVE_BYTES - 1
            with self.assertRaisesRegex(ValueError, "System output"):
                trial.free_space(root, data, trial.OUTPUT_RESERVE_BYTES)

    def test_private_workspace_copies_warm_cache_and_restores_after_failure(self):
        with tempfile.TemporaryDirectory() as storage:
            base = Path(storage).resolve()
            old, root = base / "resident-tokenizer", base / "job"
            old.mkdir()
            root.mkdir()
            marker = old / "warm-cache"
            marker.write_bytes(b"prewarmed")
            cwd, tempdir, bytecode = Path.cwd(), tempfile.tempdir, sys.dont_write_bytecode
            with patch.dict(os.environ, {"TIKTOKEN_CACHE_DIR": str(old)}):
                before = dict(os.environ)
                with self.assertRaisesRegex(RuntimeError, "fixture failure"):
                    with trial.private_work_area(root):
                        self.assertEqual(Path.cwd(), root)
                        self.assertEqual(Path(tempfile.gettempdir()), root / "tmp")
                        self.assertTrue(sys.dont_write_bytecode)
                        self.assertEqual(Path(os.environ["XDG_CACHE_HOME"]), root / "cache")
                        private_cache = Path(os.environ["TIKTOKEN_CACHE_DIR"]) / "warm-cache"
                        self.assertEqual(private_cache.read_bytes(), b"prewarmed")
                        private_cache.write_bytes(b"private only")
                        raise RuntimeError("fixture failure")
                self.assertEqual(dict(os.environ), before)
            self.assertEqual((Path.cwd(), tempfile.tempdir, sys.dont_write_bytecode), (cwd, tempdir, bytecode))
            self.assertEqual(marker.read_bytes(), b"prewarmed")


if __name__ == "__main__":
    unittest.main()
