"""Independent read-only acceptance of two exact closed pilot DB archives."""
import copy
import gzip
import hashlib
import importlib.util
import json
from pathlib import Path
import stat
import time

from archive_replace import LockedFile, original_process_state, reject_reparse, sha, stat_identity
from probe_db_archive_001_revision2 import validate_ledger

BASE = Path(__file__).resolve().parent
WORK = BASE / 'owned-matrix-db-archive-001'
ROOT_NAMES = ('round-001/pilot/native-stack/dependencies/qdrant-storage',
              'round-002/pilot/native-stack/dependencies/qdrant-storage')
ROOTS = tuple(BASE / x for x in ROOT_NAMES)
EXPECTED_PLAN = 'b1e3deb5428a8c74d28eb2855a23f637f48be4dd4dd6b76eae174afdcbe69db7'
SCOPE = 'exact_two_owned_closed_round001_round002_pilot_DB_only'


def digest_stream(stream, limit):
    h, n = hashlib.sha256(), 0
    while chunk := stream.read(1024**2):
        n += len(chunk)
        if n > limit:
            raise ValueError('Decoded/full source exceeds frozen size')
        h.update(chunk)
    return h.hexdigest(), n


def check_closed():
    result = []
    for root in ROOTS:
        folder = root.parents[1]
        path = folder / 'lifecycle.jsonl'
        reject_reparse(path)
        rows = [json.loads(x) for x in path.read_text(encoding='utf-8').splitlines()]
        starts = [x for x in rows if x.get('event') == 'PROCESS_STARTED']
        ends = [x for x in rows if x.get('event') == 'STACK_CLOSED']
        assert len(starts) == 5 and {x['name'] for x in starts} == {'qdrant','embedding','reranker','mock','gateway'}
        assert len(ends) == 1 and rows[-1] == ends[0]
        states = ends[0]['process_states']
        assert len(states) == 5 and {x['pid'] for x in states} == {x['pid'] for x in starts}
        assert all(x['state'] == 'exited' and x['stopped'] is True for x in states)
        current = []
        for x in starts:
            stops = [r for r in rows if r.get('event') == 'PROCESS_STOPPED' and
                     tuple(r.get(k) for k in ('name','pid','create_time')) == tuple(x[k] for k in ('name','pid','create_time'))]
            assert len(stops) == 1 and stops[0]['exit_code'] is not None
            assert not stops[0].get('surviving_owned_pids') and not stops[0].get('unknown_owned_pids')
            observed = original_process_state(x['pid'], x['create_time'])
            assert observed['state'] in ('original_exited','pid_absent_original_exited','pid_reused_original_exited')
            current.append({'name':x['name'],'pid':x['pid'],'create_time':x['create_time'],'observation':observed})
        result.append({'lifecycle_path':str(path),'sha256':sha(path),'registered_originals_closed':current})
    return result


def main():
    began = time.monotonic()
    path = WORK / 'plan.json'
    assert sha(path) == EXPECTED_PLAN
    plan = json.loads(path.read_text(encoding='utf-8'))
    assert plan['scope'] == SCOPE and plan['source_roots'] == [str(x) for x in ROOTS]
    assert len(plan['archives']) == 184 and [sum(x['root_index'] == i for x in plan['archives']) for i in (0,1)] == [92,92]
    assert plan['source_logical_bytes'] == 176661085 and plan['source_allocated_bytes'] == 176821792
    assert plan['historical_closure_per_file_SHA_coverage']['available'] == 0
    assert plan['current_exclusive_source_SHA_length_coverage'] == {'available':184,'total':184}
    assert not (WORK / 'apply-state.json').exists()
    for name, h in plan['implementation_sha256'].items():
        assert sha(BASE / name) == h
    spec = importlib.util.spec_from_file_location('_independent_matrix_db_owner', WORK / 'matrix_db_archive_001.py')
    owner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(owner)
    owner.exact_plan(BASE, plan)
    owner.closure(BASE)  # Also independently binds real Qdrant YAML/argv, checkpoint and native stop identities.
    closure = check_closed()
    mapping = json.loads((WORK / 'restore-map.json').read_text(encoding='utf-8'))
    assert mapping == {'scope':SCOPE,'directories':plan['directories'],'archives':plan['archives']}
    prefix = (WORK / 'ledger-prefix.jsonl').read_bytes()
    ledger_before = (BASE / 'load-ledger.jsonl').read_bytes()
    ledger = validate_ledger(ledger_before, prefix, plan['prefix_sha256'])
    assert ledger['charged_seconds'] == 32762 and ledger['preserved_formal_hold_seconds'] == 14640
    assert len(prefix) == plan['prefix_bytes'] == 11655
    protected_before = {name:sha(name) for name in plan['protected_sha256']}
    assert protected_before == plan['protected_sha256']
    source_before = {}
    decoded_total = archive_allocated = 0
    from storage_inventory import allocated_file_bytes
    for index, row in enumerate(plan['archives']):
        source, archive = Path(row['source']), Path(row['archive'])
        assert source.is_absolute() and ROOTS[row['root_index']] in source.parents
        assert archive == WORK / 'archives' / f'{index:03d}.gz'
        reject_reparse(source)
        reject_reparse(archive)
        assert stat.S_ISREG(source.lstat().st_mode) and stat.S_ISREG(archive.lstat().st_mode)
        identity = stat_identity(source)
        assert identity == row['source_stat_before'] and identity['links'] == 1
        source_before[str(source)] = identity
        with LockedFile(source) as held:
            assert digest_stream(held.stream, row['source_bytes']) == (row['source_sha256'],row['source_bytes'])
        assert sha(archive) == row['archive_sha256'] and archive.stat().st_size == row['archive_bytes']
        with gzip.open(archive,'rb') as decoded:
            assert digest_stream(decoded,row['source_bytes']) == (row['source_sha256'],row['source_bytes'])
        decoded_total += row['source_bytes']
        archive_allocated += allocated_file_bytes(archive)[0]
    assert decoded_total == 176661085
    for i, root in enumerate(ROOTS):
        actual = set()
        for p in root.rglob('*'):
            reject_reparse(p)
            if p.is_file():
                actual.add(str(p))
        assert actual == {r['source'] for r in plan['archives'] if r['root_index'] == i}
        for name in owner.old.tree(root.parents[2])['files']:
            p = Path(name)
            if root not in p.parents:
                assert name in protected_before
    cases = []
    def negative(name, edit):
        bad = copy.deepcopy(plan)
        edit(bad)
        try:
            owner.exact_plan(BASE,bad)
        except (RuntimeError,ValueError,KeyError,TypeError):
            cases.append({'name':name,'passed':True})
        else:
            raise AssertionError('Invalid plan accepted: '+name)
    negative('wrong_scope',lambda p:p.update(scope='all_DBs'))
    negative('missing_member',lambda p:p['archives'].pop())
    negative('foreign_root',lambda p:p['source_roots'].append(str(BASE/'foreign')))
    negative('parent_traversal',lambda p:p['archives'][0].update(member='../../protected'))
    negative('bool_root_index',lambda p:p['archives'][0].update(root_index=True))
    negative('foreign_archive',lambda p:p['archives'][0].update(archive=str(BASE/'unowned.gz')))
    assert (BASE/'load-ledger.jsonl').read_bytes() == ledger_before
    assert all(sha(name) == h for name,h in protected_before.items())
    assert all(stat_identity(name) == identity for name,identity in source_before.items())
    assert sha(path) == EXPECTED_PLAN and not (WORK/'apply-state.json').exists()
    result = {'schema':'routecache_matrix_exact2_DB_independent_review_v1','accepted':True,'scope':SCOPE,
      'plan_sha256':EXPECTED_PLAN,'script_sha256':sha(WORK/'matrix_db_archive_001.py'),
      'test_sha256':sha(WORK/'test_matrix_db_archive_001.py'),'restore_map_sha256':sha(WORK/'restore-map.json'),
      'source_freeze_sha256':sha(WORK/'source-freeze.json'),'review_script_sha256':sha(Path(__file__)),
      'actual_source_members':184,'current_exclusive_source_full_SHA_length_passed':184,
      'gzip_decoded_full_SHA_length_passed':184,'decoded_total_bytes':decoded_total,
      'archive_bytes':sum(r['archive_bytes'] for r in plan['archives']),'archive_allocated_bytes':archive_allocated,
      'gross_source_allocated_bytes':176821792,'net_allocated_before_metadata_bytes':176821792-archive_allocated,
      'protected_nonDB_and_provenance_files':len(protected_before),'closure':closure,'ledger':ledger,
      'negative_cases':cases,'owner_real_windows_fixtures':'Reuse nine already completed owner fixture results; no long/redundant fixture rerun.',
      'historical_closure_per_file_SHA_available':0,'all_original_source_stat_ID_SHA_bytes_retained':True,
      'apply_performed':False,'load_or_service_started':False,'global_inventory_run':False,
      'limitations':['Actual net global reclaim also includes metadata and must be freshly inventoried after root apply.',
                    'Acceptance covers only two exact closed pilot DB trees; original directories/nonDB/native/HTTP/results/ledger remain.'],
      'elapsed_seconds':time.monotonic()-began}
    (WORK/'independent-review.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'accepted':True,'review_sha256':sha(WORK/'independent-review.json'),
                     'source_members':184,'archive_allocated_bytes':archive_allocated,
                     'net_allocated_before_metadata_bytes':176821792-archive_allocated,'elapsed_seconds':result['elapsed_seconds']}))


if __name__ == '__main__':
    main()
