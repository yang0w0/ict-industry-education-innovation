"""Read-only exact C16 NT archive acceptance; same core checks as the accepted C4 plan."""
import gzip
import hashlib
import importlib.util
import json
from pathlib import Path
from archive_replace import LockedFile, reject_reparse, sha, stat_identity
from probe_db_archive_001_revision2 import validate_ledger
from storage_inventory import allocated_file_bytes, utc

BASE=Path(__file__).resolve().parent
WORK=BASE/'owned-matrix-nt-db-archive-v1/c016'
PLAN_SHA='ff4ab52c25658954eca9f4be15de92e936217f379be803c7726a60377b1bb620'


def digest(stream,limit):
    h=hashlib.sha256();n=0
    while chunk:=stream.read(1024**2):
        n+=len(chunk)
        if n>limit:raise RuntimeError('Source/archive exceeds exact decoded size')
        h.update(chunk)
    return h.hexdigest(),n


def main():
    path=BASE/'owned-matrix-nt-db-archive-v1/matrix_nt_db_archive_v1.py'
    spec=importlib.util.spec_from_file_location('_independent_c016_NT_archive',path)
    driver=importlib.util.module_from_spec(spec);spec.loader.exec_module(driver)
    assert sha(WORK/'plan.json')==PLAN_SHA
    prepared=driver.read(WORK/'preparation-state.json')
    assert prepared['state']=='prepared_no_originals_removed'
    plan=driver.read(WORK/'plan.json');module=driver.configured(BASE,16,len(plan['archives']))
    plan,prefix=module.load_plan(BASE)
    expected=driver.source_root(BASE,16)
    assert plan['scope']==driver.scope(16) and plan['source_roots']==[str(expected)]
    assert not (WORK/'apply-state.json').exists()
    closure=module.closure(BASE);module.old.verify_tree(plan)
    ledger_before=(BASE/'load-ledger.jsonl').read_bytes()
    ledger=validate_ledger(ledger_before,prefix,plan['prefix_sha256'])
    assert ledger['charged_seconds']==35262 and ledger['preserved_formal_hold_seconds']==14640
    count=total=allocated=0;source_states={}
    for row in plan['archives']:
        source,archive=Path(row['source']),Path(row['archive'])
        reject_reparse(source);reject_reparse(archive)
        assert source.is_absolute() and source.is_relative_to(expected)
        assert archive.is_absolute() and archive.parent==WORK/'archives'
        before=stat_identity(source);assert before==row['source_stat_before'] and before['links']==1
        with LockedFile(source) as held:assert digest(held.stream,row['source_bytes'])==(row['source_sha256'],row['source_bytes'])
        assert sha(archive)==row['archive_sha256'] and archive.stat().st_size==row['archive_bytes']
        with gzip.open(archive,'rb') as stream:assert digest(stream,row['source_bytes'])==(row['source_sha256'],row['source_bytes'])
        source_states[str(source)]=before;count+=1;total+=row['source_bytes'];allocated+=allocated_file_bytes(archive)[0]
    module.verify_protected(plan);module.old.verify_tree(plan)
    assert all(stat_identity(name)==state for name,state in source_states.items())
    assert (BASE/'load-ledger.jsonl').read_bytes()==ledger_before and sha(WORK/'plan.json')==PLAN_SHA
    receipt={'schema':'closed_matrix_NT_DB_archive_independent_review_v1','accepted':True,'at_utc':utc(),
        'scope':driver.scope(16),'plan_sha256':PLAN_SHA,'script_sha256':sha(path),
        'test_sha256':sha(BASE/driver.TEST),'restore_map_sha256':sha(WORK/'restore-map.json'),
        'source_freeze_sha256':sha(WORK/'source-freeze.json'),'review_script_sha256':sha(Path(__file__)),
        'exact_source_members':count,'exclusive_source_full_SHA_len_passed':count,'gzip_decoded_full_SHA_len_passed':count,
        'source_bytes':total,'source_allocated_bytes':plan['source_allocated_bytes'],'archive_allocated_bytes':allocated,
        'net_allocated_before_metadata_bytes':plan['source_allocated_bytes']-allocated,
        'protected_nonDB_and_provenance_files':len(plan['protected_sha256']),'native_and_backend_closure':closure,'ledger':ledger,
        'scope_negatives_reuse':'Unchanged c40cdae5 driver and previously accepted C4 exact-plan scope checks; no redundant fixture expansion.',
        'owner_real_Windows_fixture_reuse':'Reuse six previously accepted actual cases.',
        'original_source_stat_ID_bytes_SHA_retained':True,'apply_performed':False,
        'pressure_preflight_reservation_charge_globalinventory':False,
        'limitations':['Only exact C16 NT DB plan accepted. Root fresh inventory after apply determines real net recovery/admission.',
                       'Semantic drained remains unknown; all five backend producers and resource-observed native identities are closed.']}
    output=WORK/'independent-review.json'
    with output.open('x',encoding='utf-8') as stream:json.dump(receipt,stream,ensure_ascii=False,indent=2)
    print(json.dumps({'accepted':True,'plan_sha256':PLAN_SHA,'review_sha256':sha(output),'members':count,'decoded_bytes':total,
                      'net_before_metadata_bytes':receipt['net_allocated_before_metadata_bytes'],'charged_seconds':ledger['charged_seconds']}))


if __name__=='__main__':main()
