"""Prepare byte-verified gzip copies only; no original replacement or deletion API."""
from contextlib import ExitStack
import gzip
import hashlib
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
BASE = HERE.parent.parent
sys.path.insert(0, str(BASE))
from archive_replace import LockedFile, original_process_state, reject_reparse, sha, stat_identity, verify_archive
from storage_inventory import allocated_file_bytes, frozen_roots, inventory, resource_observation, utc
from admission import LIMITS
import bench

WORK = HERE/'extra-copies'
RESERVE = LIMITS['audit_reserve_bytes']+LIMITS['finish_reserve_bytes']

def save(path, value):
    with path.open('x',encoding='utf-8') as out:
        json.dump(value,out,indent=2,ensure_ascii=True)
        out.write('\n')
        out.flush(); os.fsync(out.fileno())

def host_guard():
    host = resource_observation(BASE)
    if host['available_memory_bytes']<LIMITS['memory_floor_bytes'] or host['disk_free_bytes']<LIMITS['disk_floor_bytes']:
        raise RuntimeError('Inherited live host floor denied')

def tree(root):
    reject_reparse(root)
    files, dirs = [], []
    for path in sorted(root.rglob('*')):
        reject_reparse(path)
        if path.is_dir():
            dirs.append(path.relative_to(root).as_posix())
        elif path.is_file() and path.stat().st_nlink==1:
            files.append(path)
        else:
            raise RuntimeError('Only ordinary single-link files and directories accepted')
    return files, dirs

def main():
    if WORK.exists():
        raise FileExistsError('Retain every prior preparation')
    roots = frozen_roots(BASE/'constraints-audit.json')
    audit = json.loads((HERE/'SELECTED-extra.json').read_text('utf-8'))
    # Fixed named list already identified by the inherited read-only inventory.
    selected = audit['closed_DB_archive_candidates']
    if len(selected)!=1:
        raise RuntimeError('Expected exact one delegated closed same-Goal DB')
    ledger_before = sha(BASE/'load-ledger.jsonl')
    protections = {str(BASE/name):sha(BASE/name) for name in
        ('constraints-audit.json','candidate-budget-interpretation-v2.json','execution-scope-c64-only-v1.json')}
    WORK.mkdir()
    all_entries, groups = [], []
    for index, old in enumerate(selected,1):
        source = Path(old['root']).resolve(strict=True)
        if not source.is_relative_to(BASE) or source.name!='qdrant-storage' or source.parent.name!='dependencies':
            raise RuntimeError('Only exact closed task-owned Qdrant trees accepted')
        expected = {(BASE/'t-01a1a514'/'d1'/'c064'/'nt'/'dependencies'/'qdrant-storage').resolve(strict=True)}
        if source not in expected or {Path(row['root']).resolve(strict=True) for row in selected} != expected:
            raise RuntimeError('Only exact one additionally delegated same-Goal DB accepted')
        for evidence_key in ('config','ready','lifecycle'):
            binding=old[evidence_key]
            if sha(Path(binding['path'])) != binding['sha256']:
                raise RuntimeError('Selected closure/owner evidence changed: '+evidence_key)
        closure = Path(old['closure_source']).resolve(strict=True)
        if sha(closure)!=old['closure_source_sha256']:
            raise RuntimeError('Closed-stack source changed')
        process_states = []
        for process in old['current_original_process_states']:
            state = original_process_state(process['pid'],process['create_time'])
            if state['state'] not in ('original_exited','pid_absent_original_exited','pid_reused_original_exited'):
                raise RuntimeError('Original producer still alive or uncertain')
            process_states.append({**process,'current':state})
        files, dirs = tree(source)
        before = {str(path):stat_identity(path) for path in files}
        total = sum(row['bytes'] for row in before.values())
        if len(files)!=old['file_count'] or total!=old['logical_bytes']:
            raise RuntimeError('Exact inherited tree count/length changed')
        stock = inventory(roots)
        forecast = total+20*1024**2+RESERVE
        host_guard()
        if stock['errors'] or stock['gate_bytes']+forecast>=LIMITS['aggregate_early_bytes']:
            raise RuntimeError('Original24GiB early gate denies next copy action')
        target = WORK/f'db-{index:02d}'
        target.mkdir()
        save(target/'preparation-admission.json',{'at_utc':utc(),'inventory':stock,'next_action_forecast_bytes':forecast,
            'originals_may_be_modified':False,'pure_load_seconds':0})
        entries = []
        # READ handles deny all concurrent writers/renames; DELETE is never requested.
        with ExitStack() as stack:
            locked = {path:stack.enter_context(LockedFile(path,delete=False)) for path in files}
            for path in files:
                relative = path.relative_to(source).as_posix()
                archive = target/'files'/(relative+'.gz')
                archive.parent.mkdir(parents=True,exist_ok=True)
                digest, count = hashlib.sha256(), 0
                with archive.open('xb') as output:
                    with gzip.GzipFile(filename='',fileobj=output,mode='wb',compresslevel=1,mtime=0) as encoded:
                        while chunk:=locked[path].stream.read(1024**2):
                            host_guard()
                            digest.update(chunk)
                            count += len(chunk)
                            encoded.write(chunk)
                    output.flush(); os.fsync(output.fileno())
                entry = {'source':str(path),'archive':str(archive),'restore':str(path),'relative':relative,
                    'source_bytes':count,'source_sha256':digest.hexdigest(),'source_identity':before[str(path)],
                    'archive_bytes':archive.stat().st_size,'archive_sha256':sha(archive),
                    'original_allocation_bytes':allocated_file_bytes(path)[0]}
                if count!=before[str(path)]['bytes'] or stat_identity(path)!=before[str(path)]:
                    raise RuntimeError('Original changed while locked')
                verify_archive(entry,host_guard)  # full compressed and fully decoded length/SHA, not samples
                entries.append(entry)
            after_files, after_dirs = tree(source)
            if after_files!=files or after_dirs!=dirs or any(stat_identity(path)!=before[str(path)] for path in files):
                raise RuntimeError('Closed tree changed while preparing')
        group = {'index':index,'source_root':str(source),'restore_root':str(source),'directories':dirs,
            'closure_source':str(closure),'closure_sha256':sha(closure),'original_producers':process_states,
            'entries':entries,'files':len(entries),'original_logical_bytes':total,
            'archive_bytes':sum(entry['archive_bytes'] for entry in entries),
            'all_full_gzip_roundtrips_verified':True,'originals_unchanged':True,'replacement_authorized':False}
        save(target/'manifest.json',group)
        all_entries.extend(entries)
        groups.append({key:value for key,value in group.items() if key not in ('entries','directories','original_producers')})
        print(json.dumps({'prepared_tree':index,'original_bytes':total,'gzip_bytes':group['archive_bytes'],
            'originals_removed':0}),flush=True)
    if sha(BASE/'load-ledger.jsonl')!=ledger_before or any(sha(Path(name))!=digest for name,digest in protections.items()):
        raise RuntimeError('Protected control file changed during preparation')
    final = inventory(roots)
    proposal = {'schema':'closed_db_lossless_replacement_proposal_v1','at_utc':utc(),
        'status':'COPIES_VERIFIED_AWAITING_INDEPENDENT_REVIEW',
        'user_constraint':'Exact own Goal DB storage representation replacement delegated; all original bytes and restore mtime must remain recoverable.',
        'originals_modified':False,'originals_removed':0,'services_started':False,'load_seconds_added':0,
        'groups':groups,'files':len(all_entries),
        'original_logical_bytes':sum(entry['source_bytes'] for entry in all_entries),
        'original_allocated_bytes':sum(entry['original_allocation_bytes'] for entry in all_entries),
        'archive_bytes':sum(entry['archive_bytes'] for entry in all_entries),
        'all_full_roundtrips_verified':True,'final_inventory':final,'protected_sha256':protections,
        'ledger_sha256_unchanged':ledger_before,
        'restore':'Each manifest entry maps gzip decoded exact bytes/SHA to the original absolute path. Recreate listed directories. No restore or replacement was executed.',
        'minimum_next_step':'Independent review of exact delegated roots and fresh exclusive source/closure/hash/inventory checks before replacement. No budget or resource-limit increase.'}
    save(WORK/'PROPOSAL.json',proposal)
    print(json.dumps({'prepared_trees':len(groups),'files':len(all_entries),'original_bytes':proposal['original_logical_bytes'],
        'archive_bytes':proposal['archive_bytes'],'replacement_authorized':False,'ledger_unchanged':True}))

if __name__=='__main__':
    with bench.dispatch_guard('read_only_originals_archive_proposal_copy_preparation'):
        main()
