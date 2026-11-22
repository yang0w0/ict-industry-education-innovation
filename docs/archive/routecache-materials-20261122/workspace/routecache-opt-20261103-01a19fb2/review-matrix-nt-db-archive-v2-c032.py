"""Independent exact C32 NT archive review; read-only sources and no apply/load."""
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
PACKAGE=BASE/'owned-matrix-nt-db-archive-v2-c032'
WORK=PACKAGE/'c032'
SOURCE=BASE/'matrix-001/c032/nt/dependencies/qdrant-storage'
PLAN='25a887050c190cd88586682086cc4aab177e53b852e3de4ca3e736ec5a5cdd7c'
PAIR='2f32761d22fd8782a2f5bd7613d32395e47823eaf93d7bb177a0ec88894debf1'


def main():
    began=time.monotonic()
    assert not (WORK/'independent-review.json').exists() and not (WORK/'apply-state.json').exists()
    assert sha(WORK/'plan.json')==PLAN
    plan=json.loads((WORK/'plan.json').read_text('utf-8'))
    assert plan['scope']=='exact_closed_matrix_c032_nt_DB_only' and plan['source_roots']==[str(SOURCE)]
    assert len(plan['archives'])==85 and all(row['root_index']==0 for row in plan['archives'])
    spec=importlib.util.spec_from_file_location('_independent_c032_namespace',PACKAGE/'matrix_nt_db_archive_v2_c032.py')
    wrapper=importlib.util.module_from_spec(spec);spec.loader.exec_module(wrapper)
    owner=wrapper.d.existing(BASE,32);owner.exact_plan(BASE,plan);closure=owner.closure(BASE)
    assert owner.COUNTS==(85,) and owner.SCOPE==plan['scope']
    assert owner.work_path(BASE)==WORK and wrapper.d.CORE_SHA=='116a719262004eea126e7a12bb8167dd28c16a379765743767851fd7a0abee61'
    assert wrapper.d.sha(BASE/wrapper.V1)==wrapper.V1_SHA=='c40cdae50743d8d882bc7c59f213fcd56faa1057bf8b02321df00d8215f2ca98'
    old=BASE/'owned-matrix-nt-db-archive-v1/c032'
    old_paths=[old/'plan.json',old/'independent-review-rejected-001.json']
    retained={str(path):sha(path) for path in old_paths}
    assert retained[str(old/'plan.json')]=='3af21223521f183fc2333457fb057e7d60f9d2d3d0cbb60ab05ee5a6b5ab22c8'
    assert not (old/'apply-state.json').exists()
    assert sha(BASE/'matrix-001/c032-pair-independent-review-v1.json')==PAIR
    protected={name:sha(name) for name in plan['protected_sha256']}
    assert protected==plan['protected_sha256'] and protected[str(BASE/'matrix-001/c032-pair-independent-review-v1.json')]==PAIR
    mapping=json.loads((WORK/'restore-map.json').read_text('utf-8'))
    assert mapping=={'scope':plan['scope'],'directories':plan['directories'],'archives':plan['archives']}
    ledger_before=(BASE/'load-ledger.jsonl').read_bytes()
    ledger=validate_ledger(ledger_before,(WORK/'ledger-prefix.jsonl').read_bytes(),plan['prefix_sha256'])
    assert ledger['charged_seconds']==35762 and ledger['preserved_formal_hold_seconds']==14640
    current=[]
    for item in closure[0]['closed_producers']:
        producer=item['producer'];observation=original_process_state(producer['pid'],producer['create_time'])
        assert observation['state'] in ('original_exited','pid_absent_original_exited','pid_reused_original_exited')
        current.append({'producer':producer,'current':observation})
    assert len(current)==5
    total=0;before={}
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
    assert total==plan['source_logical_bytes']
    actual=set()
    for path in SOURCE.rglob('*'):
        reject_reparse(path)
        if path.is_file():actual.add(str(path))
    assert actual==set(before)
    for path in (BASE/'matrix-001/c032/nt').rglob('*'):
        if path.is_file() and SOURCE not in path.parents:assert str(path) in protected
    negatives=[]
    for name,edit in [('foreign_source_root',lambda x:x['source_roots'].append(str(BASE/'foreign'))),
                      ('foreign_archive',lambda x:x['archives'][0].update(archive=str(BASE/'unowned.gz'))),
                      ('parent_traversal',lambda x:x['archives'][0].update(member='../../protected'))]:
        bad=copy.deepcopy(plan);edit(bad)
        try:owner.exact_plan(BASE,bad)
        except (ValueError,RuntimeError,KeyError,TypeError):negatives.append(name)
        else:raise AssertionError('Invalid map accepted: '+name)
    assert (BASE/'load-ledger.jsonl').read_bytes()==ledger_before
    assert all(sha(name)==digest for name,digest in protected.items()) and all(sha(name)==digest for name,digest in retained.items())
    assert all(stat_identity(name)==identity for name,identity in before.items())
    result={'accepted':True,'scope':plan['scope'],'plan_sha256':PLAN,
        'script_sha256':sha(PACKAGE/'matrix_nt_db_archive_v2_c032.py'),
        'test_sha256':sha(PACKAGE/'test_matrix_nt_db_archive_v2_c032.py'),
        'restore_map_sha256':sha(WORK/'restore-map.json'),'source_freeze_sha256':sha(WORK/'source-freeze.json'),
        'review_script_sha256':sha(Path(__file__)),'exact_current_source_full_SHA_length_passed':85,
        'gzip_decoded_SHA_length_passed':85,'decoded_total_bytes':total,
        'source_allocated_bytes':plan['source_allocated_bytes'],'protected_nonDB_files':len(protected),
        'final_pair_review_sha256':PAIR,'retained_old_rejection_sha256':retained,
        'closure':closure,'independent_current_originals_closed':current,'ledger':ledger,
        'negative_cases':negatives,'original_bytes_unchanged':True,'apply_performed':False,
        'load_or_global_inventory_started':False,
        'reused_validation':'Pinned original c40c driver/116a core and completed Windows primitive fixtures; new wrapper only changes work namespace and narrows tier32. Three owner source/configuration checks reused.',
        'apply_constraint':'Only exact85 closed C32NT source files via independently accepted plan/script; fresh guarded full-source/archive/closure/protection and append-only ledger checks remain unchanged. Root --execute required; restore map retained.',
        'elapsed_seconds':time.monotonic()-began}
    (WORK/'independent-review.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'accepted':True,'review_sha256':sha(WORK/'independent-review.json'),'source_files':85,'protected_nonDB':len(protected),'elapsed_seconds':result['elapsed_seconds']}))


if __name__=='__main__':main()
