"""Review original38 and R2 ledger gate; live source files are never deleted."""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import sys
import unittest

REV=Path(__file__).resolve().parent
WORK=REV.parent
BASE=WORK.parent
sys.path.insert(0,str(BASE))
import probe_db_archive_001_revision2 as target
import test_probe_db_archive_001_revision2 as tests
import test_probe_db_archive_001 as base_tests

def read(path):return json.loads(Path(path).read_text(encoding='utf-8'))
def bind(path):return {'path':str(path),'sha256':target.sha(path),'bytes':Path(path).stat().st_size}
def save(path,value):
    with path.open('x',encoding='utf-8') as stream:json.dump(value,stream,ensure_ascii=False,indent=2);stream.write('\n')

def main():
    assert target.sha(BASE/'probe_db_archive_001_revision2.py')=='180c803249fb05c5ce85be524b89d923a65919d3ad71a2f8af7c7b316597f5df'
    assert target.sha(REV/'plan-revision.json')=='6595bdd56b0036a86313e6c0a2c8aa343048ddc757a051cb235ecca1ffd47886'
    value,plan,prefix=target.load_revision(BASE)
    assert value['prefix_bytes']==8359 and value['prefix_sha256']=='639489ecbc87b22e720df71aa440b51c64c0f1df563cfdc7f50d3512de794eca'
    assert len(plan['archives'])==38 and plan['archive_bytes']==79515
    assert target.sha(WORK/'plan.json')=='312e377baec0742578e158aa47b48cae4448f7bedb7a2ea31050bbba280cff44'
    assert target.sha(WORK/'restore-map.json')=='17376b0c4b179724a9e591adac068606ad5945d8e84db5d75dfc79c4ba82a047'
    before={path:target.sha(path) for path in value['immutable_sha256']}
    current_ledger=(BASE/'load-ledger.jsonl').read_bytes()
    old_charged=target.bench.charged();assert old_charged==31512
    observation=target.validate_ledger(current_ledger,prefix,value['prefix_sha256'],bench_total=old_charged)
    appended=target.ledger_rows(current_ledger)[len(target.ledger_rows(prefix)):]
    assert len(appended)==2 and [row['charged_seconds'] for row in appended]==[200,200]
    assert [row['charged_total_seconds'] for row in appended]==[31312,31512]
    assert all(Path(row['path']).parent==BASE and Path(row['path']).name in ('gateway-l3-probe-00001','gateway-l3-probe-00002') for row in appended)
    log=REV/'independent-fixtures.log';capture=io.StringIO()
    suite=unittest.TestSuite([unittest.defaultTestLoader.loadTestsFromTestCase(base_tests.ProbeDatabaseArchive),
          unittest.defaultTestLoader.loadTestsFromTestCase(tests.AppendOnlyLedgerRevision)])
    with contextlib.redirect_stdout(capture),contextlib.redirect_stderr(capture):
        result=unittest.TextTestRunner(stream=capture,verbosity=2).run(suite)
    with log.open('x',encoding='utf-8') as stream:stream.write(capture.getvalue())
    assert result.wasSuccessful() and result.testsRun==14 and not result.skipped
    guard=target.old.core.Guard(BASE,reserve=target.old.METADATA_CAP+target.LIMITS['audit_reserve_bytes']+target.LIMITS['finish_reserve_bytes'])
    closures=target.old.closure(BASE)
    target.old.verify_tree(plan)
    verified=[]
    with target.LockedFile(BASE/'load-ledger.jsonl',delete=False) as ledger:
        locked_before=target.validate_ledger(target.read_ledger(ledger),prefix,value['prefix_sha256'],bench_total=target.bench.charged())
        for row in plan['archives']:
            with target.LockedFile(row['source'],delete=True) as source:
                target.old.core.verify_source(row,source,guard)
                target.old.verify_archive(row,guard)
            verified.append({'source':row['source'],'source_sha256':row['source_sha256'],'source_bytes':row['source_bytes'],
                 'source_stat':target.old.stat_identity(row['source']),'archive':row['archive'],
                 'archive_sha256':row['archive_sha256'],'archive_bytes':row['archive_bytes']})
        locked_after=target.validate_ledger(target.read_ledger(ledger),prefix,value['prefix_sha256'],bench_total=target.bench.charged())
        assert locked_before==locked_after
    assert current_ledger==(BASE/'load-ledger.jsonl').read_bytes()
    assert before=={path:target.sha(path) for path in before}
    target.old.verify_protected(plan,live_ledger=False);target.old.verify_tree(plan)
    assert not (REV/'apply-state.json').exists() and not (WORK/'apply-state.json').exists()
    review={'schema':'independent_exact_probe001_archive_ledger_revision2','at_utc':target.utc(),'accepted':True,
        'scope':target.SCOPE,'revision_sha256':target.sha(REV/'plan-revision.json'),
        'script_sha256':target.sha(BASE/'probe_db_archive_001_revision2.py'),
        'base_plan':bind(WORK/'plan.json'),'base_script':bind(BASE/'probe_db_archive_001.py'),
        'restore_map':bind(WORK/'restore-map.json'),'immutable_inputs_before_after':before,
        'source_roots':plan['source_roots'],'source_count':38,'archive_total_bytes':79515,
        'live_sources_and_full_gzip_CRC_decoded_SHA_length_verified':verified,
        'closure_and_current_process_checks':closures,
        'fixtures':{'actual_Windows':True,'tests':14,'base_scope_storage_cases':9,'ledger_revision_cases':5,
                    'failures':0,'errors':0,'skips':0,'log':bind(log)},
        'ledger':{'prefix':bind(REV/'ledger-prefix.jsonl'),'authorized_current_appended_rows':appended,
                  'locked_before':locked_before,'locked_after':locked_after,'entire_current_bytes_unchanged':True,
                  'test_lock_allows_bench_read_and_denies_write_delete':True},
        'current_preparation_resources':{'reserve_bytes':guard.reserve,'observations':guard.observations,'reclamation_prespent':False},
        'safety_review':['No change to old plan/script/map/archives or archive count and no ledger rewrite or rollback',
             'Exact2 closed roots from frozen yaml/result and full38-file membership; traversal/reparse/unknown aliases refused',
             'Original full ledger8359-byte prefix retained; only legal complete positive-charge appends with matching cumulative bench total and preserved14640 hold accepted',
             'All38 exclusive source handles plus all gzip CRC/decoded SHA/length verified before any real deletion; pending durable map and new journal bind revision',
             'Existing post-DeletePending late-alias cancellation reused unchanged; interrupted deletion restores only exact original bytes/path without foreign overwrite',
             'Original 64MiB probe stop and nt-not-run history preserved; separate nt success is not substituted into original001'],
        'limits':['Reviewer did not apply or delete any real source; root new authorization remains required',
                  'Old31112 whole-ledger plan remains historically invalid; this is explicit R2 acceptance, not an overwritten old receipt',
                  'Future budget-valid append schema alone does not grant new load authorization; current two200 events are separately authorized and verified',
                  'No native768MiB admission granted. Must verify actual net allocated/FileId savings and fresh global reserve/forecast after root application',
                  'No Qdrant/Gateway/ML/Mock/HTTP service or Go/native workload started'],
        'charged_seconds_before_after':31512,'formal_hold':14640,'formal_completed':0,'live_apply_performed':False}
    path=REV/'independent-review.json';save(path,review)
    target.load_revision(BASE,review=True)
    print(json.dumps({'accepted':True,'path':str(path),'sha256':target.sha(path),'fixtures':14,'live_apply':False},ensure_ascii=False))

if __name__=='__main__':main()
