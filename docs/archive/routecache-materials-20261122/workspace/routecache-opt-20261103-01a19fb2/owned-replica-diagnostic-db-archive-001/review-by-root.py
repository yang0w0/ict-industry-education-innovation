"""Independent root review; no original or archive mutation."""
from pathlib import Path
from contextlib import ExitStack
import datetime, gzip, hashlib, importlib.util, json, sys

WORK = Path(__file__).resolve().parent
BASE = WORK.parent
sys.path.insert(0, str(BASE))


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def digest(stream):
    result, size = hashlib.sha256(), 0
    while block := stream.read(1024 * 1024):
        result.update(block)
        size += len(block)
    return result.hexdigest(), size


def review():
    script = WORK / 'replica_diagnostic_db_archive_001.py'
    assert sha(script) == '79a80817e0c99ea298cbc4fa2ff67dfcbf72997e152bb993f331812101d43a13'
    spec = importlib.util.spec_from_file_location('_root_exact_archive_review', script)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    plan, prefix = module._M.load_plan(BASE)
    assert sha(WORK / 'plan.json') == 'c587884102b19f70cb91e45eb64858cd2867a3c26fd5f9e62403a13444ef8fbd'
    assert sha(WORK / 'restore-map.json') == '107fe089695f32e765e63dab5ca6af0b79db4f583207b4a7a33275aab0c53679'
    expected = [BASE / p for p in ('matrix-w8-001/c064/nt/dependencies/qdrant-storage', 'matrix-001/c008/nt/dependencies/qdrant-storage')]
    assert plan['source_roots'] == list(map(str, expected))
    assert len(plan['archives']) == 199 and not (WORK / 'apply-state.json').exists()
    assert (BASE / 'load-ledger.jsonl').read_bytes() == prefix
    ledger_sha = sha(BASE / 'load-ledger.jsonl')
    closure = module.closure(BASE)
    module._M.old.verify_tree(plan)
    counts, decoded = [0, 0], 0
    with ExitStack() as stack:
        locked = [stack.enter_context(module._M.LockedFile(row['source'], delete=False)) for row in plan['archives']]
        for row, handle in zip(plan['archives'], locked):
            index = row['root_index']
            assert type(index) is int and index in (0, 1)
            assert Path(row['source']).is_relative_to(expected[index])
            module._M.old.core.verify_source_identity(row)
            actual, size = digest(handle.stream)
            assert (actual, size) == (row['source_sha256'], row['source_bytes'])
            with module._M.LockedFile(row['archive'], delete=False) as archive:
                actual, compressed = digest(archive.stream)
                assert (actual, compressed) == (row['archive_sha256'], row['archive_bytes'])
                archive.stream.seek(0)
                with gzip.GzipFile(fileobj=archive.stream, mode='rb') as stream:
                    actual, size = digest(stream)
                assert (actual, size) == (row['source_sha256'], row['source_bytes'])
            module._M.old.core.verify_source_identity(row)
            counts[index] += 1
            decoded += size
    assert counts == [101, 98]
    module._M.verify_protected(plan)
    assert sha(BASE / 'load-ledger.jsonl') == ledger_sha
    result = {'accepted': True, 'scope': module.SCOPE,
              'at_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
              'reviewer': 'root independent of archive author inventory_fix',
              'review_source_sha256': sha(__file__), 'plan_sha256': sha(WORK / 'plan.json'),
              'restore_map_sha256': sha(WORK / 'restore-map.json'), 'script_sha256': sha(script),
              'exclusive_source_and_archive_full_SHA_length_verified': 199,
              'decoded_bytes': decoded, 'root_members': counts,
              'protected_paths_verified': len(plan['protected_sha256']),
              'ledger_sha256_before_after': ledger_sha, 'charged_seconds': module._M.bench.charged(),
              'formal_hold_seconds': 14640, 'closure': closure,
              'original_C64_valid_and_C8_invalid_states_unchanged': True,
              'semantic_drained': 'unverified', 'apply_or_load_started': False}
    with (WORK / 'independent-review.json').open('x', encoding='utf-8') as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
    return {'accepted': True, 'members': counts, 'review_sha256': sha(WORK / 'independent-review.json')}


if __name__ == '__main__':
    print(json.dumps(review()))
