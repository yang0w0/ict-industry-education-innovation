"""Offline recovery of byte-identical native output; never starts services."""
from pathlib import Path
import argparse
import gzip
import importlib.util
import inspect
import json
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
FROZEN_SHA = 'e86785947bf243eddd87041817488f3646192de533c7b298b9f1c78a96006ee2'


def magic_open(path):
    path = Path(path)
    with path.open('rb') as f:
        compressed = f.read(2) == b'\x1f\x8b'
    return gzip.open(path, 'rt', encoding='utf-8-sig') if compressed else path.open(encoding='utf-8-sig')


def magic_read(path):
    with magic_open(path) as f:
        return f.read()


def installed():
    spec = importlib.util.spec_from_file_location('_c32_recovery_frozen', HERE/'run.py')
    r = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = r
    spec.loader.exec_module(r)
    if r.sha(HERE/'run.py') != FROZEN_SHA:
        raise RuntimeError('Frozen runner identity differs')
    r.opengz = magic_open
    r.read = lambda path: json.loads(magic_read(path))
    source = inspect.getsource(r.primary_quality)
    old = "(a/'logs/aiperf.log').read_text(encoding='utf8')"
    if source.count(old) != 1:
        raise RuntimeError('Unexpected primary-quality log reader')
    r.magic_read = magic_read
    exec(compile(source.replace(old, "magic_read(a/'logs/aiperf.log')"), str(HERE/'run.py')+'::magic-reader-recovery', 'exec'), r.__dict__)
    frozen_verify = r.verify

    def verify_and_adapt():
        parent = frozen_verify()
        archive = parent.run.archive_own_closed
        # Original helper preserves ownership, closed producer, exact bytes,
        # restoration map and only archives this arm's Qdrant files.
        if archive.__name__ == 'archive':
            archive = archive.__globals__.get('original_archive')
        if archive is None or archive.__name__ != 'archive_own_closed':
            raise RuntimeError('Unexpected closed-storage archive chain')
        parent.run.archive_own_closed = archive
        return parent

    r.verify = verify_and_adapt
    return r


def recover(index):
    r = installed()
    parent = r.verify()
    if index not in (1, 2):
        raise ValueError(index)
    root = r.CAMPAIGN/f'a{index:02d}'
    kind = r.ORDER[index-1]
    batch = root/'batches'/('c032-direct' if kind == 'D' else 'c032-gateway')
    stack = root/'c032'/('native-stack' if kind == 'D' else 'nt')
    original = root/'result.json'
    old = r.read(original)
    if old.get('state') != 'failed' or not old.get('failure', '').startswith('UnicodeDecodeError') or 'primary_quality' not in old.get('traceback', ''):
        raise RuntimeError('Only the observed postprocessing decode failure is recoverable')
    window = r.read(batch/'window.json')
    closed = r.read(stack/'role-closed.json')
    if window['state'] != 'complete' or window['exit_code'] != 0 or window.get('owned_children_still_alive') or not closed['closed'] or closed.get('surviving_owned_pids') or closed.get('error'):
        raise RuntimeError('Native load and owned process closure must already be complete')
    for p in closed['processes']:
        try:
            actual = parent.run.psutil.Process(p['pid'])
            if abs(actual.create_time()-p['create_time']) < .001 and actual.is_running():
                raise RuntimeError('Original owned producer remains alive')
        except parent.run.psutil.NoSuchProcess:
            pass
    for witness in (batch/'artifacts/native-service-identity-v1').glob('*.json'):
        p = r.read(witness)
        try:
            actual = parent.run.psutil.Process(p['pid'])
            if abs(actual.create_time()-p['create_time']) < .001 and actual.is_running():
                raise RuntimeError('Original native service remains alive')
        except parent.run.psutil.NoSuchProcess:
            pass
    ledger = r.BASE/'load-ledger.jsonl'
    ledger_sha = r.sha(ledger)
    evidence = {str(p): r.sha(p) for p in root.rglob('*') if p.is_file()}
    out = HERE/f'recovery-a{index:02d}'
    out.mkdir(exist_ok=False)
    backup = out/'original-result.json'
    backup.write_bytes(original.read_bytes())
    if r.sha(backup) != evidence[str(original)]:
        raise RuntimeError('Failure receipt byte preservation failed')
    r.save(out/'before.json', {'files': evidence, 'ledger_sha256': ledger_sha, 'frozen_runner_sha256': FROZEN_SHA})
    try:
        basic = r.primary_quality(root, kind)
        for name, digest in evidence.items():
            if r.sha(name) != digest:
                raise RuntimeError('Original evidence changed: '+name)
        archived = parent.run.archive_own_closed(root, stack)
        if r.sha(ledger) != ledger_sha:
            raise RuntimeError('Ledger changed during offline recovery')
        receipt = {'passed': True, 'state': 'complete', 'kind': kind, 'index': index, 'issued': basic['successful_requests'], 'original_result_sha256': r.sha(backup), 'original_result_copy': str(backup), 'native_window_complete': True, 'native_basic_passed': True, 'original_evidence_unchanged_before_own_closed_archive': True, 'closed_archive_entries': archived, 'ledger_unchanged': True, 'new_load_seconds': 0, 'services_started': 0, 'frozen_runner_sha256': FROZEN_SHA, 'adapter_sha256': r.sha(__file__), 'at_utc': r.utc(), 'reason': 'gzip magic bytes in native exports retaining .jsonl names; no measured data or checks changed; obsolete absent duplicated-JSON archive layer bypassed'}
        r.save(root/'postprocess-recovery.json', receipt)
        final = {k: v for k, v in old.items() if k not in ('failure', 'traceback')}
        final.update(state='complete', issued=basic['successful_requests'], finished=r.utc(), postprocess_recovery=str(root/'postprocess-recovery.json'), original_failed_result=str(backup), recovered_offline=True)
        r.save(original, final)
        r.save(out/'RESULT.json', receipt)
        print(json.dumps({'passed': True, 'issued': basic['successful_requests'], 'receipt': str(root/'postprocess-recovery.json'), 'result': str(original)}))
    except BaseException as exc:
        r.save(out/'FAILED.json', {'passed': False, 'error': repr(exc), 'original_result_copy': str(backup), 'new_load_seconds': 0})
        raise


if __name__ == '__main__':
    cli = argparse.ArgumentParser()
    cli.add_argument('index', type=int)
    recover(cli.parse_args().index)
