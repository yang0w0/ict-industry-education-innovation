"""Review exact4; live files are only opened and hashed, never replaced."""
import contextlib
import io
import json
import os
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch

WORK=Path(__file__).resolve().parent
BASE=WORK.parent
sys.path.insert(0,str(BASE))
import binary_dedup_002 as target
import test_binary_dedup_002 as owner

class Extra(owner.ExactFour):
    def test_exclusive_reader_blocks_predelete(self):
        self.prepare();self.admit()
        source=self.base/target.LINKS[0][0]
        with source.open('rb'):
            with self.assertRaises(OSError):target.apply(self.base,guard=self.guard)
        self.originals()
        self.assertFalse((target.work_path(self.base)/'apply-state.json').exists())

    def test_selected_process_refused_without_stop(self):
        selected=types.SimpleNamespace(info={'pid':987654321,'name':'fixture-selected.exe','exe':str(self.base/target.LINKS[0][0])})
        with patch.object(target.psutil,'process_iter',return_value=[selected]):
            with self.assertRaisesRegex(RuntimeError,'Selected binary is running'):self.prepare()
        self.originals()

    def test_unknown_canonical_alias_blocks_before_delete(self):
        self.prepare();self.admit()
        os.link(self.base/target.LINKS[0][1],self.base/'unknown-canonical-alias.exe')
        with self.assertRaisesRegex(RuntimeError,'Canonical identity/link count changed'):
            target.apply(self.base,guard=self.guard)
        self.originals()

    def test_advanced_ledger_blocks_apply_without_rollback(self):
        self.prepare();self.admit()
        ledger=self.base/'load-ledger.jsonl';ledger.write_bytes(b'new-legitimate-charge\n')
        with self.assertRaisesRegex(RuntimeError,'Protected provenance changed'):
            target.apply(self.base,guard=self.guard)
        self.assertEqual(ledger.read_bytes(),b'new-legitimate-charge\n')
        self.originals()
        self.assertFalse((target.work_path(self.base)/'apply-state.json').exists())

    def test_full_reserve_exact_early_boundary_denied(self):
        host={'available_memory_bytes':target.LIMITS['prestart_memory_floor_bytes']+1,
              'disk_free_bytes':target.LIMITS['disk_floor_bytes']+target.RESERVE+1}
        whole={'gate_bytes':target.LIMITS['aggregate_early_bytes']-target.RESERVE,'errors':[]}
        with patch.object(target.core,'resource_observation',return_value=host),patch.object(target.core,'inventory',return_value=whole):
            with self.assertRaisesRegex(RuntimeError,'aggregate preparation forecast denied'):
                target.core.Guard(self.base,reserve=target.RESERVE)
        self.originals()

def read(path):return json.loads(Path(path).read_text(encoding='utf-8'))
def save(path,value):
    with path.open('x',encoding='utf-8') as stream:json.dump(value,stream,ensure_ascii=False,indent=2);stream.write('\n')

def main():
    plan_path=WORK/'plan.json';mapping_path=WORK/'restore-map.json'
    assert target.sha(plan_path)=='77278cbab4c27a7461e10283cfbff18959b0001625773129ecdf283d06c0e810'
    assert target.sha(mapping_path)=='6ab08e64e6629d3a01a246e5eb4482c3947612686606e84cc65dc82c89641240'
    assert target.sha(BASE/'binary_dedup_002.py')=='ddf2c2d6192169e783db8abccc8ee6140d44da0812f18fd57394cf1c067440ff'
    plan=read(plan_path);mapping=read(mapping_path)
    target.exact_plan(BASE,plan);target.verify_immutable(plan)
    assert mapping['hardlinks']==plan['hardlinks'] and mapping['archives']==[]
    script_before={name:target.sha(BASE/name) for name in (*target.IMPLEMENTATIONS,'test_binary_dedup_002.py')}
    ledger_sha=target.sha(BASE/'load-ledger.jsonl');charged=target.core.bench.charged()
    assert charged==30612
    assert script_before['owned_build_storage.py']=='77d888189131657637153609ae59ce4a921951c4cf7e82a9d324fe8ffc32c6f8'
    assert target.sha(BASE/'owned-build-storage-001/independent-review.json')=='81c8b1495a30705f0e6c4b81134466c0d852ac26936f44aa49a7a2f80780d64f'

    output=io.StringIO()
    suite=unittest.TestSuite([unittest.defaultTestLoader.loadTestsFromTestCase(owner.ExactFour),
        unittest.TestSuite(Extra(name) for name in (
          'test_exclusive_reader_blocks_predelete','test_selected_process_refused_without_stop',
          'test_unknown_canonical_alias_blocks_before_delete','test_advanced_ledger_blocks_apply_without_rollback',
          'test_full_reserve_exact_early_boundary_denied'))])
    with contextlib.redirect_stdout(output),contextlib.redirect_stderr(output):
        tested=unittest.TextTestRunner(stream=output,verbosity=2).run(suite)
    log=WORK/'independent-fixtures.log'
    with log.open('x',encoding='utf-8') as stream:stream.write(output.getvalue())

    # Real global preparation reserve is charged before any hypothetical saving.
    guard=target.core.Guard(BASE,reserve=target.RESERVE)
    witness=target.process_witness([row[key] for row in plan['hardlinks'] for key in ('source','canonical')])
    live=[]
    for row in plan['hardlinks']:
        with target.LockedFile(row['source'],delete=True) as held:
            target.core.verify_source(row,held,guard)
        with target.core.canonical_locked(row,{'completed':[]},guard) as held:
            assert target.stream_sha(held.stream,guard)==(row['source_sha256'],row['source_bytes'])
        allocated,links=target.allocated_file_bytes(Path(row['source']))
        assert allocated==row['allocated_bytes'] and links==1
        for key,path_key in (('source_receipt','source'),('canonical_receipt','canonical')):
            binding=row[key];assert target.sha(binding['path'])==binding['sha256']
            item=read(binding['path'])['binary']
            assert Path(item['path']).resolve()==Path(row[path_key]).resolve()
            assert item['sha256']==row['source_sha256'] and item.get('bytes',row['source_bytes'])==row['source_bytes']
        live.append({'source':row['source'],'canonical':row['canonical'],
                     'source_stat':target.stat_identity(row['source']),
                     'canonical_stat':target.stat_identity(row['canonical']),
                     'sha256':row['source_sha256'],'bytes':row['source_bytes'],'allocated_bytes':allocated})
    target.verify_immutable(plan)
    assert all(target.stat_identity(row['source'])==row['source_stat_before'] for row in plan['hardlinks'])
    assert script_before=={name:target.sha(BASE/name) for name in script_before}
    assert ledger_sha==target.sha(BASE/'load-ledger.jsonl') and target.core.bench.charged()==charged
    assert not (WORK/'apply-state.json').exists()
    forecast_path=WORK/'next-pair-forecast.json';forecast=read(forecast_path)
    assert target.sha(forecast_path)=='1b5793e0cfcf95d9a4ec765f09f3f91adc81610aa97b068095a7de0905028106'
    assert not forecast['stock_before']['errors']
    projection=forecast['stock_before']['gate_bytes']-plan['projected_allocated_saving_bytes']+target.METADATA_CAP+2*384*1024**2
    assert projection==forecast['projected_global_gate_after_dedup_and_pair']<target.LIMITS['aggregate_early_bytes']
    assert target.RESERVE==(8+112+64)*1024**2
    accepted=tested.wasSuccessful() and tested.testsRun==12 and not tested.skipped
    review={'schema':'independent_exact4_owned_binary_review_v2','at_utc':target.utc(),'accepted':accepted,
       'scope':target.SCOPE,'plan_sha256':target.sha(plan_path),'script_sha256':target.sha(BASE/'binary_dedup_002.py'),
       'restore_map_sha256':target.sha(mapping_path),'implementation_sha256':script_before,
       'prior_safe_helper_review':{'path':str(BASE/'owned-build-storage-001/independent-review.json'),
          'sha256':'81c8b1495a30705f0e6c4b81134466c0d852ac26936f44aa49a7a2f80780d64f',
          'scope':'Unchanged77d888 helper canonical lock/source identity/hash/single-link DeletePending+postmark anti-alias and pending cleanup semantics only; old whitelist not edited'},
       'fixtures':{'tests':tested.testsRun,'failures':len(tested.failures),'errors':len(tested.errors),'skips':len(tested.skipped),
          'log':str(log),'sha256':target.sha(log),'actual_windows_handle_operations':True},
       'live_files_readonly_verified':live,'live_process_witness':witness,
       'real_preparation_resource_guard':{'reserve_bytes':target.RESERVE,'observations':guard.observations,
          'saving_prespent':False},
       'next_pair_forecast':{'path':str(forecast_path),'sha256':target.sha(forecast_path),
          'logical_saving_projection':plan['projected_logical_saving_bytes'],
          'allocated_saving_projection':plan['projected_allocated_saving_bytes'],
          'pair_future_bytes':2*384*1024**2,'metadata_future_bytes':target.METADATA_CAP,
          'projected_gate_bytes':projection,'headroom_bytes':target.LIMITS['aggregate_early_bytes']-projection,
          'not_actual_reclaimed_or_load_admission':True},
       'protected_and_ledger_unchanged':True,'charged_seconds_before_after':charged,
       'formal_hold_seconds':14640,'formal_completed':0,
       'boundaries':['Exactly four literal source paths; two immutable canonical targets remain; no unique binary, old20, raw, source, logs, budget or limit edits',
          'Full receipt-bound bytes/SHA, same-volume distinct FileIds and nlink1 verified on live sources using exclusive READ+DELETE handles without setting deletion',
          'No selected executable observed running; one system executable path unavailable is reported, and actual source exclusive handle gate is the final safety barrier',
          'Durable mapping and fsynced pending journal precede actual deletion; operation as a whole is not atomic; interruption path restored from immutable canonical',
          'Late source hardlink after initial check is detected after delete marking and deletion is canceled; canonical unknown aliases also reject',
          'Real fixture inventory deduplicates FileId and observes exact four-allocation saving; live saving remains a projection until root applies and measures'],
       'apply_performed_by_reviewer':False,'root_new_authorization_required_before_execute':True,
       'after_apply_requirements':['Fresh global inventory with FileId/allocated accounting and actual net physical saving',
          'Full real post-apply bytes/path/canonical/protected provenance and source16 rebind checks',
          'Fresh768MiB pair forecast/admission including all new metadata/audit112+finish64; current rejection is not bypassed by projected savings']}
    path=WORK/'independent-review.json';save(path,review)
    if accepted:target.reviewed_plan(BASE,path)
    print(json.dumps({'accepted':accepted,'tests':tested.testsRun,'failures':len(tested.failures),'errors':len(tested.errors),
       'path':str(path),'sha256':target.sha(path),'live_apply_performed':False},ensure_ascii=False))

if __name__=='__main__':main()
