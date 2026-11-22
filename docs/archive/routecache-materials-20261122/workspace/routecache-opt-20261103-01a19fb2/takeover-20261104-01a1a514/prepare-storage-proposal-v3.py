"""Copies only: five explicitly owned, closed takeover Qdrant trees."""
import hashlib
import inspect
import json
from pathlib import Path
import prepare_storage_proposal as prior

if hashlib.sha256(Path(prior.__file__).read_bytes()).hexdigest() != 'ad408adf10e991ee1fa32e2dc427f37d5deffb86fd59fd86bbc995d86b1cd093':
    raise RuntimeError('Pinned copies-only preparer changed')

prior.WORK = prior.HERE / 'archive-proposal-003'
BASES = (
    'takeover-20261104-01a1a514/probe-001/c064/nt',
    'takeover-20261104-01a1a514/overlap-v19/oo-002/c064/nt',
    't-01a1a514/o3/c064/nc',
    't-01a1a514/o4/c064/nc',
    't-01a1a514/o4/c064/nt',
)


def selected_owned():
    selected = []
    for name in BASES:
        base = (prior.BASE / name).resolve(strict=True)
        base.relative_to(prior.BASE.resolve(strict=True))
        closure = base / 'lifecycle.jsonl'
        events = [json.loads(line) for line in closure.read_text('utf-8').splitlines() if line.strip()]
        if not events or events[-1].get('event') != 'STACK_CLOSED':
            raise RuntimeError('Explicit stack closure missing')
        if any(row.get('state') != 'exited' or row.get('stopped') is not True for row in events[-1]['process_states']):
            raise RuntimeError('Stack producer closure incomplete')
        started = [row for row in events if row.get('event') == 'PROCESS_STARTED']
        stopped = {(row['pid'], row['create_time']): row for row in events if row.get('event') == 'PROCESS_STOPPED'}
        if not started or {row['pid'] for row in started} != {row['pid'] for row in events[-1]['process_states']}:
            raise RuntimeError('Complete producer identities missing')
        for row in started:
            stop = stopped.get((row['pid'], row['create_time']))
            if not stop or stop.get('surviving_owned_pids') or stop.get('unknown_owned_pids'):
                raise RuntimeError('Original producer stop uncertain')
        root = base / 'dependencies/qdrant-storage'
        files, _ = prior.tree(root)
        if not files:
            raise RuntimeError('Selected tree is empty')
        selected.append({
            'root': str(root), 'closure_source': str(closure),
            'closure_source_sha256': prior.sha(closure),
            'current_original_process_states': [
                {'pid': row['pid'], 'create_time': row['create_time'], 'name': row['name']} for row in started
            ],
            'file_count': len(files), 'logical_bytes': sum(path.stat().st_size for path in files),
        })
    return selected


prior.selected_owned = selected_owned
source = inspect.getsource(prior.main)
for before, after in (
    ("selected = audit['closed_DB_archive_candidates'][:8]", 'selected = selected_owned()'),
    ('if len(selected)!=8:', 'if len(selected)!=5:'),
    ('Expected eight explicit previously inventoried roots', 'Expected five exact owned closed takeover roots'),
):
    if source.count(before) != 1:
        raise RuntimeError('Pinned preparation anchor changed')
    source = source.replace(before, after)
exec(compile(source, __file__ + '::copies-only-exact-five', 'exec'), prior.__dict__)

if __name__ == '__main__':
    with prior.bench.dispatch_guard('copies_only_owned_closed_db_proposal_v3'):
        prior.main()
