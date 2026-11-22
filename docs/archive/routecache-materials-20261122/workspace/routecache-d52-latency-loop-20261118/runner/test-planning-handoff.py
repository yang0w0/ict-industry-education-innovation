from contextlib import contextmanager
import gzip
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import planning_handoff as trial


@unittest.skipUnless(sys.platform == "linux" and Path("/dev/shm").is_dir(), "requires two Linux filesystems")
class HandoffCaptureTest(unittest.TestCase):
    def setUp(self):
        data = self.enterContext(tempfile.TemporaryDirectory(dir="/dev/shm"))
        system = self.enterContext(tempfile.TemporaryDirectory(dir="/tmp"))
        self.source, self.case = Path(data), Path(system)
        if self.source.stat().st_dev == self.case.stat().st_dev:
            self.skipTest("requires two distinct devices")
        self.observe = self.source / "cpu-chain-private"
        self.observe.mkdir()
        self.phase = self.observe / "phase.json"
        self.raw = self.observe / "G-engine-19011-1.jsonl"
        self.raw.write_text('{"event":"anchor"}\n{"event":"previous"}\n', encoding="utf-8")
        self.before = self.raw.read_bytes()
        self.results = {}
        self.guard = Mock()
        self.clock = dict(aiperf_mono_confirmed=True)
        self.proof = dict(corroborated=True)
        self.native = self.case / "native"
        self.native.mkdir()

        observer = SimpleNamespace(clock=Mock(return_value=self.clock), stamp=Mock(side_effect=(10, 20)),
                                   client_overlay=self.lease,
                                   client_clock=Mock(return_value=(self.clock, self.proof)))
        taps = SimpleNamespace(load_observer=Mock(return_value=(self.observe, observer, {}, "secret")),
                               require_retained_anchors=Mock(), cursor_set=self.cursor, events_between=self.events)
        self.enterContext(patch.dict(sys.modules, {"resident_primary_veto_trial": taps}))
        self.space = self.enterContext(patch.object(trial.shutil, "disk_usage",
                                                     return_value=SimpleNamespace(free=200 * 1024 * 1024)))

    @contextmanager
    def lease(self, source, observe, role, lease_seconds):
        self.assertEqual((source, observe, role, lease_seconds), (self.source, self.observe, "G", 640))
        self.phase.write_text("owned", encoding="utf-8")
        try:
            with patch.dict(os.environ, {trial.CLIENT_ENV: str(observe)}):
                yield
        finally:
            self.phase.unlink()

    def cursor(self, observe, role, _processes):
        self.assertEqual((observe, role), (self.observe, "G"))
        info = self.raw.stat()
        return {self.raw: (info.st_dev, info.st_ino, info.st_size, 19011, 1)}

    def events(self, before, after, first, last):
        self.assertEqual((first, last), (10, 20))
        self.assertEqual(after[self.raw][2], self.raw.stat().st_size)
        yield {"event": "anchor"}
        for line in self.raw.read_bytes()[before[self.raw][2]:].splitlines():
            yield json.loads(line)

    def capture(self):
        return trial.capture_handoff(self.source, {}, [], self.case, 300, self.guard, results=self.results)

    def outcome(self, error=None):
        (self.native / "process.json").write_text(json.dumps(
            dict(error=error, cleanup_alive=[], returncode=0 if error is None else None)), encoding="utf-8")

    def receipt(self):
        return trial.read(self.case / "planning-handoff-capture.safe.json")

    def test_keeps_only_fresh_handoff_rows_and_records_data_disk_growth(self):
        suffix = b'{"event":"engine_handoff"}\n{"event":"enqueue"}\n{"event":"step_return"}\n'
        with self.capture() as guard:
            self.assertTrue(self.phase.exists())
            self.assertEqual(Path(os.environ[trial.CLIENT_ENV]), self.case / "handoff-client-clock")
            with self.raw.open("ab") as raw:
                raw.write(suffix)
            guard()
            self.outcome()
        self.assertFalse(self.phase.exists())
        self.assertEqual(self.raw.read_bytes(), self.before + suffix)
        record = self.results[self.case.name]
        self.assertEqual(record["expected_clock"], self.clock)
        with gzip.open(record["path"], "rt", encoding="utf-8") as file:
            self.assertEqual([json.loads(line)["event"] for line in file], ["anchor", "engine_handoff", "enqueue"])
        receipt = self.receipt()
        self.assertEqual(receipt["raw_suffix_bytes_by_file"], {self.raw.name: len(suffix)})
        self.assertEqual(receipt["archive_sha256"], trial.sha(record["path"]))
        self.assertEqual(self.guard.call_count, 3)

    def test_growth_abort_releases_lease_before_native_cleanup_and_skips_archive(self):
        with patch.object(trial, "RAW_ARM_CAP_BYTES", 1), self.capture() as guard:
            self.raw.write_bytes(self.before + b"extra\n")
            with self.assertRaisesRegex(ValueError, "polling cap"):
                guard()
            self.assertFalse(self.phase.exists())
            self.outcome("ValueError")
        self.assertEqual(self.receipt()["status"], "unavailable")
        self.assertIn("polling cap", self.receipt()["failure"])
        self.assertTrue(self.receipt()["lease_released"])
        self.assertFalse(self.results)
        self.assertFalse((self.case / "planning-handoff.safe.jsonl.gz").exists())

    def test_no_lease_when_resident_disk_has_only_its_existing_reserve(self):
        self.space.return_value.free = trial.RESIDENT_RESERVE_BYTES
        with self.assertRaisesRegex(ValueError, "logging allowance"), self.capture():
            self.fail("admitted without space for the resident logs")
        self.assertFalse(self.phase.exists())
        self.assertFalse(self.results)
        self.assertEqual(self.raw.read_bytes(), self.before)

    def test_existing_staging_file_is_preserved(self):
        staging = self.phase.with_suffix(".tmp")
        staging.write_text("foreign", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "already exists"), self.capture():
            self.fail("admitted over an existing phase staging file")
        self.assertEqual(staging.read_text(encoding="utf-8"), "foreign")
        self.assertFalse(self.phase.exists())


if __name__ == "__main__":
    unittest.main()
