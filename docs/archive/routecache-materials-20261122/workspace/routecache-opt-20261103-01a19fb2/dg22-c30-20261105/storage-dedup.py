"""Exact51 same-byte hardlinks. Prepare is read-only for every original file.

Apply additionally requires an independent hash-bound acceptance and --execute.
No unique payload, source, runtime asset, limit, ledger, or result is removed.
"""
from pathlib import Path
from contextlib import contextmanager
import argparse
import hashlib
import json
import msvcrt
import os
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
BASE = HERE.parent
sys.path.insert(0,str(BASE))
import psutil
import owned_build_storage as core
from archive_replace import LockedFile, reject_reparse, save, sha, stat_identity, stream_sha
from admission import LIMITS
from storage_inventory import frozen_roots, inventory, utc

SCOPE = 'owned_exact51_samepath_sameSHA_hardlinks'
WHITELIST = HERE/'storage-dedup-whitelist.json'
WHITELIST_SHA = 'e87db24901fab1a3a1ace93513333f33319b61e7f9a963ac62272e439459b3ad'
WORK = HERE/'storage-dedup-001'
RESERVE = 8*1024**2+LIMITS['audit_reserve_bytes']+LIMITS['finish_reserve_bytes']


def read(path):
    return json.loads(Path(path).read_text('utf-8'))


def owned(relative):
    rel = Path(relative)
    if rel.is_absolute() or '..' in rel.parts:
        raise ValueError('Only literal ROOT-relative whitelist paths')
    path = BASE/rel
    cursor = path
    while cursor != BASE:
        if cursor.exists():
            reject_reparse(cursor)
        cursor = cursor.parent
    reject_reparse(BASE)
    if not path.resolve().is_relative_to(BASE.resolve()):
        raise ValueError('Path escapes exact evidence ROOT')
    return path


def literal_rows():
    if sha(WHITELIST) != WHITELIST_SHA:
        raise RuntimeError('Exact51 whitelist bytes changed')
    data = read(WHITELIST)
    if data['scope'] != SCOPE or Path(data['root']).resolve() != BASE.resolve() or len(data['rows']) != 51:
        raise RuntimeError('Whitelist scope/count/root mismatch')
    if len({r['source'] for r in data['rows']}) != 51:
        raise RuntimeError('Repeated source in exact51')
    return data['rows']


def validate_row(row):
    s,c = row['source_stat_before'],row['canonical_stat']
    if s['links'] != 1 or s['device'] != c['device'] or s['inode'] == c['inode']:
        raise RuntimeError('Source must be a distinct, single-link, same-volume file')


@contextmanager
def dispatch_lock():
    with (BASE/'dispatch.global.lock').open('r+b') as lock:
        lock.seek(0)
        msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        try:
            if read(BASE/'dispatch-owner.json').get('state') != 'closed':
                raise RuntimeError('Another dispatch owner is not closed; no takeover')
            yield
        finally:
            lock.seek(0)
            msvcrt.locking(lock.fileno(),msvcrt.LK_UNLCK,1)


def process_witness(rows):
    ids = {(v['device'],v['inode']) for row in rows for v in (row['source_stat_before'],row['canonical_stat'])}
    matches = []
    for process in psutil.process_iter(['pid','name','exe','create_time']):
        try:
            info = process.info
            if (info['name'] or '').lower() in ('aiperf.exe','go.exe','compile.exe','link.exe'):
                raise RuntimeError('Concurrent load/build process; do not interfere')
            if info.get('exe'):
                stat = Path(info['exe']).stat()
                if (stat.st_dev,stat.st_ino) in ids:
                    matches.append({k:info[k] for k in ('pid','name','exe','create_time')})
        except (OSError,psutil.NoSuchProcess,psutil.AccessDenied):
            continue
    if matches:
        raise RuntimeError('A selected executable FileID is live')
    return {'selected_live_FileIDs':matches,'dispatch_owner_closed':True,
            'exclusive_handles_also_required':True,'no_process_stopped':True}


def bindings():
    protected = {}
    for folder in (HERE,BASE/'scheduler-followup-20261105/native-dg22'):
        plan = read(folder/'plan.json')
        for path,digest in plan['files'].items():
            if sha(path) != digest:
                raise RuntimeError('Existing frozen experiment file changed: '+path)
            protected[path] = digest
        protected[str(folder/'plan.json')] = sha(folder/'plan.json')
    for name in ('load-ledger.jsonl','OWNERSHIP.md'):
        protected[str(BASE/name)] = sha(BASE/name)
    runtime = read(HERE/'candidate-runtime.json')
    for item in runtime.values():
        assert sha(item['path']) == item['sha256']
        protected[item['path']] = item['sha256']
    return protected


def unchanged(plan):
    for path,digest in plan['protected_sha256'].items():
        if sha(path) != digest:
            raise RuntimeError('Frozen source/result/input/runtime/ledger bytes changed: '+path)


def exact_plan(plan):
    expected = [(str(owned(r['source'])),str(owned(r['canonical'])),r['sha256'],r['bytes']) for r in literal_rows()]
    got = [(r['source'],r['canonical'],r['source_sha256'],r['source_bytes']) for r in plan['hardlinks']]
    if plan.get('scope') != SCOPE or plan.get('archives') != [] or got != expected:
        raise RuntimeError('Plan is outside exact51 same-byte whitelist')
    for row in plan['hardlinks']:
        validate_row(row)
    for path,digest in plan['implementation_sha256'].items():
        if sha(path) != digest:
            raise RuntimeError('Storage implementation changed after preparation')


def prepare():
    if WORK.exists():
        raise FileExistsError('Retain existing preparation; no replacement')
    with dispatch_lock():
        guard = core.Guard(BASE,reserve=RESERVE)
        protected = bindings()
        rows = []
        for spec in literal_rows():
            source,canonical = owned(spec['source']),owned(spec['canonical'])
            expected = {'sha256':spec['sha256'],'bytes':spec['bytes']}
            row = core.file_info(source,expected,guard)
            target = core.file_info(canonical,expected,guard,single_link=False)
            row.update(canonical=str(canonical),canonical_stat=target['source_stat_before'])
            validate_row(row)
            if source.suffix == '.exe':
                proofs = [BASE/'round-005/candidate-v17.json',BASE/'round-004/candidate-v15.json']
                if any(read(p)['binary']['sha256'] != spec['sha256'] for p in proofs):
                    raise RuntimeError('Binary ownership receipt mismatch')
            else:
                proofs = [source.parent/'workload-audit.json',canonical.parent/'workload-audit.json']
                if any(spec['sha256'] not in p.read_text('utf-8') for p in proofs):
                    raise RuntimeError('Input ownership/source SHA audit missing')
            row['ownership_receipts'] = {str(p):sha(p) for p in proofs}
            protected.update(row['ownership_receipts'])
            rows.append(row)
        if len({(r['source_stat_before']['device'],r['source_stat_before']['inode']) for r in rows}) != 51:
            raise RuntimeError('Unknown source aliases; savings cannot be counted twice')
        witness = process_witness(rows)
        before = inventory(frozen_roots(BASE/'constraints-audit.json'))
        if before['errors']:
            raise RuntimeError('Incomplete inherited inventory')
        plan = {'schema':'C30_owned_exact51_hardlink_plan_v1','at_utc':utc(),'scope':SCOPE,
          'state':'prepared_no_originals_changed','hardlinks':rows,'archives':[],
          'implementation_sha256':{str(p):sha(p) for p in (Path(__file__),WHITELIST,HERE/'test-storage-dedup.py',
            BASE/'owned_build_storage.py',BASE/'archive_replace.py',BASE/'storage_inventory.py',BASE/'admission.py')},
          'protected_sha256':protected,'process_witness':witness,'inventory_before':before,
          'projected_saving_bytes':sum(r['source_bytes'] for r in rows),'projection_not_actual_reclaimed':True,
          'restore_policy':'Before each source replacement durable mapping+journal; restore missing path from immutable full-SHA canonical; never overwrite existing different bytes.',
          'metadata_limit':'Restoration preserves original paths and bytes, not original NTFS FileID/timestamps; hardlinks share canonical metadata.',
          'no_unique_payload_deleted':True,'all_original_paths_and_byte_SHA_preserved':True,
          'C30_forecast_limits_roots_unchanged':True,'new_load_charge_seconds':0}
        exact_plan(plan);unchanged(plan)
        WORK.mkdir()
        save(WORK/'restore-map.json',{'schema':'C30_exact51_restore_map_v1','hardlinks':rows,'archives':[]})
        save(WORK/'plan.json',plan)
        print(json.dumps({'prepared':True,'sources':51,'projected_saving_bytes':plan['projected_saving_bytes'],'applied':False}))


def reviewed():
    plan = read(WORK/'plan.json');review = read(WORK/'independent-review.json')
    exact_plan(plan)
    if (review.get('accepted') is not True or review.get('scope') != SCOPE or
        review.get('plan_sha256') != sha(WORK/'plan.json') or review.get('script_sha256') != sha(Path(__file__)) or
        read(WORK/'restore-map.json')['hardlinks'] != plan['hardlinks']):
        raise RuntimeError('Independent acceptance/mapping is absent or mismatched')
    unchanged(plan)
    return plan


def apply(execute=False):
    if execute is not True:
        raise RuntimeError('Apply requires explicit --execute and independent acceptance')
    with dispatch_lock():
        guard = core.Guard(BASE,reserve=RESERVE)
        plan = reviewed();process_witness(plan['hardlinks'])
        journal = WORK/'apply-state.json'
        if journal.exists():
            raise RuntimeError('Application already attempted; use durable restoration map')
        for row in plan['hardlinks']:
            with LockedFile(row['source'],delete=True) as source:
                core.verify_source(row,source,guard)
        state = {'state':'mapping_verified_before_replacement','started_at_utc':utc(),'completed':[],
                 'plan_sha256':sha(WORK/'plan.json'),'restore_map_sha256':sha(WORK/'restore-map.json')}
        save(journal,state)
        try:
            for row in plan['hardlinks']:
                guard()
                with core.canonical_locked(row,state,guard) as canonical:
                    if stream_sha(canonical.stream,guard) != (row['source_sha256'],row['source_bytes']):
                        raise RuntimeError('Canonical payload changed')
                    pending = Path(row['source']+'.owned-build-link.pending')
                    if pending.exists():
                        raise FileExistsError('Do not replace existing pending evidence')
                    with LockedFile(row['source'],delete=True) as source:
                        core.verify_source(row,source,guard)
                        os.link(row['canonical'],pending)
                        if stat_identity(pending)['inode'] != row['canonical_stat']['inode']:
                            raise RuntimeError('Pending link FileID mismatch')
                        state.update(state='pending_one_source',pending={**row,'kind':'hardlink','temp_link':str(pending)})
                        save(journal,state)
                        core.mark_exact_single_source(row,source)
                pending.rename(row['source'])
                with LockedFile(row['source']) as installed:
                    if stream_sha(installed.stream,guard) != (row['source_sha256'],row['source_bytes']):
                        raise RuntimeError('Installed link SHA/size mismatch')
                state['completed'].append({'kind':'hardlink','source':row['source'],'canonical':row['canonical']})
                state.pop('pending',None);save(journal,state)
            seen = set()
            for row in plan['hardlinks']:
                if row['canonical'] in seen:
                    continue
                seen.add(row['canonical'])
                # Includes all successful sources, including the final batch;
                # unexpected last-moment aliases are not silently accepted.
                with core.canonical_locked(row,state,guard) as canonical:
                    if stream_sha(canonical.stream,guard) != (row['source_sha256'],row['source_bytes']):
                        raise RuntimeError('Final canonical bytes changed')
            unchanged(plan)
            state.update(state='complete_exact51_samepath_sameSHA',protected_unchanged=True)
        except BaseException as error:
            state.update(state='stopped_partial_restore_available',failure=repr(error));raise
        finally:
            state['finished_at_utc']=utc();save(journal,state)
        after = inventory(frozen_roots(BASE/'constraints-audit.json'))
        if after['errors']:
            raise RuntimeError('Post-application inventory incomplete')
        save(WORK/'verification.json',{'passed':True,'sources':51,'protected_unchanged':True,
          'all_original_paths_and_byte_SHA_preserved':True,'inventory_after':after,
          'actual_gate_saving_bytes':plan['inventory_before']['gate_bytes']-after['gate_bytes'],
          'new_load_charge_seconds':0,'limits_forecast_roots_unchanged':True})


def restore(relative):
    with dispatch_lock():
        plan=read(WORK/'plan.json');exact_plan(plan)
        source=owned(relative)
        rows=[r for r in plan['hardlinks'] if Path(r['source'])==source]
        if len(rows)!=1:raise ValueError('Restore target outside exact51')
        row=rows[0]
        if source.exists():
            if sha(source)!=row['source_sha256']:raise FileExistsError('Existing different bytes; never overwrite')
            return {'state':'already_present_exact_bytes'}
        with LockedFile(row['canonical']) as canonical:
            if hashlib.file_digest(canonical.stream,'sha256').hexdigest()!=row['source_sha256']:
                raise RuntimeError('Restore canonical SHA mismatch')
            os.link(row['canonical'],source)
        if sha(source)!=row['source_sha256']:raise RuntimeError('Restored SHA mismatch')
        return {'state':'restored_exact_missing_path'}


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=('check','prepare','apply','restore'))
    parser.add_argument('--execute',action='store_true');parser.add_argument('--source')
    args=parser.parse_args()
    if args.action=='check':print(json.dumps({'exact_sources':len(literal_rows()),'applied':False}))
    elif args.action=='prepare':prepare()
    elif args.action=='apply':apply(args.execute)
    else:print(json.dumps(restore(args.source)))
