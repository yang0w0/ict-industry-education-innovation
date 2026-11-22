import hashlib
import os
from pathlib import Path
import shutil
import stat
import tempfile
import unittest
from unittest.mock import patch

from private_module_cache_v03 import owned_path, stage_private_cache

ROOT = Path(__file__).resolve().parents[1]


class PrivateCacheTests(unittest.TestCase):
    def setUp(self):
        parent = ROOT/'analysis/runner-repair-03/fixture-tmp'
        parent.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=parent)
        self.sandbox = Path(self.temp.name).resolve()
        assert self.sandbox.is_relative_to(ROOT.resolve())
        self.root = self.sandbox/'owned'
        self.seed = self.root/'seed'
        self.seed.mkdir(parents=True)
        self.source = self.seed/'module.go'
        self.source.write_bytes(b'package fixture\n')
        self.source.chmod(stat.S_IREAD)
        self.original = self.source.read_bytes(), self.source.stat().st_mode, self.source.stat().st_mtime_ns

    def tearDown(self):
        assert self.sandbox.resolve().is_relative_to(ROOT.resolve())
        for p in self.sandbox.rglob('*'):
            assert p.resolve().is_relative_to(self.sandbox)
            if p.is_file():p.chmod(stat.S_IREAD | stat.S_IWRITE)
        self.temp.cleanup()

    def stage(self, run):
        return stage_private_cache(self.root, self.seed, self.root/run/'modcache', self.root/run/'copy.json')

    def test_readonly_old_overwrite_fails_new_independent_runs_pass(self):
        old = self.root/'old'
        shutil.copytree(self.seed, old)
        if os.name == 'nt':
            with self.assertRaises(shutil.Error):shutil.copytree(self.seed, old, dirs_exist_ok=True)
        a, b = self.stage('run1'), self.stage('run2')
        self.assertEqual(a['tree_sha256'], b['tree_sha256'])
        self.assertEqual((self.source.read_bytes(), self.source.stat().st_mode, self.source.stat().st_mtime_ns), self.original)
        self.assertEqual(a['files'], 1)
        self.assertEqual((self.root/'run1/modcache/module.go').read_bytes(), self.original[0])

    def test_existing_destination_refused_unchanged(self):
        self.stage('run')
        target = self.root/'run/modcache/module.go'
        before = target.read_bytes(), target.stat().st_mode
        with self.assertRaises(FileExistsError):self.stage('run')
        self.assertEqual((target.read_bytes(), target.stat().st_mode), before)

    def test_foreign_seed_and_destination_refused_before_scanning(self):
        foreign = self.sandbox/'foreign'
        foreign.mkdir();(foreign/'marker').write_bytes(b'untouched')
        with patch('private_module_cache_v03.os.scandir', side_effect=AssertionError('must not scan')):
            with self.assertRaises(ValueError):stage_private_cache(self.root, foreign, self.root/'run/cache', self.root/'run/map.json')
            with self.assertRaises(ValueError):stage_private_cache(self.root, self.seed, foreign/'cache', self.root/'run/map.json')
        self.assertEqual((foreign/'marker').read_bytes(), b'untouched')

    def test_overlap_and_reparse_refused(self):
        with self.assertRaises(ValueError):stage_private_cache(self.root, self.seed, self.seed/'nested', self.root/'map.json')
        with patch('private_module_cache_v03._reparse', return_value=True):
            with self.assertRaises(ValueError):owned_path(self.root, self.seed)

    def test_expired_staging_stops_before_destination_creation(self):
        target=self.root/'expired/cache'
        with self.assertRaises(TimeoutError):stage_private_cache(self.root,self.seed,target,self.root/'expired/map.json',deadline_unix=0)
        self.assertFalse(target.exists())


if __name__ == '__main__':unittest.main()
