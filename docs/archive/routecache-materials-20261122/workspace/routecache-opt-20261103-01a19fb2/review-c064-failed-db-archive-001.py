"""Read-only exact failed-C64 database archive review. No apply or resource inventory."""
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
WORK=BASE/'owned-matrix-c064-failed-db-archive-001'
SOURCE=BASE/'matrix-001/c064/nt/dependencies/qdrant-storage'
PLAN='21dad749e39527504277d6e2f0bbabb685b69e89eb528e8134adbdd4f105a154'
MAP='3291bd8556578e84cc76ee9a5ba011e591b8e58dcd6531563e324962ca8b079a'


def main():
    started=time.monotonic();assert not (WORK/'independent-review.json').exists() and not (WORK/'apply-state.json').exists()
    assert sha(WORK/'plan.json')==PLAN and sha(WORK/'restore-map.json')==MAP
    spec=importlib.util.spec_from_file_location('_independent_failed_c064_db',WORK/'matrix_c064_failed_db_archive_001.py')
    owner=importlib.util.module_from_spec(spec);spec.loader.exec_module(owner)
    plan,prefix=owner.load_plan(BASE);owner.exact_plan(BASE,plan);closure=owner.closure(BASE)
    assert plan['scope']=='exact_owned_closed_failed_c064_nt_DB_only' and plan['source_roots']==[str(SOURCE)]
    assert len(plan['archives'])==76 and plan['source_allocated_bytes']==88357376
    assert all(r['root_index']==0 for r in plan['archives'])
    assert owner.CORE_SHA=='116a719262004eea126e7a12bb8167dd28c16a379765743767851fd7a0abee61'
    ledger_before=(BASE/'load-ledger.jsonl').read_bytes();ledger=validate_ledger(ledger_before,prefix,plan['prefix_sha256'])
    assert ledger['charged_seconds']==36262 and ledger['preserved_formal_hold_seconds']==14640
    protected={p:sha(p) for p in plan['protected_sha256']};assert protected==plan['protected_sha256'] and len(protected)==293
    report=BASE/'matrix-001/c064-resource-stop-independent-v1.json'
    assert protected[str(report)]=='b0e411eb6859bb9da91cfa7e68ff65e7f980f95bc880186ded8b2d065eadbb39'
    checkpoint=json.loads((BASE/'matrix-001/checkpoint-c064-v4.json').read_text('utf-8'))
    window=json.loads((BASE/'matrix-001/batches/c064-gateway/window.json').read_text('utf-8'))
    assert (checkpoint['state'],checkpoint['completed_windows'],checkpoint['expected_windows'])==('incomplete',1,2)
    assert window['state']=='failed' and window['failure']=="RuntimeError('inherited_live_memory_floor_plus_next_action_reserve')"
    native=closure[0]['native_client_closure']['actual_resource_observed_native_identities']
    assert len(native)==27 and len(closure[0]['closed_producers'])==5
    current=[]
    for p in [*(item['producer'] for item in closure[0]['closed_producers']),*native]:
        value=original_process_state(p['pid'],p['create_time'])
        assert value['state'] in ('original_exited','pid_absent_original_exited','pid_reused_original_exited')
        current.append({'pid':p['pid'],'create_time':p['create_time'],'current':value})
    mapping=json.loads((WORK/'restore-map.json').read_text('utf-8'))
    assert mapping=={'scope':plan['scope'],'directories':plan['directories'],'archives':plan['archives']}
    before={};total=0
    for i,row in enumerate(plan['archives']):
        source,archive=Path(row['source']),Path(row['archive'])
        assert SOURCE in source.parents and archive==WORK/'archives'/f'{i:03d}.gz'
        reject_reparse(source);reject_reparse(archive)
        assert stat.S_ISREG(source.lstat().st_mode) and stat.S_ISREG(archive.lstat().st_mode)
        identity=stat_identity(source);assert identity==row['source_stat_before'] and identity['links']==1
        before[str(source)]=identity
        with LockedFile(source) as held:assert digest_stream(held.stream,row['source_bytes'])==(row['source_sha256'],row['source_bytes'])
        assert sha(archive)==row['archive_sha256'] and archive.stat().st_size==row['archive_bytes']
        with gzip.open(archive,'rb') as stream:assert digest_stream(stream,row['source_bytes'])==(row['source_sha256'],row['source_bytes'])
        total+=row['source_bytes']
    assert total==plan['source_logical_bytes'] and {str(p) for p in SOURCE.rglob('*') if p.is_file()}==set(before)
    for folder in (BASE/'matrix-001/batches/c064-direct',BASE/'matrix-001/batches/c064-gateway'):
        for p in folder.rglob('*'):
            if p.is_file():assert str(p) in protected
    assert all(sha(name)==digest for name,digest in protected.items()) and all(stat_identity(name)==value for name,value in before.items())
    assert (BASE/'load-ledger.jsonl').read_bytes()==ledger_before
    result={'accepted':True,'scope':plan['scope'],'plan_sha256':PLAN,'restore_map_sha256':MAP,
        'script_sha256':sha(WORK/'matrix_c064_failed_db_archive_001.py'),'test_sha256':sha(WORK/'test_matrix_c064_failed_db_archive_001.py'),
        'source_freeze_sha256':sha(WORK/'source-freeze.json'),'review_script_sha256':sha(Path(__file__)),
        'exact_source_full_SHA_length_passed':76,'gzip_full_decoded_SHA_length_passed':76,'decoded_total_bytes':total,
        'protected_nonDB_files':293,'resource_stop_review_sha256':protected[str(report)],'closure':closure,
        'independent_current_original_processes_closed':current,'ledger':ledger,
        'original_state_preserved':'incomplete1/2; O failed by original memory floor; D complete; no request/performance/semantic-drain acceptance promoted',
        'native_population_note':'27 actual resource default-role identities include root/helpers; they are not27 workers. Capture controller excluded from shutdown.',
        'apply_constraint':'Exact76 NT members only; immutable map/source stats/SHA/gzip and closed-producer/native/ledger/protected checks remain in pinned core before guarded root --execute. Restore remains exact-path and lossless.',
        'reused_validation':'Prior reviewed116a core and three completed owner Windows fixtures reused; no duplicate compression or fixture.',
        'all_originals_retained':True,'apply_or_load_or_global_inventory_performed':False,'elapsed_seconds':time.monotonic()-started}
    (WORK/'independent-review.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'accepted':True,'review_sha256':sha(WORK/'independent-review.json'),'source_files':76,'elapsed_seconds':result['elapsed_seconds']}))


if __name__=='__main__':main()
