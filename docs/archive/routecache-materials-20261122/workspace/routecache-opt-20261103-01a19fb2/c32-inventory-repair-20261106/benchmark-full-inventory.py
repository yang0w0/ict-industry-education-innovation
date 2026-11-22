"""One full-root parity scan and one real deletion/retry measurement; no services."""
from pathlib import Path
import hashlib, json, os, sys, time

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
BASE = HERE.parent
sys.path.insert(0, str(BASE))
import storage_inventory as legacy
import storage_inventory_v3 as scanner
from live_inventory_retry_v3 import LiveInventory, LiveInventoryFailure

def save(path, value):
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, indent=2, allow_nan=False)
        stream.write('\n'); stream.flush(); os.fsync(stream.fileno())

def main():
    receipt = HERE/'full-inventory-timing.json'
    if receipt.exists():
        raise FileExistsError('Benchmark receipt already exists')
    marker = HERE/'full-inventory-timing-started-02.json'
    save(marker, dict(pid=os.getpid(), attempt=1, no_services=True, no_charge=True))
    stock = json.loads((BASE/'c32-online-epochs-memory-resume-20261106/post-observation-stock.json').read_text())
    roots = [Path(row['root']) for row in stock['roots']]
    assert len(roots) == 16 and len(set(roots)) == 14
    fixture = HERE/'full-retry-fixture'
    fixture.mkdir(exist_ok=False)
    storage = fixture/'qdrant-storage'
    target = storage/'collections/fixture/0/segments/00000000-0000-0000-0000-000000000001/payload_index/000001.sst'
    target.parent.mkdir(parents=True)
    with target.open('xb') as stream:
        stream.write(b'bounded synthetic inventory fixture\n'*2048)
    actual_witness = scanner.path_witness(target)
    deleted = []
    scans = []
    def hook(path, witness):
        if path != target or deleted:
            return
        assert target.resolve().is_relative_to(fixture.resolve())
        assert witness == actual_witness == scanner.path_witness(target)
        target.unlink()  # Only this newly created, identity-checked fixture file.
        deleted.append(dict(path=str(path), identity=witness['identity']))
    def measured_scan(paths, **kwargs):
        result = scanner.inventory(paths, entry_hook=hook, **kwargs)
        scans.append(result)
        return result
    collector = LiveInventory(roots, HERE/'full-retry-history.jsonl',
        allowed_retry_roots=[storage], scan=measured_scan)
    start = time.monotonic()
    bulk = scanner.inventory(roots, deadline=start+45)
    bulk_wall = time.monotonic()-start
    start = time.monotonic()
    old = legacy.inventory(roots)
    old_wall = time.monotonic()-start
    parity_keys = ('logical_bytes','allocated_bytes','hardlink_alias_count','hardlink_alias_logical_bytes')
    parity = not bulk['errors'] and not old['errors'] and all(bulk[k] == old[k] for k in parity_keys)
    save(HERE/'full-baseline-v3.json',bulk)
    save(HERE/'full-baseline-legacy.json',old)
    start = time.monotonic()
    final = None
    failure = None
    try:
        final = collector.collect()
    except LiveInventoryFailure as error:
        failure = dict(reason=error.reason, attempts=error.attempts,
            high_water=error.high_water,last_snapshot=error.last_snapshot)
    elapsed = time.monotonic()-start
    retry_pass = (final is not None and not final['errors'] and final['complete']
        and final['retry_attempts'] == 2 and len(scans) == 2 and elapsed < 45
        and scans[0]['errors'] and all(scans[0][k] is None for k in ('logical_bytes','allocated_bytes','gate_bytes'))
        and not scans[1]['errors'] and len(deleted) == 1)
    result = dict(passed=bool(parity and retry_pass), original_root_rows=len(roots),
        original_unique_roots=len(set(roots)), original_roots=[str(p) for p in roots],
        legacy_full_wall_seconds=old_wall, new_full_wall_seconds=bulk_wall,
        full_static_parity=parity, parity_keys=list(parity_keys),
        full_retry_wall_seconds=elapsed, retry_limit_seconds=45,
        retry_attempts=len(scans), scan_seconds=[s['scan_seconds'] for s in scans],
        first_scan_errors=scans[0]['errors'] if scans else [], failure=failure,
        final_complete_inventory=final, actual_fixture_deletion=deleted,
        current_Qdrant_or_AIPerf_started=False, charged_seconds=0,
        note='Full original roots scanned afresh on every attempt. Real controlled deletion is synthetic; production Qdrant behavior is a separate one-shot acceptance.')
    save(receipt,result)
    print(json.dumps({k:result[k] for k in ('passed','full_static_parity','legacy_full_wall_seconds','new_full_wall_seconds','full_retry_wall_seconds','retry_attempts')}))
    if not result['passed']:
        raise SystemExit(2)

if __name__ == '__main__':
    main()
