"""Check, then replace only exact authorized closed DB files with verified gzip copies.

No recursive removal, directory removal, source rewrite, or archive deletion exists.
Default check acquires read-only locks. Apply requires --execute and bound reviews.
"""
import argparse
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
BASE=HERE.parent.parent
WORK=HERE
sys.path.insert(0,str(BASE))
from archive_replace import LockedFile, original_process_state, reject_reparse, sha, stat_identity, stream_sha, verify_locked_archive
from storage_inventory import frozen_roots, inventory, resource_observation, utc
from admission import LIMITS
import bench
HELPERS=('archive_replace.py','storage_inventory.py','admission.py','bench.py','helpers.py')

def read(path): return json.loads(Path(path).read_text('utf-8-sig'))
def save(path,value):
    path=Path(path)
    if path.exists(): raise FileExistsError('Preserve prior result')
    temporary=path.with_name(path.name+'.new')
    with temporary.open('x',encoding='utf-8') as out:
        json.dump(value,out,ensure_ascii=True,indent=2)
        out.write('\n')
        out.flush(); os.fsync(out.fileno())
    temporary.rename(path)

def guard():
    host=resource_observation(BASE)
    if host['available_memory_bytes']<LIMITS['memory_floor_bytes'] or host['disk_free_bytes']<LIMITS['disk_floor_bytes']:
        raise RuntimeError('Original live host resource floor denied')

def checked_scope(execute):
    proposal=read(WORK/'PROPOSAL-all.json'); review=read(WORK/'INDEPENDENT-REVIEW.json')
    auth=read(WORK/'AUTHORIZATION.json')
    if review.get('accepted_lossless_preparation') is not True or review.get('proposal',{}).get('sha256')!=sha(WORK/'PROPOSAL-all.json'):
        raise RuntimeError('Independent lossless-copy acceptance missing or stale')
    if (auth.get('status')!='goal_owner_delegated_exact_scope' or auth.get('delegation_authorized') is not True
        or auth.get('selected_action')!='replace_only_manifested_originals_with_verified_gzip'
        or auth.get('proposal_sha256')!=sha(WORK/'PROPOSAL-all.json')
        or auth.get('lossless_review_required') is not True
        or not auth.get('original_question') or not auth.get('interpretation')):
        raise RuntimeError('Exact user delegation, choice and proposal/review binding required')
    if execute:
        code=read(WORK/'APPLY-CODE-REVIEW.json')
        if code.get('accepted') is not True or code.get('script_sha256')!=sha(Path(__file__)) or code.get('authorization_sha256')!=sha(WORK/'AUTHORIZATION.json'):
            raise RuntimeError('Exact independent execution-code acceptance required')
        if code.get('helper_sha256')!={name:sha(BASE/name) for name in HELPERS}:
            raise RuntimeError('Execution helper source changed after review')
    if proposal.get('originals_removed')!=0 or proposal.get('all_full_roundtrips_verified') is not True:
        raise RuntimeError('Original copies-only proposal incomplete')
    expected={
        (BASE/'t-01a1a60b'/'b3'/'c064'/'nc'/'dependencies'/'qdrant-storage').resolve(strict=True): (WORK/'copies'/'db-01'/'manifest.json').resolve(strict=True),
        (BASE/'t-01a1a60b'/'b3'/'c064'/'nt'/'dependencies'/'qdrant-storage').resolve(strict=True): (WORK/'copies'/'db-02'/'manifest.json').resolve(strict=True),
        (BASE/'t-01a1a514'/'d1'/'c064'/'nt'/'dependencies'/'qdrant-storage').resolve(strict=True): (WORK/'extra-copies'/'db-01'/'manifest.json').resolve(strict=True)}
    if auth.get('lossless_review_sha256')!=sha(WORK/'INDEPENDENT-REVIEW.json'):
        raise RuntimeError('Exact independent preparation review binding missing')
    if auth.get('restore_map_sha256')!=sha(WORK/'RESTORE-MAP-proposed.json'):
        raise RuntimeError('Exact restore mapping binding missing')
    groups, entries, roots=[],[],[]
    for group in proposal['groups']:
        manifest_path=Path(group['manifest_path']).resolve(strict=True)
        folder=manifest_path.parent; manifest=read(manifest_path)
        if group.get('manifest_sha256')!=sha(manifest_path):
            raise RuntimeError('Proposal manifest binding changed')
        if auth.get('manifest_sha256',{}).get(str(manifest_path))!=sha(manifest_path):
            raise RuntimeError('Exact manifest changed')
        root=Path(group['source_root']).resolve(strict=True); reject_reparse(root)
        if root not in expected or manifest_path!=expected[root]:
            raise RuntimeError('Only the exact three delegated DB root/manifest pairs are permitted')
        if manifest['source_root']!=str(root) or manifest['restore_root']!=str(root) or manifest['files']!=len(manifest['entries']):
            raise RuntimeError('Root/restore/population mismatch')
        if sha(Path(manifest['closure_source']))!=manifest['closure_sha256']:
            raise RuntimeError('Retained stack closure changed')
        for producer in manifest['original_producers']:
            state=original_process_state(producer['pid'],producer['create_time'])['state']
            if state not in ('original_exited','pid_absent_original_exited','pid_reused_original_exited'):
                raise RuntimeError('An exact historical producer is live or uncertain')
        for entry in manifest['entries']:
            source=Path(entry['source']); archive=Path(entry['archive'])
            if not source.is_absolute() or not archive.is_absolute() or source.resolve(strict=True)!=source or archive.resolve(strict=True)!=archive:
                raise RuntimeError('Resolved absolute ordinary paths required')
            reject_reparse(source); reject_reparse(archive)
            relative=source.relative_to(root)
            if (str(source)!=entry['restore'] or relative.as_posix()!=entry['relative']
                or archive!=folder/'files'/(relative.as_posix()+'.gz')
                or archive.stat().st_nlink!=1 or stat_identity(source)!=entry['source_identity']):
                raise RuntimeError('Exact source/archive/restore/file identity binding mismatch')
            entries.append(entry)
        roots.append(str(root)); groups.append(manifest)
    names=[row['source'] for row in entries]
    if len(groups)!=3 or len(entries)!=187 or len({os.path.normcase(p) for p in names})!=187 or set(map(Path,roots))!=set(expected):
        raise RuntimeError('Only exact three Goal-owned roots and187 unique files authorized')
    restore=read(WORK/'RESTORE-MAP-proposed.json')
    if restore.get('executed') is not False or restore.get('proposal_sha256')!=sha(WORK/'PROPOSAL-all.json') or restore.get('entries')!=entries:
        raise RuntimeError('Complete unexecuted restore map differs from the exact manifests')
    digest=hashlib.sha256('\n'.join(sorted(names)).encode('utf-8')).hexdigest()
    if roots!=auth.get('source_roots') or digest!=auth.get('source_list_sha256'):
        raise RuntimeError('Authorization scope differs from exact manifests')
    for name,digest in proposal['protected_sha256'].items():
        if sha(Path(name))!=digest: raise RuntimeError('Protected control source changed')
    return proposal,entries,groups

def run(execute=False):
    if execute and any((WORK/name).exists() for name in ('APPLY-RESULT.json','APPLY-RESULT.json.new','APPLY-FAILURE.json','applied-files.jsonl')):
        raise FileExistsError('Never overwrite or automatically resume a prior apply')
    proposal,entries,groups=checked_scope(execute)
    stock=inventory(frozen_roots(BASE/'constraints-audit.json'))
    reserve=LIMITS['audit_reserve_bytes']+LIMITS['finish_reserve_bytes']+16*1024**2
    guard()
    if stock['errors'] or stock['gate_bytes']+reserve>=LIMITS['aggregate_early_bytes']:
        raise RuntimeError('Original24GiB early line including full reserves denied')
    protected={name:sha(Path(name)) for name in proposal['protected_sha256']}
    ledger=sha(BASE/'load-ledger.jsonl'); changed=[]; attempted=[]
    controls=[Path(__file__),BASE/'load-ledger.jsonl',*[BASE/name for name in HELPERS],
        *[WORK/name for name in ('PROPOSAL-all.json','INDEPENDENT-REVIEW.json','AUTHORIZATION.json','RESTORE-MAP-proposed.json')],
        *[Path(name) for name in proposal['protected_sha256']],
        *[Path(group['manifest_path']) for group in proposal['groups']],
        *[Path(group['closure_source']) for group in groups]]
    if execute: controls.append(WORK/'APPLY-CODE-REVIEW.json')
    control_hashes={str(path):sha(path) for path in controls}
    # Validate every file and complete gzip before the first disposition call.
    with ExitStack() as stack:
        # Pin every control/authorization/helper/closure record through all dispositions.
        for path in controls:
            handle=stack.enter_context(LockedFile(path,delete=False))
            if stream_sha(handle.stream,guard)[0]!=control_hashes[str(path)]:
                raise RuntimeError('Control source changed before lock')
        handles=[]
        for entry in entries:
            handle=stack.enter_context(LockedFile(entry['source'],delete=execute))
            if stat_identity(Path(entry['source']))!=entry['source_identity']:
                raise RuntimeError('Original changed before exclusive lock')
            digest,count=stream_sha(handle.stream,guard)
            if (digest,count)!=(entry['source_sha256'],entry['source_bytes']):
                raise RuntimeError('Original full SHA/length mismatch')
            archive=stack.enter_context(LockedFile(entry['archive'],delete=False))
            verify_locked_archive(entry,archive,guard)
            handles.append(handle)
        if not execute:
            return {'checked':True,'originals_removed':0,'files':len(entries),'all_hashes_verified':True}
        try:
            if any(sha(Path(path))!=digest for path,digest in control_hashes.items()):
                raise RuntimeError('Fresh first-disposition control binding failed')
            with (WORK/'applied-files.jsonl').open('x',encoding='utf-8') as journal:
                for entry,handle in zip(entries,handles,strict=True):
                    guard()
                    intent={'at_utc':utc(),'event':'delete_intent','source':entry['source'],'archive':entry['archive'],
                        'source_sha256':entry['source_sha256'],'restore':entry['restore']}
                    journal.write(json.dumps(intent,ensure_ascii=True)+'\n'); journal.flush(); os.fsync(journal.fileno())
                    attempted.append(entry['source'])
                    # Native disposition acts on this already verified handle, never a shell path.
                    handle.mark_delete()
                    handle.stream.close()
                    try:
                        Path(entry['source']).lstat()
                    except FileNotFoundError:
                        pass
                    else:
                        raise RuntimeError('Source disappearance not confirmed')
                    changed.append(entry['source'])
                    journal.write(json.dumps({'at_utc':utc(),'event':'delete_confirmed','source':entry['source'],'archive':entry['archive'],
                        'source_sha256':entry['source_sha256'],'restore':entry['restore']},ensure_ascii=True)+'\n')
                    journal.flush(); os.fsync(journal.fileno())
            if sha(BASE/'load-ledger.jsonl')!=ledger or any(sha(Path(p))!=h for p,h in protected.items()):
                raise RuntimeError('Protected control or ledger changed during apply')
            final=inventory(frozen_roots(BASE/'constraints-audit.json'))
            guard()
            if final['errors'] or final['gate_bytes']+reserve>=LIMITS['aggregate_early_bytes']:
                raise RuntimeError('Final inventory or original24GiB resource gate failed')
            result={'state':'complete','at_utc':utc(),'removed_count':len(changed),'selected_files':187,
                'all_verified_gzip_copies_retained':True,'original_directories_retained':True,
                'recursive_operations':False,'ledger_unchanged':True,'protected_controls_unchanged':True,
                'inventory_before':stock,'inventory_after':final,'pure_load_seconds_added':0,
                'formal_pairs_added':0,'new_load_admitted':False,'authorization_sha256':sha(WORK/'AUTHORIZATION.json')}
            save(WORK/'APPLY-RESULT.json',result)
        except BaseException as error:
            failure={'state':'partial_failure','failure':repr(error),'confirmed_removed_count':len(changed),
                'confirmed_removed':changed,'attempted':attempted,
                'unconfirmed_disposition_paths':sorted(set(attempted)-set(changed)),
                'all_verified_gzip_copies_retained':True,'automatic_retry_authorized':False}
            print(json.dumps(failure,ensure_ascii=True),flush=True)
            save(WORK/'APPLY-FAILURE.json',failure)
            raise
    return {'state':'complete','removed_count':len(changed),'inventory_after_bytes':final['gate_bytes'],'new_load_admitted':False}

if __name__=='__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('action',choices=('check','apply'),default='check',nargs='?')
    parser.add_argument('--execute',action='store_true'); args=parser.parse_args()
    if args.execute!=(args.action=='apply'): raise SystemExit('Apply requires exact apply --execute')
    with bench.dispatch_guard('exact187_verified_three_goal_owned_db_representation_replacement'):
        print(json.dumps(run(args.execute)))
