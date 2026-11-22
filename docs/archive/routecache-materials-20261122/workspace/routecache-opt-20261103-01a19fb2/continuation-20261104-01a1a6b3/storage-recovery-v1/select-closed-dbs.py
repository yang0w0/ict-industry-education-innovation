"""Select only the two delegated, closed B23 DBs. Never modifies originals."""
import importlib.util
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
BASE = HERE.parent.parent
sys.path.insert(0, str(BASE))
from archive_replace import original_process_state, sha
from storage_inventory import utc

old = BASE/'dual-track-20261104-01a1a60b'/'resume-storage-recovery-v1'/'prepare_resume_storage.py'
spec = importlib.util.spec_from_file_location('prior_copy_only_helpers', old)
helpers = importlib.util.module_from_spec(spec)
spec.loader.exec_module(helpers)

def main():
    selected = []
    for arm in ('nc', 'nt'):
        owner = BASE/'t-01a1a60b'/'b3'/'c064'/arm
        source = (owner/'dependencies'/'qdrant-storage').resolve(strict=True)
        closure = owner/'role-closed.json'
        closed = json.loads(closure.read_text('utf-8'))
        ready = owner/'dependencies'/'ready.json'
        life = owner/'lifecycle.jsonl'
        lifecycle = [json.loads(row) for row in life.read_text('utf-8').splitlines() if row.strip()]
        config = owner/'dependencies'/'qdrant.yaml'
        storage_paths = [line.partition(':')[2].strip() for line in config.read_text('utf-8').splitlines()
                         if line.strip().startswith('storage_path:')]
        if storage_paths != [str(source)]:
            raise RuntimeError('Saved Qdrant config is not bound to exact selected DB')
        if not closed.get('closed') or closed.get('surviving_owned_pids') or closed.get('error'):
            raise RuntimeError('Saved stack closure incomplete')
        states = []
        for process in closed['processes']:
            if not process['stopped'] or process['create_time'] is None:
                raise RuntimeError('Original process closure/creation unknown')
            starts = [e for e in lifecycle if e.get('event') == 'PROCESS_STARTED'
                      and e.get('name') == process['name'] and e.get('pid') == process['pid']
                      and e.get('create_time') == process['create_time']]
            if len(starts) != 1:
                raise RuntimeError('Closure original identity absent/duplicate in saved lifecycle')
            current = original_process_state(process['pid'], process['create_time'])
            if current['state'] not in ('original_exited', 'pid_absent_original_exited', 'pid_reused_original_exited'):
                raise RuntimeError('Original producer alive or uncertain')
            states.append({**process, 'current':current})
        qdrant = [p for p in states if p['name'] == 'qdrant']
        if len(qdrant) != 1:
            raise RuntimeError('Exactly one original Qdrant producer expected')
        stops = [e for e in lifecycle if e.get('event') == 'PROCESS_STOPPED'
                 and e.get('name') == 'qdrant' and e.get('pid') == qdrant[0]['pid']
                 and e.get('create_time') == qdrant[0]['create_time']]
        if len(stops) != 1 or stops[0].get('surviving_owned_pids') or stops[0].get('unknown_owned_pids'):
            raise RuntimeError('Saved Qdrant stop incomplete')
        files, dirs = helpers.tree(source)
        selected.append({'root':str(source),'owner_window':str(owner),'role':closed['role'],
            'file_count':len(files),'directory_count':len(dirs),'logical_bytes':sum(p.stat().st_size for p in files),
            'closure_source':str(closure),'closure_source_sha256':sha(closure),
            'config':{'path':str(config),'sha256':sha(config)},
            'ready':{'path':str(ready),'sha256':sha(ready),'record':json.loads(ready.read_text('utf-8'))},
            'lifecycle':{'path':str(life),'sha256':sha(life)},
            'current_original_process_states':states,'qdrant_stop':stops[0],
            'semantic_drained':closed.get('semantic_drained','unverified'),
            'originals_untouched':True})
    helpers.save(HERE/'SELECTED.json',{'schema':'exact_two_delegated_goal_owned_closed_b23_DBS_v1',
        'at_utc':utc(),'owner_chat':'01a1a60b-dd3c-7950-b791-48c617209682',
        'preparation_chat':'01a1a6b3-bfb3-7ed1-a337-92006d10278c',
        'delegated_roots_exact':[row['root'] for row in selected],
        'closed_DB_archive_candidates':selected,'replacement_authorized':False})
    print(json.dumps({'selected':len(selected),'files':sum(row['file_count'] for row in selected),
        'bytes':sum(row['logical_bytes'] for row in selected),'originals_modified':False}))

if __name__ == '__main__':
    main()
