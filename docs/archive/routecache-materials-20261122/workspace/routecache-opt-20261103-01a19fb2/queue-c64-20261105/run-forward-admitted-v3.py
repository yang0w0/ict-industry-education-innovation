"""Correct two-arm forecast; retain denied preflight and lossless closed evidence."""
import gzip
import hashlib
import importlib.util
from pathlib import Path
import shutil
import sys

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('_queue_matching_forward', HERE / 'run-forward-v2.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
run = module.run
run.CAMPAIGN = module.module.original.BASE / 'q25f3'
run.ORDER = ('B24', 'B25')  # Exactly two new arms, not four reserved by inherited order.
FREEZE = HERE / 'forward-admission-v3.json'
prior = run.verify_frozen
def verify_frozen():
    result = prior()
    if run.sha(Path(__file__)) != run.read(FREEZE)['wrapper_sha256']:
        raise RuntimeError('Corrected forecast wrapper changed')
    return result
run.verify_frozen = verify_frozen


def prepare():
    if FREEZE.exists() or run.CAMPAIGN.exists():
        raise FileExistsError('Never overwrite evidence')
    from archive_replace import LockedFile
    import psutil
    entries = []
    for i in (2, 3, 5, 8, 9):
        root = module.module.original.BASE / f'ov05/a{i:02d}'
        closed = run.read(root / 'c064/nt/role-closed.json')
        assert closed['closed'] and not closed.get('surviving_owned_pids') and not closed.get('error')
        for process in closed['processes']:
            try:
                p = psutil.Process(process['pid'])
                assert abs(p.create_time() - process['create_time']) >= .001 or not p.is_running()
            except psutil.NoSuchProcess:
                pass
        for name in ('matrix-integrity-verification.json', 'backend-cost-verification.json'):
            path = root / 'batches/c064-gateway' / name
            target = path.with_suffix(path.suffix + '.gz')
            assert path.resolve().is_relative_to(root.resolve()) and not target.exists()
            with LockedFile(path, delete=True) as locked:
                digest = hashlib.file_digest(locked.stream, 'sha256').hexdigest()
                locked.stream.seek(0)
                with target.open('xb') as f, gzip.GzipFile(fileobj=f, mode='wb', compresslevel=6, mtime=0) as z:
                    shutil.copyfileobj(locked.stream, z, 1024**2)
                with gzip.open(target, 'rb') as f:
                    assert hashlib.file_digest(f, 'sha256').hexdigest() == digest
                entries.append({'source': str(path), 'source_sha256': digest, 'source_bytes': path.stat().st_size,
                    'archive': str(target), 'archive_sha256': run.sha(target), 'archive_bytes': target.stat().st_size})
                run.save(HERE / 'previous-closed-JSON-restore-map.json', {'entries': entries, 'roundtrip_verified': True})
                locked.mark_delete()
    run.CAMPAIGN.mkdir()
    shutil.copytree(module.module.original.BASE / 'q25/data', run.CAMPAIGN / 'data')
    run.save(FREEZE, {'at_utc': run.utc(), 'wrapper_sha256': run.sha(Path(__file__)),
        'denied_preflight_retained': str(module.module.original.BASE / 'q25f2/a01'),
        'denied_preflight_load_charge': 0, 'actual_remaining_arms': 2,
        'all_thresholds_active_forecast_closed_forecast_report_reserve_unchanged': True,
        'lossless_restore_map_sha256': run.sha(HERE / 'previous-closed-JSON-restore-map.json')})
    for i in (1, 2):
        root = run.CAMPAIGN / f'a{i:02d}'
        root.mkdir()
        p = run.read(module.module.original.BASE / f'q25f2/a{i:02d}/protocol.json')
        p.update(input_file=str(run.CAMPAIGN / 'data/requests.jsonl'),
                 labels_file=str(run.CAMPAIGN / 'data/labels.jsonl'), corrected_forecast_sha256=run.sha(FREEZE))
        p['script_sha256'][str(Path(__file__))] = run.sha(Path(__file__))
        run.save(root / 'protocol.json', p)
    print('Corrected two-arm forecast frozen; thresholds unchanged; closed JSON archived with byte-exact restore map.')


if __name__ == '__main__':
    if sys.argv[1] == 'prepare':
        prepare()
    else:
        i = int(sys.argv[1])
        assert i in (1, 2)
        run.execute_one(i)
