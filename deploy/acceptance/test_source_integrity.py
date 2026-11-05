"""Run on isolated CI only: Git/.git-free provenance and tamper rejection."""
import importlib.util
import json
import os
import subprocess
import tempfile
import tarfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock
from source_integrity import IntegrityError,describe_source,sha_bytes,sha_file,write_baseline,read_baseline

spec=importlib.util.spec_from_file_location('package_source',Path(__file__).with_name('package-source.py'))
package_source=importlib.util.module_from_spec(spec);spec.loader.exec_module(package_source)


class SourceIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.scratch=tempfile.TemporaryDirectory(prefix='routecache-source-test-')
        self.addCleanup(self.scratch.cleanup)
        self.work=Path(self.scratch.name);self.root=self.work/'original';self.root.mkdir()
        self.git('init');self.git('config','user.name','Source integrity fixture')
        self.git('config','user.email','fixture@example.invalid')
        files={'README.md':b'original\n','delete.txt':b'delete me\n','binary.bin':bytes(range(256)),
               'internal/cache/essential.go':b'package cache\n',
               '.gitattributes':b'*.ps1 text eol=crlf\n','bootstrap.ps1':b"Write-Output 'original'\n",
               'deploy/acceptance/tools.lock.json':b'{"product_version":"0.2.0","release_status":"candidate-internal-review"}',
               'docs/desktop-acceptance/source-provenance.json':b'{"base_commit":"fixture-only"}'}
        for name,data in files.items():
            path=self.root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
        self.git('add','--',*files.keys());self.git('commit','-m','Synthetic baseline')
        self.base=self.git('rev-parse','HEAD').strip()
        (self.root/'README.md').write_bytes(b'changed\n')
        (self.root/'delete.txt').unlink()
        (self.root/'new.go').write_bytes(b'package example\n')
        (self.root/'binary.bin').write_bytes(b'\0new binary\xff\n')
        (self.root/'bootstrap.ps1').write_bytes(b"Write-Output 'changed'\r\n")

    def git(self,*args):
        return subprocess.check_output(['git','-C',str(self.root),*args],stderr=subprocess.DEVNULL).decode().strip()

    def extracted(self):
        output=self.work/'source.zip'
        receipt=package_source.create_bundle(self.root,output,self.base)
        extracted=self.work/'extracted';extracted.mkdir()
        with zipfile.ZipFile(output) as archive:archive.extractall(extracted)
        return extracted/'routecache-source',receipt['source_manifest_sha256']

    def rewrite_manifest(self,source,change):
        path=source.parent/'SOURCE-MANIFEST.json'
        manifest=json.loads(path.read_text());change(manifest)
        path.write_text(json.dumps(manifest),encoding='utf-8')
        return sha_file(path)

    def test_git_fingerprint_covers_dirty_and_untracked_actual_bytes(self):
        result=describe_source(self.root)
        by_name={record['path']:record for record in result['files']}
        self.assertTrue(result['git_status_dirty'])
        self.assertEqual(by_name['bootstrap.ps1']['sha256'],sha_file(self.root/'bootstrap.ps1'))
        self.assertIn('new.go',by_name);self.assertNotIn('delete.txt',by_name)
        self.assertIn('internal/cache/essential.go',by_name)

    def test_git_metadata_is_pruned_but_never_a_candidate_source(self):
        result=describe_source(self.root)
        self.assertFalse(any('.git' in Path(record['path']).parts for record in result['files']))
        # Bundle creation calls assert_files on a real checkout, including .git.
        source,anchor=self.extracted()
        self.assertEqual(describe_source(source,anchor)['origin'],'externally-anchored-source-bundle')

    def test_extracted_bundle_rejects_injected_git_metadata(self):
        source,anchor=self.extracted();(source/'.git').mkdir()
        with self.assertRaises(IntegrityError):describe_source(source,anchor)

    def test_baseline_keeps_canonical_blob_bytes_despite_crlf_checkout_attribute(self):
        baseline=self.work/'baseline.tar'
        write_baseline(self.root,self.base,baseline)
        expected_tree=self.git('rev-parse',self.base+'^{tree}')
        read_baseline(baseline,expected_tree)
        with tarfile.open(baseline) as archive:
            self.assertEqual(archive.extractfile('bootstrap.ps1').read(),b"Write-Output 'original'\n")

    def test_gitless_source_replays_binary_new_deleted_and_crlf(self):
        source,anchor=self.extracted()
        self.assertFalse((source/'.git').exists())
        result=describe_source(source,anchor)
        self.assertEqual(result['origin'],'externally-anchored-source-bundle')
        self.assertEqual((source/'bootstrap.ps1').read_bytes(),(self.root/'bootstrap.ps1').read_bytes())
        self.assertEqual(result['verification']['publisher_signature'],'not_provided')

    def test_gitless_requires_external_anchor(self):
        source,_=self.extracted()
        with mock.patch.dict(os.environ,{},clear=True):
            with self.assertRaises(IntegrityError):describe_source(source)

    def test_changed_source_rejected(self):
        source,anchor=self.extracted();(source/'new.go').write_bytes(b'tampered')
        with self.assertRaises(IntegrityError):describe_source(source,anchor)

    def test_extra_unlisted_source_rejected(self):
        source,anchor=self.extracted();(source/'extra.go').write_bytes(b'package extra')
        with self.assertRaises(IntegrityError):describe_source(source,anchor)

    def test_changed_manifest_rejected_by_external_anchor(self):
        source,anchor=self.extracted()
        self.rewrite_manifest(source,lambda value:value.update(version='forged'))
        with self.assertRaises(IntegrityError):describe_source(source,anchor)

    def test_changed_diff_rejected(self):
        source,anchor=self.extracted();(source.parent/'SOURCE-DIFF.patch').write_bytes(b'forged')
        with self.assertRaises(IntegrityError):describe_source(source,anchor)

    def test_self_reported_verified_and_rehashed_empty_patch_do_not_pass(self):
        source,_=self.extracted();patch=source.parent/'SOURCE-DIFF.patch';patch.write_bytes(b'')
        anchor=self.rewrite_manifest(source,lambda value:value.update(review_patch_sha256=sha_file(patch),verified=True))
        with self.assertRaises(IntegrityError):describe_source(source,anchor)

    def test_rehashed_modified_original_commit_cannot_claim_same_commit_id(self):
        source,_=self.extracted();commit=source.parent/'SOURCE-BASE-COMMIT.bin';commit.write_bytes(commit.read_bytes()+b'forged')
        anchor=self.rewrite_manifest(source,lambda value:value.update(base_commit_object_sha256=sha_file(commit)))
        with self.assertRaises(IntegrityError):describe_source(source,anchor)

    def test_path_traversal_rejected(self):
        source,_=self.extracted()
        anchor=self.rewrite_manifest(source,lambda value:value['files'][0].update(path='../escape'))
        with self.assertRaises(IntegrityError):describe_source(source,anchor)
        self.assertFalse((source.parent/'escape').exists())

    def test_release_manifest_builds_from_verified_gitless_source(self):
        import release_manifest
        source,anchor=self.extracted();payload=self.work/'payload';payload.mkdir()
        (payload/'readme.txt').write_text('synthetic manifest test only')
        argv=['release_manifest.py','--source',str(source),'--payload',str(payload),
              '--platform','linux-x64','--trusted-manifest-sha256',anchor]
        with mock.patch('sys.argv',argv):release_manifest.main()
        result=json.loads((payload/'release-manifest.json').read_text())
        self.assertEqual(result['source_origin'],'externally-anchored-source-bundle')
        self.assertEqual(result['source_commit'],self.base)
        self.assertEqual(result['source_dirty'],None)
        self.assertTrue((payload/'build-source-manifest.json').is_file())


if __name__=='__main__':unittest.main()
