"""Independent exact-scope and fake-consumer tests; never mutate real targets."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from contextlib import contextmanager
import copy
import importlib.util
import json
import sys
import tempfile

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
TASK=HERE.parent
SCRIPT=TASK/'prepare/owned-storage/apply.py'
spec=importlib.util.spec_from_file_location('owned_storage_independent_fixture',SCRIPT)
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)


def main():
    import bench
    source_sha=m.sha(SCRIPT);ledger=m.BASE/'load-ledger.jsonl';ledger_sha=m.sha(ledger)
    proposal=m.read(m.PROPOSAL)
    auth={'scope':m.SCOPE,'root_admitted':True,'task_owned_reversible_only':True,'reserve_bytes':m.RESERVE,
          'script_sha256':source_sha,'proposal_sha256':m.sha(m.PROPOSAL),'charged_before':56262,
          'authorized_hardlink_targets':[r['target']['path'] for r in proposal['dedup_candidates']],
          'authorized_compression_targets':[r['path'] for r in proposal['qdrant_compression_readonly_candidates']],
          'inventory_roots_sha256':m.sha(m.DESCRIPTOR),'closed_owner_proof_sha256':m.sha(m.OWNER_PROOF),
          'canonical_closure_proof_sha256':m.sha(m.CANONICAL_PROOF)}
    assert tuple(map(len,m.validate(proposal,auth)))==(8,23)
    negatives=[]
    tests=[
      ('old_authorization_not_reused',None,lambda a:a.update(scope='old29',explicit_user_approved=True)),
      ('root_admission_false',None,lambda a:a.update(root_admitted=False)),
      ('wrong_script',None,lambda a:a.update(script_sha256='0'*64)),
      ('wrong_proposal',None,lambda a:a.update(proposal_sha256='0'*64)),
      ('wrong13root_descriptor',None,lambda a:a.update(inventory_roots_sha256='0'*64)),
      ('wrong_closed_proof',None,lambda a:a.update(closed_owner_proof_sha256='0'*64)),
      ('wrong_canonical_closed_proof',None,lambda a:a.update(canonical_closure_proof_sha256='0'*64)),
      ('reserve_not178MiB',None,lambda a:a.update(reserve_bytes=m.RESERVE-1)),
      ('missing_hardlink_target',lambda p:p['dedup_candidates'].pop(),None),
      ('duplicate_hardlink_target',lambda p:p['dedup_candidates'].__setitem__(1,copy.deepcopy(p['dedup_candidates'][0])),None),
      ('historical_target_forbidden',lambda p:p['dedup_candidates'][0]['target'].update(path=str(m.BASE/'old/dataset.dat')),None),
      ('canonical_not_exact',lambda p:p['dedup_candidates'][0]['canonical'].update(path=str(m.BASE/'old/canonical.dat')),None),
      ('hardlink_target_already_shared',lambda p:p['dedup_candidates'][0]['target'].update(links=2),None),
      ('hardlink_bytes_not_equal',lambda p:p['dedup_candidates'][0]['target'].update(sha256='0'*64),None),
      ('different_volume',lambda p:p['dedup_candidates'][0]['target']['physical_id'].__setitem__(0,0),None),
      ('compression_outside_failed_store',lambda p:p['qdrant_compression_readonly_candidates'][0].update(path=str(m.BASE/'old/page.dat')),None),
      ('compression_hardlink_forbidden',lambda p:p['qdrant_compression_readonly_candidates'][0].update(links=2),None),
      ('compression_reparse_forbidden',lambda p:p['qdrant_compression_readonly_candidates'][0].update(file_attributes=0x400),None),
      ('already_compressed_forbidden',lambda p:p['qdrant_compression_readonly_candidates'][0].update(file_attributes=0x800),None),
      ('compression_not_selected_exactly',None,lambda a:a['authorized_compression_targets'].append(str(m.BASE/'old/extra.dat'))),
      ('compression_duplicate_selection',None,lambda a:a['authorized_compression_targets'].append(a['authorized_compression_targets'][0])),
    ]
    for name,pm,am in tests:
        p=copy.deepcopy(proposal);a=copy.deepcopy(auth)
        if pm:pm(p)
        if am:am(a)
        try:m.validate(p,a)
        except (RuntimeError,KeyError):negatives.append(name)
        else:raise AssertionError('Bad exact-scope authorization accepted: '+name)
    primitive=m.load_primitive()
    observations=m.closure(primitive)
    protected=m.protected_bytes();assert m.unchanged(protected)
    compression_rows={r['path']:r for r in proposal['qdrant_compression_readonly_candidates']}
    row=next(iter(compression_rows.values()));states={};fsctl=[]
    class FakeCompressionHandle:
        def __init__(self,path,primitive):self.path=str(path);self.row=compression_rows[self.path]
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def snapshot(self):
            mode=states.get(self.path,0)
            return {**self.row,'compression_format':mode,'allocated_bytes':self.row['allocated_bytes']-(4096 if mode else 0)}
        def set_format(self,mode):fsctl.append((self.path,mode));states[self.path]=mode
    durable=[]
    result=m.compress_one(row,primitive,durable.append,opened=FakeCompressionHandle)
    assert result['after']['compression_format']==2 and result['after']['sha256']==row['sha256']
    assert [r['phase'] for r in durable]==['compression_before_fsctl','compression_verified']
    assert durable[0]['restore_format']==0 and result['allocated_reclaimed_bytes']==4096
    states.clear();durable.clear();fsctl.clear()
    bad=copy.deepcopy(row);bad['sha256']='0'*64
    try:m.compress_one(bad,primitive,durable.append,opened=FakeCompressionHandle)
    except RuntimeError:pass
    else:raise AssertionError('Compression mismatch reached FSCTL')
    assert not fsctl and not durable
    class FailingFSCTL(FakeCompressionHandle):
        def set_format(self,mode):raise OSError('fixture FSCTL failure')
    try:m.compress_one(row,primitive,durable.append,opened=FailingFSCTL)
    except OSError:pass
    else:raise AssertionError('FSCTL failure swallowed')
    assert durable[-1]['phase']=='compression_before_fsctl' and durable[-1]['restore_format']==0
    states.clear();durable.clear()
    all_rows={r[k]['path']:r[k] for r in proposal['dedup_candidates'] for k in ('target','canonical')}
    class FakeFile:
        def __init__(self,path,delete=False):assert delete is True;self.path=str(path)
        def __enter__(self):return self
        def __exit__(self,*args):pass
    fake_replacements=[]
    def replace(canonical,source,target,pending,count,durable):
        assert canonical.path==source['path'] and pending.parent==Path(target['path']).parent
        durable({'phase':'pending_verified_before_atomic_replace','target':target['path'],'pending':str(pending),
                 'old_physical_id':target['physical_id'],'new_physical_id':source['physical_id']})
        fake_replacements.append(target['path'])
        return {'target':target['path'],'canonical':source['path'],'sha256':source['sha256'],
                'new_physical_id':source['physical_id'],'canonical_links':count+1}
    fake=SimpleNamespace(CanonicalHandle=FakeFile,old=SimpleNamespace(LockedFile=FakeFile),
        identity_from_handle=lambda h:{'links':all_rows[h.path]['links']},verify_handle=lambda *a:None,replace_one=replace)
    @contextmanager
    def fake_dispatch(scope):assert scope==m.SCOPE;yield
    actual_compress=m.compress_one
    stock={'logical_bytes':20*1024**3,'allocated_bytes':20*1024**3,'gate_bytes':20*1024**3,'errors':[]}
    host={'available_memory_bytes':20*1024**3,'disk_free_bytes':100*1024**3}
    with tempfile.TemporaryDirectory(prefix='owned-storage-fake-only-',dir=HERE) as directory:
        temporary=Path(directory);assert temporary.resolve().is_relative_to(HERE.resolve())
        permit=temporary/'permit.json';permit.write_text(json.dumps(auth),'utf-8');journal=temporary/'journal.json'
        with patch.object(m,'JOURNAL',journal),patch.object(m,'load_primitive',lambda:fake),\
             patch.object(m.storage,'inventory',lambda roots:stock),patch.object(m,'guard',lambda:host),\
             patch.object(m,'closure',lambda p:observations),patch.object(m,'protected_bytes',lambda:protected),\
             patch.object(m,'unchanged',lambda p:True),patch.object(m,'CompressionHandle',FakeCompressionHandle),\
             patch.object(m,'compress_one',lambda row,prim,save:actual_compress(row,prim,save,opened=FakeCompressionHandle)),\
             patch.object(bench,'dispatch_guard',fake_dispatch),patch.object(bench,'charged',lambda:56262):
            m.execute(permit)
            saved=json.loads(journal.read_text('utf-8'))
            assert len(saved['completed_hardlinks'])==8 and len(saved['completed_compressions'])==23
            assert saved['state']=='complete_task_owned_reversible_recovery' and saved['charged_seconds']==0
            assert saved['failed_O1_stays_failed'] and saved['protected_unchanged']
            assert len(saved['protected_sha256'])==len(protected)
            assert all('original_target_metadata' in r for r in saved['completed_hardlinks'])
            assert all(r['before']['compression_format']==0 and r['after']['compression_format']==2 for r in saved['completed_compressions'])
            # A new independently scoped fake action must still reject the
            # storage budget before any replacement or compression callback.
            denied=temporary/'denied-journal.json';prior=len(fake_replacements)
            with patch.object(m,'JOURNAL',denied),patch.object(m.storage,'inventory',lambda roots:{**stock,'gate_bytes':24*1024**3-m.RESERVE}):
                try:m.execute(permit)
                except RuntimeError as error:assert '178MiB' in str(error)
                else:raise AssertionError('Storage178MiB independent gate failed open')
            assert not denied.exists() and len(fake_replacements)==prior
    assert m.sha(ledger)==ledger_sha and m.sha(SCRIPT)==source_sha and m.unchanged(protected)
    result={'schema':'independent_current_owned_storage_review_v1','passed':True,'script_sha256':source_sha,
      'real_mutations':0,'real_FSCTL_calls':0,'real_hardlink_replacements':0,'fake_exact_hardlinks':8,'fake_exact_compressions':23,
      'negative_authorization_cases':negatives,'compression_identity_before_FSCTL_failure_and_restore_records_PASS':True,
      'actual_full_execute_consumer_with_fake_operations_and_178MiB_rejection_PASS':True,
      'atomic_primitive_reused_sha256':m.PRIMITIVE_SHA,'atomic_primitive_retested_on_real_targets':False,
      'actual_current_PID_create_closure_observations':len(observations),'actual_protected_SHA_paths':len(protected),
      'original_target_inode_cannot_be_restored':True,'compression_allocation_or_extent_identity_not_promised':True,
      'bytes_paths_SHA_preserved_for_all589_current_protected_files':True,'ledger_unchanged':True,
      'limitation':'Fake mutation fixture checks consumers/journaling/gates. Real compression savings unknown until separately root-admitted action; not a native578MiB admission.'}
    output=HERE/'owned-storage-review.json'
    if output.exists():raise FileExistsError('Preserve prior independent review')
    output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n','utf-8');print(json.dumps(result))


if __name__=='__main__':main()
