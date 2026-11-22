"""Minimal independent exact-three closed-DB archive review. Never applies or starts load."""
import copy
import gzip
import importlib.util
import json
from pathlib import Path
import stat
import time
from archive_replace import LockedFile, original_process_state, reject_reparse, sha, stat_identity
from probe_db_archive_001_revision2 import validate_ledger
from review_matrix_db_archive_002 import digest_stream

BASE=Path(__file__).resolve().parent
WORK=BASE/'owned-phase-log-probe-db-archive-001'
PLAN_SHA='f0d3f7c2606191ce383cc6c3c04d39b896b11bc85de8366e74f9f13476aad9e4'
MAP_SHA='b289d00266fe5f84c4d8d21a69ee1598bed1fc7bd904b3a38637b6ee1e4b40c2'
SCRIPT_SHA='bd7a1ac66929f2e7d02d8162e1b9fc704caeb46c625dbac7f4b77ed57355e25e'
PROBES=('phase-log-functional-001','phase-log-functional-002','native-end-pilot-001')
STATES=('c002/nt','c002/nt','nc')
BATCHES=('phase-log-gateway-8','phase-log-gateway-8','acquire-control-2ms')
ROOTS=tuple(BASE/probe/state/'dependencies/qdrant-storage' for probe,state in zip(PROBES,STATES))


def main():
    began=time.monotonic()
    assert not (WORK/'independent-review.json').exists() and not (WORK/'apply-state.json').exists()
    assert sha(WORK/'plan.json')==PLAN_SHA and sha(WORK/'restore-map.json')==MAP_SHA
    assert sha(WORK/'phase_probe_db_archive_001.py')==SCRIPT_SHA
    plan=json.loads((WORK/'plan.json').read_text('utf-8'))
    assert plan['scope']=='exact_three_owned_closed_functional_probe_DB_only'
    assert plan['source_roots']==[str(p) for p in ROOTS]
    assert len(plan['archives'])==244 and [sum(r['root_index']==i for r in plan['archives']) for i in range(3)]==[76,84,84]
    assert plan['source_allocated_bytes']==265093192
    spec=importlib.util.spec_from_file_location('_independent_three_probe_archive',WORK/'phase_probe_db_archive_001.py')
    owner=importlib.util.module_from_spec(spec);spec.loader.exec_module(owner)
    owner.exact_plan(BASE,plan);owner.load_plan(BASE);owner.closure(BASE)
    closure=[]
    for index,(probe,state,batch,source) in enumerate(zip(PROBES,STATES,BATCHES,ROOTS)):
        checkpoint=json.loads((BASE/probe/'checkpoint.json').read_text('utf-8'))
        window=json.loads((BASE/probe/'batches'/batch/'window.json').read_text('utf-8'))
        expected=('complete',1) if index==1 else ('incomplete',0)
        assert (checkpoint['state'],checkpoint['completed_windows'])==expected and checkpoint['expected_windows']==1
        assert checkpoint['score_eligible'] is False
        assert window['state']==('failed' if index==0 else 'complete') and window['arm']=='l3'
        if index!=1:assert checkpoint['failure']
        life=BASE/probe/state/'lifecycle.jsonl'
        events=[json.loads(line) for line in life.read_text('utf-8').splitlines()]
        starts=[r for r in events if r.get('event')=='PROCESS_STARTED']
        assert len(starts)==5 and {r['name'] for r in starts}=={'qdrant','embedding','reranker','mock','gateway'}
        assert events[-1]['event']=='STACK_CLOSED' and all(r['state']=='exited' and r['stopped'] is True for r in events[-1]['process_states'])
        current=[]
        for r in starts:
            observation=original_process_state(r['pid'],r['create_time'])
            assert observation['state'] in ('original_exited','pid_absent_original_exited','pid_reused_original_exited')
            current.append({'name':r['name'],'pid':r['pid'],'create_time':r['create_time'],'current':observation})
        closure.append({'probe':probe,'source_root':str(source),'checkpoint_state_preserved':expected[0],
            'completed_windows_preserved':expected[1],'window_state_preserved':window['state'],'closed_producers':current})
    mapping=json.loads((WORK/'restore-map.json').read_text('utf-8'))
    assert mapping=={'scope':plan['scope'],'directories':plan['directories'],'archives':plan['archives']}
    ledger_before=(BASE/'load-ledger.jsonl').read_bytes();prefix=(WORK/'ledger-prefix.jsonl').read_bytes()
    ledger=validate_ledger(ledger_before,prefix,plan['prefix_sha256'])
    assert ledger['charged_seconds']==34762 and ledger['preserved_formal_hold_seconds']==14640
    protected={name:sha(name) for name in plan['protected_sha256']}
    assert protected==plan['protected_sha256'] and len(protected)==492
    assert all(str(BASE/name) in protected for name in ('phase-log-common-source-plan-v1.json','phase-log-common-source-plan-v2.json'))
    for probe,state,root in zip(PROBES,STATES,ROOTS):
        for path in (BASE/probe).rglob('*'):
            if path.is_file() and root not in path.parents:assert str(path) in protected
    decoded_total=archive_bytes=0;before={}
    for i,row in enumerate(plan['archives']):
        source,archive=Path(row['source']),Path(row['archive'])
        assert source.is_absolute() and ROOTS[row['root_index']] in source.parents
        assert archive==WORK/'archives'/f'{i:03d}.gz'
        reject_reparse(source);reject_reparse(archive)
        assert stat.S_ISREG(source.lstat().st_mode) and stat.S_ISREG(archive.lstat().st_mode)
        identity=stat_identity(source);assert identity==row['source_stat_before'] and identity['links']==1
        before[str(source)]=identity
        with LockedFile(source) as held:assert digest_stream(held.stream,row['source_bytes'])==(row['source_sha256'],row['source_bytes'])
        assert sha(archive)==row['archive_sha256'] and archive.stat().st_size==row['archive_bytes']
        with gzip.open(archive,'rb') as stream:assert digest_stream(stream,row['source_bytes'])==(row['source_sha256'],row['source_bytes'])
        decoded_total+=row['source_bytes'];archive_bytes+=row['archive_bytes']
    assert decoded_total==plan['source_logical_bytes']
    for i,root in enumerate(ROOTS):
        actual=set()
        for path in root.rglob('*'):
            reject_reparse(path)
            if path.is_file():actual.add(str(path))
        assert actual=={r['source'] for r in plan['archives'] if r['root_index']==i}
    negatives=[]
    def negative(name,edit):
        bad=copy.deepcopy(plan);edit(bad)
        try:owner.exact_plan(BASE,bad)
        except (ValueError,RuntimeError,TypeError,KeyError):negatives.append(name)
        else:raise AssertionError('Invalid plan accepted: '+name)
    negative('third_root_missing',lambda x:x['source_roots'].pop())
    negative('root_index_three',lambda x:x['archives'][-1].update(root_index=3))
    negative('foreign_archive',lambda x:x['archives'][-1].update(archive=str(BASE/'unowned.gz')))
    negative('traversal',lambda x:x['archives'][-1].update(member='../../protected'))
    assert (BASE/'load-ledger.jsonl').read_bytes()==ledger_before
    assert all(sha(name)==digest for name,digest in protected.items())
    assert all(stat_identity(name)==identity for name,identity in before.items())
    assert sha(WORK/'plan.json')==PLAN_SHA and sha(WORK/'restore-map.json')==MAP_SHA
    receipt={'accepted':True,'scope':plan['scope'],'plan_sha256':PLAN_SHA,'script_sha256':SCRIPT_SHA,
        'test_sha256':sha(WORK/'test_phase_probe_db_archive_001.py'),'restore_map_sha256':MAP_SHA,
        'source_freeze_sha256':sha(WORK/'source-freeze.json'),'review_script_sha256':sha(Path(__file__)),
        'current_exclusive_source_full_SHA_length_passed':244,'gzip_decoded_full_SHA_length_passed':244,
        'root_counts':[76,84,84],'source_allocated_bytes':plan['source_allocated_bytes'],
        'decoded_total_bytes':decoded_total,'archive_logical_bytes':archive_bytes,
        'protected_nonDB_and_source_paths':492,'closure':closure,'ledger':ledger,'negative_cases':negatives,
        'reused_windows_core':'Pinned prior fe519d archive implementation; owner nine Windows fixtures reused. No redundant compression/restore fixture.',
        'apply_constraints':'Root explicit apply --execute requires this exact scope/plan/script acceptance; fresh guarded source/tree/gzip/closure checks and exclusive append-only ledger lock; per-source pending journal and exact restore map retained.',
        'original_failures_preserved':True,'acceptance_states_promoted':False,'originals_retained':True,
        'apply_performed':False,'load_or_service_started':False,'global_inventory_run':False,
        'remaining':'Root must apply and re-inventory actual reclaimed bytes before new C16 admission. Archive metadata and review consume part of reclaim.',
        'elapsed_seconds':time.monotonic()-began}
    (WORK/'independent-review.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'accepted':True,'review_sha256':sha(WORK/'independent-review.json'),'files':244,'closed_producers':15,'protected':492,'elapsed_seconds':receipt['elapsed_seconds']}))


if __name__=='__main__':main()
