"""Narrow local checks for import isolation and observation-only lease ownership."""

from importlib.machinery import ModuleSpec
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import lease
import routecache_core_queue_loader as loader


class CoreImportTest(unittest.TestCase):
    def test_finder_targets_only_core_and_executes_sealed_code(self):
        with TemporaryDirectory() as tmp:
            site = Path(tmp).resolve()
            source = site / "vllm/v1/engine/core.py"
            source.parent.mkdir(parents=True)
            source.write_text("native = True\n", encoding="utf-8")
            original = Mock()
            spec = ModuleSpec(loader.CORE, original, origin=str(source))
            receipt = Mock()
            finder = loader.CoreOverlayFinder(compile("sealed = True", "<sealed>", "exec"), receipt)
            with patch.object(loader.PathFinder, "find_spec", return_value=spec) as find, \
                    patch.object(loader, "check_native_sources") as pins:
                self.assertIsNone(finder.find_spec("vllm.v1.executor.uniproc_executor"))
                find.assert_not_called()
                loaded = finder.find_spec(loader.CORE)
                pins.assert_called_once_with(site)
                self.assertIs(loaded, spec)
                self.assertEqual(loaded.origin, str(source))
                module = SimpleNamespace()
                loaded.loader.exec_module(module)
            self.assertTrue(module.sealed)
            original.exec_module.assert_not_called()
            receipt.assert_called_once_with()
            self.assertEqual(source.read_text(encoding="utf-8"), "native = True\n")

    def test_invalid_opt_in_aborts_python_startup(self):
        root = Path(__file__).resolve().parent
        with TemporaryDirectory() as tmp:
            env = {**os.environ, "PYTHONPATH": str(root), loader.ENV: str(Path(tmp) / "absent")}
            run = subprocess.run([sys.executable, "-B", "-c", "print('application-ran')"], env=env,
                                 cwd=tmp, capture_output=True, text=True, check=False)
            self.assertNotEqual(run.returncode, 0)
            self.assertNotIn("application-ran", run.stdout)
            self.assertIn("Core queue overlay rejected startup", run.stderr)


@unittest.skipUnless(sys.platform == "linux", "Linux observation lock and file permissions")
class CoreLeaseTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.observe = self.root / "cpu-chain-private"
        self.observe.mkdir(mode=0o700)
        self.clients = self.root / "native-client"
        self.clients.mkdir(mode=0o700)
        self.lock = self.root / "performance.lock"
        self.lock.touch()
        self.enterContext(patch.object(lease, "PERFORMANCE_LOCK", self.lock))
        self.phase = self.observe / "phase.json"
        self.observer = SimpleNamespace(stamp=lambda: 1_000, with_overlay=self.overlay)

    @staticmethod
    def overlay(env, root):
        env.update(PYTHONPATH=str(root), PYTHONDONTWRITEBYTECODE="1")

    def test_modes_share_lock_and_preserve_legacy_role_clock(self):
        import fcntl

        original = dict(os.environ)
        tokens = []
        with self.lock.open("rb") as lock:
            for mode in ("off", "observe"):
                with lease.core_queue_lease(self.observer, self.root, self.observe, mode=mode, lease_seconds=30,
                                            lock=lock, client_root=self.clients) as token:
                    tokens.append(token)
                    expected = {"role": "G", "until": 30_000_001_000, "core_queue": {"mode": mode, "token": token}}
                    self.assertEqual(json.loads(self.phase.read_bytes()), expected)
                    self.assertEqual(os.environ[lease.CLIENT_ENV], str(self.clients))
                self.assertFalse(self.phase.exists())
                self.assertEqual(dict(os.environ), original)
                with self.lock.open("rb") as rival:
                    with self.assertRaises(BlockingIOError):
                        fcntl.flock(rival, fcntl.LOCK_EX | fcntl.LOCK_NB)
        self.assertEqual(len(set(tokens)), 2)

    def test_existing_or_replaced_lease_is_retained(self):
        with self.lock.open("rb") as lock:
            self.phase.write_bytes(b"old")
            with self.assertRaisesRegex(ValueError, "already exists"), \
                    lease.core_queue_lease(self.observer, self.root, self.observe, mode="observe", lease_seconds=30, lock=lock):
                self.fail("Existing lease replaced")
            self.assertEqual(self.phase.read_bytes(), b"old")
            self.phase.unlink()
            replacement = self.observe / "external-lease.json"
            replacement.write_bytes(b"new")
            with self.assertRaisesRegex(ValueError, "changed ownership"), \
                    lease.core_queue_lease(self.observer, self.root, self.observe, mode="observe", lease_seconds=30, lock=lock):
                replacement.replace(self.phase)
            self.assertEqual(self.phase.read_bytes(), b"new")


if __name__ == "__main__":
    unittest.main()
