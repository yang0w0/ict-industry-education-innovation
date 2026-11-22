"""Bounded offline fixtures only; no controller preflight or native dispatch."""
import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from helpers import sha, save, utc

BASE = Path(__file__).resolve().parent


def main():
    fixture_root = BASE / 'acquire-v4-root-fixtures'
    fixture_root.mkdir(exist_ok=True)
    fixture_root = fixture_root.resolve(strict=True)
    tempfile.tempdir = str(fixture_root)
    original_rmtree = shutil.rmtree

    def scoped_rmtree(path, *args, **kwargs):
        absolute = Path(path).resolve()
        if absolute == fixture_root or not absolute.is_relative_to(fixture_root):
            raise RuntimeError('Fixture cleanup outside explicit owned root')
        return original_rmtree(absolute, *args, **kwargs)

    shutil.rmtree = scoped_rmtree
    output = io.StringIO()
    suite = unittest.defaultTestLoader.loadTestsFromName('test_acquire_timeout_diagnostic_v4')
    result = unittest.TextTestRunner(stream=output, verbosity=2).run(suite)
    log = BASE / 'round-004/acquire-v4-root-fixtures-v2.log'
    with log.open('x', encoding='utf-8') as stream:
        stream.write(output.getvalue())
    receipt = {'at_utc': utc(), 'passed': result.wasSuccessful(), 'tests_run': result.testsRun,
        'failures': len(result.failures), 'errors': len(result.errors), 'skips': len(result.skipped),
        'fixture_root': str(fixture_root), 'log': str(log), 'log_sha256': sha(log),
        'source_files': {name: sha(BASE / name) for name in
            ('acquire_timeout_diagnostic_v4.py', 'acquire_timeout_diagnostic_runner_v4.py',
             'acquire_timeout_diag_verify_v4.py', 'test_acquire_timeout_diagnostic_v4.py',
             'live_inventory_retry_v2.py', 'test_live_inventory_retry_v2.py')},
        'services_or_native_dispatch': False, 'Goal_complete': False}
    save(BASE / 'round-004/acquire-v4-root-validation-v2.json', receipt)
    print(json.dumps(receipt, ensure_ascii=True))
    if not result.wasSuccessful():
        print(output.getvalue())
        raise SystemExit(1)


if __name__ == '__main__':
    main()
