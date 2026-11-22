"""Exact three closed probe DBs; lossless per-file gzip, prepare never removes."""
from __future__ import annotations
import argparse
from contextlib import ExitStack
import gzip
import hashlib
import os
from pathlib import Path, PurePosixPath
from ruamel.yaml import YAML

import bench
import probe_db_archive_001 as old
import probe_db_archive_001_revision2 as ledger_core
from archive_replace import LockedFile, reject_reparse, save, sha, stat_identity, stream_sha
from admission import LIMITS
from storage_inventory import allocated_file_bytes, utc

BASE = Path(__file__).resolve().parent
WORK_NAME = 'owned-probe-db-archive-002'
SCOPE = 'exact_three_closed_nt_failedmicro_successmicro_storage_trees_only'
PROBES = ('qdrant-func-probe-0002', 'gateway-l3-probe-00001', 'gateway-l3-probe-00002')
CASES = ('nt', 'nc', 'nc')
ROOTS = tuple(f'{p}/{c}/dependencies/qdrant-storage' for p,c in zip(PROBES,CASES))
COUNTS = (29, 63, 76)
MIB = 1024**2
ARCHIVE_CAP, METADATA_CAP = 192*MIB, 8*MIB
RESERVE = ARCHIVE_CAP+METADATA_CAP+LIMITS['audit_reserve_bytes']+LIMITS['finish_reserve_bytes']
IMPLEMENTATIONS = ('probe_db_archive_002.py', 'test_probe_db_archive_002.py',
                   'probe_db_archive_001_revision2.py', *old.IMPLEMENTATIONS)


def work_path(base):
    base = Path(base).resolve(strict=True)
    reject_reparse(base)
    return base/WORK_NAME


def closure(base):
    observations = []
    for index,(probe,case,relative) in enumerate(zip(PROBES,CASES,ROOTS)):
        root, source = base/probe, base/relative
        config = root/case/'dependencies/qdrant.yaml'
        cfg = YAML(typ='safe').load(config.read_text(encoding='utf-8'))
        if cfg['storage']['storage_path'] != str(source):
            raise RuntimeError('Qdrant YAML is not the exact authorized storage path')
        if index == 0:
            result = old.read(root/'probe-result.json')
            receipt = old.read(root/case/'case-result.json')
            if (result.get('all_owned_processes_closed') is not True or receipt.get('closed') is not True
                    or receipt.get('storage_path') != str(source) or receipt.get('case') != case
                    or receipt.get('config') != {'path':str(config),'sha256':sha(config),'bytes':config.stat().st_size}):
                raise RuntimeError('Closed nt config/result identity mismatch')
            processes = receipt.get('processes',[])
            if (len(processes)!=1 or processes[0].get('name')!='qdrant'
                    or (receipt.get('pid'),receipt.get('create_time')) != (processes[0].get('pid'),processes[0].get('create_time'))):
                raise RuntimeError('nt exact producer identity is incomplete')
        else:
            result = old.read(root/'result.json')
            processes = result.get('processes',[])
            owned = result.get('final_resource',{}).get('own',{}).get('roots',[])
            if (result.get('all_owned_closed') is not True or result.get('passed') is not (index==2)
                    or len(processes)!=5 or {p.get('name') for p in processes}!={'qdrant','embedding','reranker','mock','gateway'}
                    or len({(p.get('pid'),p.get('create_time')) for p in processes})!=5
                    or len(owned)!=1 or owned[0].get('root')!=str(root)):
                raise RuntimeError('Micro result/owned root/closed process population mismatch')
            for process in processes:
                directory = root/case/'dependencies' if process['name'] in ('qdrant','embedding','reranker') else root/'batches/acquire-control-2ms/native'
                if process.get('directory') != str(directory):
                    raise RuntimeError('Micro process directory differs from the frozen result root')
            lifecycle = [old.json.loads(line) for line in (root/case/'lifecycle.jsonl').read_text(encoding='utf-8').splitlines()]
            prepared = [r for r in lifecycle if r.get('event')=='PROCESS_PREPARED' and r.get('name')=='qdrant']
            if len(prepared)!=1 or prepared[0].get('argv',[])[-2:]!=['--config-path',str(config)]:
                raise RuntimeError('Actual Qdrant launch config is not this exact YAML')
            closed = old.read(root/'batches/acquire-control-2ms/native/closed.json')
            exits = closed.get('process_exits',[])
            if len(exits)!=2 or {r.get('name') for r in exits}!={'gateway','mock'}:
                raise RuntimeError('Micro native closure incomplete')
            for native in exits:
                repeated = [r for r in lifecycle if r.get('event')=='PROCESS_STOPPED'
                    and (r.get('name'),r.get('pid'),r.get('create_time'))==(native.get('name'),native.get('pid'),native.get('create_time'))]
                if len(repeated)!=1 or any(repeated[0].get(k)!=native.get(k) for k in
                        ('exit_code','forced','surviving_owned_pids','unknown_owned_pids','ctrl_break_helper_exit')):
                    raise RuntimeError('Repeated lifecycle/native stop states disagree or identity is ambiguous')
            stops = [r for r in lifecycle if r.get('event')=='PROCESS_STOPPED'
                     and r.get('name') in ('qdrant','embedding','reranker')]+exits
            for process in processes:
                matched = [r for r in stops if r.get('name')==process['name'] and r.get('pid')==process.get('pid')
                           and r.get('create_time')==process.get('create_time') and r.get('exit_code') is not None
                           and not r.get('surviving_owned_pids') and not r.get('unknown_owned_pids')]
                if len(matched)!=1:
                    raise RuntimeError('Exact micro producer has no unique fully closed stop receipt')
        states = []
        for process in processes:
            if process.get('stopped') is not True:
                raise RuntimeError('An owned producer is not closed')
            state = old.original_process_state(process['pid'],process['create_time'])
            if state['state'] not in ('original_exited','pid_absent_original_exited','pid_reused_original_exited'):
                raise RuntimeError('An exact producer is live or unknown')
            states.append({'producer':process,'current_original_process_observation':state})
        observations.append({'probe':probe,'source_root':str(source),'config_sha256':sha(config),'closed_producers':states})
    return observations


def protected_bindings(base):
    result = {}
    selected = [base/r for r in ROOTS]
    for probe in PROBES:
        for name in old.tree(base/probe)['files']:
            path = Path(name)
            if not any(root in path.parents for root in selected):
                result[name] = sha(path)
    for relative in ('constraints-audit.json','budget-inheritance.json',
                     'owned-probe-db-archive-001/plan.json','owned-probe-db-archive-001/restore-map.json',
                     'owned-probe-db-archive-001/revision-002/plan-revision.json'):
        path = base/relative
        if path.is_file():
            result[str(path)] = sha(path)
    return result


def verify_protected(plan):
    for path,digest in plan['protected_sha256'].items():
        if sha(path)!=digest:
            raise RuntimeError('Protected original probe byte/provenance changed: '+path)


def exact_plan(base,plan):
    work = work_path(base)
    if (plan.get('scope')!=SCOPE or plan.get('source_roots')!=[str(base/r) for r in ROOTS]
            or len(plan.get('archives',[]))!=sum(COUNTS)
            or plan.get('prefix')!=str(work/'ledger-prefix.jsonl')
            or set(plan.get('implementation_sha256',{}))!=set(IMPLEMENTATIONS)):
        raise RuntimeError('Plan is not the exact three storage trees / 168 members')
    for name,digest in plan['implementation_sha256'].items():
        if sha(base/name)!=digest:
            raise RuntimeError('Frozen scope/helper implementation changed')
    counts,seen,parents = [0,0,0],set(),{str(base/r) for r in ROOTS}
    for index,row in enumerate(plan['archives']):
        ri,member = row['root_index'],row['member']
        pure = PurePosixPath(member)
        if (ri not in (0,1,2) or not member or pure.is_absolute() or '\\' in member or ':' in member
                or any(p in ('','.','..') for p in member.split('/'))):
            raise RuntimeError('Unsafe storage member/traversal')
        root = base/ROOTS[ri]
        source = root/Path(*pure.parts)
        if (row['source']!=str(source) or row['source'] in seen
                or row['archive']!=str(work/'archives'/f'{index:03d}.gz')):
            raise RuntimeError('Source/archive outside exact frozen path map')
        seen.add(row['source']);counts[ri]+=1
        parents.update(str(p) for p in source.parents if p==root or root in p.parents)
    directories = plan['directories']
    if (tuple(counts)!=COUNTS or sum(r['source_bytes'] for r in plan['archives'])>ARCHIVE_CAP
            or directories!=sorted(set(directories)) or not parents.issubset(directories)
            or any(not Path(p).is_absolute() or '..' in Path(p).parts
                   or not any(Path(p)==base/r or base/r in Path(p).parents for r in ROOTS) for p in directories)):
        raise RuntimeError('Unexpected member count/size or unsafe directory map')


def prepare(base=BASE,guard=None):
    base = Path(base).resolve(strict=True)
    guard = guard or old.core.Guard(base,reserve=RESERVE)
    work = work_path(base)
    if work.exists():
        raise FileExistsError('Preparation exists; retain all evidence')
    observations,protected = closure(base),protected_bindings(base)
    trees = [old.tree(base/r) for r in ROOTS]
    if tuple(len(t['files']) for t in trees)!=COUNTS:
        raise RuntimeError('Original population differs from frozen 29+63+76')
    nt = old.read(base/PROBES[0]/CASES[0]/'case-result.json')
    nt_files = {r['path']:r for r in nt['file_manifest'] if base/ROOTS[0] in Path(r['path']).parents}
    if set(nt_files)!=set(trees[0]['files']):
        raise RuntimeError('nt closure manifest coverage differs from exact storage tree')
    rows = []
    for ri,snapshot in enumerate(trees):
        for source in snapshot['files']:
            identity = stat_identity(source)
            allocated,links = allocated_file_bytes(source)
            if identity['links']!=1 or links!=1:
                raise RuntimeError('Unknown source hardlink alias')
            expected = nt_files[source] if ri==0 else None
            if expected and expected['bytes']!=identity['bytes']:
                raise RuntimeError('nt bytes differ from original closure manifest')
            rows.append({'source':source,'root_index':ri,'member':Path(source).relative_to(base/ROOTS[ri]).as_posix(),
                'source_stat_before':identity,'source_bytes':identity['bytes'],'source_allocated_bytes':allocated,
                'source_close_sha256':expected['sha256'] if expected else None})
    if sum(r['source_bytes'] for r in rows)>ARCHIVE_CAP:
        raise RuntimeError('Decoded source resource bound exceeded')
    work.mkdir();(work/'archives').mkdir()
    state = {'state':'preparing_originals_retained','at_utc':utc(),'completed_archives':[]}
    save(work/'preparation-state.json',state)
    try:
        with LockedFile(base/'load-ledger.jsonl',delete=False) as ledger,ExitStack() as stack:
            prefix = ledger_core.read_ledger(ledger)
            prefix_sha = hashlib.sha256(prefix).hexdigest()
            before = ledger_core.validate_ledger(prefix,prefix,prefix_sha,bench_total=bench.charged())
            with (work/'ledger-prefix.jsonl').open('xb') as stream:
                stream.write(prefix);stream.flush();os.fsync(stream.fileno())
            handles = [stack.enter_context(LockedFile(r['source'],delete=True)) for r in rows]
            for index,(row,locked) in enumerate(zip(rows,handles)):
                old.core.verify_source_identity(row)
                row['source_sha256'],size = stream_sha(locked.stream,guard)
                if size!=row['source_bytes'] or (row['source_close_sha256'] is not None and row['source_sha256']!=row['source_close_sha256']):
                    raise RuntimeError('Source byte/hash stability or nt closure SHA mismatch')
                archive = work/'archives'/f'{index:03d}.gz'
                building = archive.with_suffix('.gz.building')
                locked.stream.seek(0)
                with building.open('xb') as raw:
                    with gzip.GzipFile(filename='',mode='wb',fileobj=raw,compresslevel=6,mtime=0) as encoded:
                        while chunk:=locked.stream.read(MIB):
                            guard();encoded.write(chunk)
                            if raw.tell()+sum(r['archive_bytes'] for r in state['completed_archives'])>ARCHIVE_CAP:
                                raise RuntimeError('Archive cap reached; retain originals')
                    raw.flush();os.fsync(raw.fileno())
                row.update(archive=str(building),archive_sha256=sha(building),archive_bytes=building.stat().st_size)
                old.verify_archive(row,guard)
                old.core.verify_source(row,locked,guard)
                building.rename(archive);row['archive']=str(archive)
                state['completed_archives'].append(dict(row));save(work/'preparation-state.json',state)
            plan = {'schema':'owned_three_closed_probe_db_archives_v1','scope':SCOPE,'at_utc':utc(),
                'source_roots':[str(base/r) for r in ROOTS],'archives':rows,
                'directories':sorted(p for t in trees for p in t['directories']),
                'closure_observations':observations,'protected_sha256':protected,
                'implementation_sha256':{n:sha(base/n) for n in IMPLEMENTATIONS},
                'prefix':str(work/'ledger-prefix.jsonl'),'prefix_bytes':len(prefix),'prefix_sha256':prefix_sha,
                'ledger_observation':before,'archive_cap_bytes':ARCHIVE_CAP,'metadata_cap_bytes':METADATA_CAP,
                'full_preparation_reserve_bytes':RESERVE,'source_logical_bytes':sum(r['source_bytes'] for r in rows),
                'source_allocated_bytes':sum(r['source_allocated_bytes'] for r in rows),
                'archive_bytes':sum(r['archive_bytes'] for r in rows),
                'original_closure_file_sha_coverage':{'available':COUNTS[0],'total':sum(COUNTS),
                    'limitation':'The two micro results recorded no per-file SHA; their139 members are newly full-hashed under stable exclusive handles, not falsely attributed to an older manifest.'},
                'policy':'Only exact168 DB members. Preserve directories and all non-DB/failed evidence. Reuse immutable-prefix legal-append accounting and complete gzip/source/exclusive late-alias checks. No source removed by prepare; no process or load started.'}
            exact_plan(base,plan);old.verify_tree(plan);verify_protected(plan)
            after = ledger_core.validate_ledger(ledger_core.read_ledger(ledger),prefix,prefix_sha,bench_total=bench.charged())
            if after!=before:
                raise RuntimeError('Ledger changed during preparation')
            save(work/'restore-map.json',{'scope':SCOPE,'directories':plan['directories'],'archives':rows})
            save(work/'plan.json',plan)
        state.update(state='prepared_no_originals_removed',plan_sha256=sha(work/'plan.json'),restore_map_sha256=sha(work/'restore-map.json'))
        return plan
    except BaseException as error:
        state.update(state='stopped_preparation_originals_retained',failure=repr(error));raise
    finally:
        state.update(finished_at_utc=utc(),resource_observations=getattr(guard,'observations',[]))
        save(work/'preparation-state.json',state)


def load_plan(base,review=False):
    work = work_path(base);plan = old.read(work/'plan.json')
    exact_plan(base,plan);verify_protected(plan)
    if old.read(work/'restore-map.json')!={'scope':SCOPE,'directories':plan['directories'],'archives':plan['archives']}:
        raise RuntimeError('Durable restore map changed')
    prefix = (work/'ledger-prefix.jsonl').read_bytes()
    if len(prefix)!=plan['prefix_bytes'] or hashlib.sha256(prefix).hexdigest()!=plan['prefix_sha256']:
        raise RuntimeError('Immutable ledger prefix changed')
    if (work/'apply-state.json').exists():
        state = old.read(work/'apply-state.json')
        if state['plan_sha256']!=sha(work/'plan.json') or state['restore_map_sha256']!=sha(work/'restore-map.json'):
            raise RuntimeError('Application-bound plan/map changed')
    if review:
        accepted = old.read(work/'independent-review.json')
        if (accepted.get('accepted') is not True or accepted.get('scope')!=SCOPE
                or accepted.get('plan_sha256')!=sha(work/'plan.json')
                or accepted.get('script_sha256')!=sha(base/'probe_db_archive_002.py')):
            raise RuntimeError('Fresh exact-scope independent acceptance required')
    return plan,prefix


def apply(base=BASE,guard=None,checkpoint=lambda stage,row:None):
    base = Path(base).resolve(strict=True)
    guard = guard or old.core.Guard(base,reserve=METADATA_CAP+LIMITS['audit_reserve_bytes']+LIMITS['finish_reserve_bytes'])
    work=work_path(base);plan,prefix=load_plan(base,review=True)
    if (work/'apply-state.json').exists():
        raise RuntimeError('Application attempted already; retain state and restore exact members')
    closure(base);old.verify_tree(plan)
    with LockedFile(base/'load-ledger.jsonl',delete=False) as ledger:
        before=ledger_core.validate_ledger(ledger_core.read_ledger(ledger),prefix,plan['prefix_sha256'],bench_total=bench.charged())
        state={'state':'map_and_append_only_ledger_verified','at_utc':utc(),'completed':[],
            'plan_sha256':sha(work/'plan.json'),'restore_map_sha256':sha(work/'restore-map.json'),
            'review_sha256':sha(work/'independent-review.json'),'ledger_before':before}
        save(work/'apply-state.json',state)
        try:
            with ExitStack() as stack:
                handles=[stack.enter_context(LockedFile(r['source'],delete=True)) for r in plan['archives']]
                for row,handle in zip(plan['archives'],handles):
                    old.core.verify_source(row,handle,guard);old.verify_archive(row,guard)
                for row,handle in zip(plan['archives'],handles):
                    guard();old.verify_tree(plan,state['completed'])
                    with LockedFile(row['archive']) as archive:
                        old.core.verify_source(row,handle,guard);old.verify_locked_archive(row,archive,guard)
                        state.update(state='pending_single_source',pending=row['source']);save(work/'apply-state.json',state)
                        checkpoint('before_delete',row);old.core.mark_exact_single_source(row,handle);handle.stream.close()
                    checkpoint('after_delete',row)
                    if Path(row['source']).exists():raise RuntimeError('Original remains after delete handle close')
                    state['completed'].append(row['source']);state.pop('pending',None);save(work/'apply-state.json',state)
            old.verify_tree(plan,state['completed']);state['state']='complete_exact_three_storage_trees_archived'
        except BaseException as error:
            state.update(state='stopped_partial_restore_available',failure=repr(error));raise
        finally:
            try:
                verify_protected(plan)
                after=ledger_core.validate_ledger(ledger_core.read_ledger(ledger),prefix,plan['prefix_sha256'],bench_total=bench.charged())
                state.update(ledger_after=after,ledger_unchanged_by_archive=after==before,protected_nonledger_unchanged=True)
                if after!=before:raise RuntimeError('Ledger changed during archive operation')
            except BaseException as error:
                state.update(state='stopped_protected_or_ledger_change',protection_error=repr(error))
            state['finished_at_utc']=utc();save(work/'apply-state.json',state)
    if state['state']!='complete_exact_three_storage_trees_archived':raise RuntimeError('Archive operation did not complete')
    return state


def restore(base,source_name,guard=None):
    base=Path(base).resolve(strict=True);plan,prefix=load_plan(base);source=base/source_name
    matches=[r for r in plan['archives'] if Path(r['source'])==source]
    if len(matches)!=1:raise RuntimeError('Restore source outside exact168 whitelist')
    row=matches[0]
    guard=guard or old.core.Guard(base,reserve=row['source_bytes']+METADATA_CAP+LIMITS['audit_reserve_bytes']+LIMITS['finish_reserve_bytes'])
    reject_reparse(source.parent)
    if source.exists():
        reject_reparse(source)
        if (sha(source),source.stat().st_size)!=(row['source_sha256'],row['source_bytes']):raise FileExistsError('Existing different source is never overwritten')
        return {'state':'already_present_verified','source':str(source)}
    pending=source.with_name(source.name+'.probe-db-restore.pending')
    record={'state':'pending_exact_restore','source':str(source),'at_utc':utc()}
    journal=work_path(base)/f"restore-{plan['archives'].index(row):03d}.json";save(journal,record)
    try:
        with LockedFile(row['archive']) as archive:
            old.verify_locked_archive(row,archive,guard);archive.stream.seek(0)
            digest,size=hashlib.sha256(),0
            with pending.open('xb') as output,gzip.GzipFile(fileobj=archive.stream,mode='rb') as decoded:
                while chunk:=decoded.read(MIB):
                    guard();size+=len(chunk)
                    if size>row['source_bytes']:raise RuntimeError('Restore exceeds frozen decoded bound')
                    output.write(chunk);digest.update(chunk)
                output.flush();os.fsync(output.fileno())
            if (digest.hexdigest(),size)!=(row['source_sha256'],row['source_bytes']):raise RuntimeError('Restored full SHA/length mismatch')
            os.link(pending,source)
            with LockedFile(pending,delete=True) as owned:owned.mark_delete()
        if (sha(source),source.stat().st_size)!=(row['source_sha256'],row['source_bytes']):raise RuntimeError('Installed restored source mismatch')
        record['state']='restored_exact_bytes';return record
    except BaseException as error:
        record.update(state='stopped_restore_partial_retained',failure=repr(error));raise
    finally:save(journal,record)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=('prepare','review','apply','restore'))
    parser.add_argument('--execute',action='store_true');parser.add_argument('--source')
    args=parser.parse_args()
    if args.action=='apply' and not args.execute:raise SystemExit('Fresh independent acceptance and explicit root execute required')
    if args.action=='restore' and not args.source:raise SystemExit('One exact --source required')
    if args.action=='review':
        plan,prefix=load_plan(BASE);print(old.json.dumps({'scope':SCOPE,'plan_sha256':sha(work_path(BASE)/'plan.json'),'no_mutation':True}))
    else:
        with bench.dispatch_guard(WORK_NAME+'-'+args.action):
            result=prepare() if args.action=='prepare' else apply() if args.action=='apply' else restore(BASE,args.source)
            print(old.json.dumps({'state':result.get('state','prepared_no_originals_removed'),'scope':SCOPE,'plan_sha256':sha(work_path(BASE)/'plan.json')}))
