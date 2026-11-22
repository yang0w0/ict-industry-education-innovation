"""Run the existing entry-validation suite with the R7 candidate bound.

The environment intermittently fails TemporaryDirectory removal ("directory
not empty") because of Windows delete interception; the wrapper tolerates
cleanup races only.  Every assertion still runs.
"""
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

CAND = Path(__file__).resolve().parent
ROOT = CAND.parents[1]

_original = tempfile.TemporaryDirectory


class CleanupTolerant(_original):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault('ignore_cleanup_errors', True)
        super().__init__(*args, **kwargs)


tempfile.TemporaryDirectory = CleanupTolerant

spec = importlib.util.spec_from_file_location(
    'provision_supervisor', CAND / 'provision_supervisor.py')
module = importlib.util.module_from_spec(spec)
sys.modules['provision_supervisor'] = module
spec.loader.exec_module(module)

validation = ROOT / 'runs' / 'entry-validation'
sys.path.insert(0, str(validation))
suite = unittest.TestLoader().discover(str(validation), pattern='test_restart_entry.py')
result = unittest.TextTestRunner(verbosity=2).run(suite)
raise SystemExit(0 if result.wasSuccessful() else 1)
