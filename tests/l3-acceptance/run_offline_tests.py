"""M16 offline regression runner with one owned artifact tree per test.

No native model assets or business load are started by this runner. Individual
tests may create bounded loopback fixtures; their receipts remain in output_root.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest


ENV_KEYS = ("PERF_DAY_LOG_TEST_ROOT", "PERF_DAY_BUDGET_ROOT",
            "PERF_DAY_CAPTURE_ARTIFACT_DIR", "PERF_DAY_TEST_ROOT",
            "PERF_DAY_WAL_TEST_ROOT", "TEMP", "TMP", "TMPDIR")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--pattern", default="test_*.py")
    args = parser.parse_args()
    root = args.output_root
    if not root.is_absolute():
        parser.error("--output-root must be absolute")
    root.mkdir(parents=True, exist_ok=False)
    original_environment = {key: os.environ.get(key) for key in ENV_KEYS}

    class OwnedResult(unittest.TextTestResult):
        def startTest(self, test):
            super().startTest(test)
            self.saved_environment = {key: os.environ.get(key) for key in ENV_KEYS}
            self.saved_tempdir = tempfile.tempdir
            name = f"{self.testsRun:04d}-" + hashlib.sha256(test.id().encode()).hexdigest()[:12]
            owned = root / name
            for suffix in ("tmp", "logs", "wal"):
                (owned / suffix).mkdir(parents=True, exist_ok=False)
            os.environ.update({
                "PERF_DAY_LOG_TEST_ROOT": str(owned / "logs"),
                "PERF_DAY_BUDGET_ROOT": str(owned),
                "PERF_DAY_CAPTURE_ARTIFACT_DIR": str(owned / "capture"),
                "PERF_DAY_TEST_ROOT": str(owned / "tmp"),
                "PERF_DAY_WAL_TEST_ROOT": str(owned / "wal"),
                **{key: str(owned / "tmp") for key in ("TEMP", "TMP", "TMPDIR")},
            })
            # Each HTTP fixture creates its own fresh capture directory.
            # Do not create it here or reuse another test's evidence.
            tempfile.tempdir = None

        def stopTest(self, test):
            try:
                for key, value in self.saved_environment.items():
                    if value is None:
                        os.environ.pop(key, None)
                    else:
                        os.environ[key] = value
                tempfile.tempdir = self.saved_tempdir
            finally:
                super().stopTest(test)

    suite = unittest.defaultTestLoader.discover(str(Path(__file__).resolve().parent), pattern=args.pattern)
    result = unittest.TextTestRunner(verbosity=2, resultclass=OwnedResult).run(suite)
    restored = all(os.environ.get(key) == value for key, value in original_environment.items())
    report = {
        "tests_run": result.testsRun,
        "failures": [test.id() for test, _ in result.failures],
        "errors": [test.id() for test, _ in result.errors],
        "skipped": [{"test": test.id(), "reason": reason} for test, reason in result.skipped],
        "environment_restored": restored,
        "successful": result.wasSuccessful() and restored,
        "scope": "offline tests and bounded loopback fixtures; no native model or business-load acceptance",
    }
    (root / "result.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    if not restored:
        raise RuntimeError("offline test environment was not restored")
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
