"""Exact user-authorized six-file archive. Preparation opens no source data."""
from pathlib import Path
import argparse, hashlib, importlib.util, json, os, platform, sys, time, uuid, zlib

HERE=Path(__file__).resolve().parent
SUITE=HERE.parent
BASE=SUITE.parent
FREEZE_SHA='9410d8b8e81fc10e1d2faee9521d7516654fd16fa306056b3ecef03c0070e6aa'
PROPOSAL_SHA='ab8af9cd3602a9be257552e065e785fa5b6d1f2c0d2e89a1f18173a4823bd6e0'
MAPPING_SHA='84ac6f0b32709839dbdcc6916db993557008f5c9a36dc638a0495ad7a4990871'
ENGINE_SHA='0de96e9ab3696aca2417be93d6f0188e3db6c861bdab1cad1dd05932f603d13b'
ENGINE=BASE/'c32-online-epochs-execution-20261106/archive-tool/archive_exact.py'
PROPOSAL=BASE/'c32-inventory-route-feasibility-20261106/space-proposal-6.json'
MAPPING=BASE/'c32-inventory-route-feasibility-20261106/proposed-restore-map-6.json'
CAP=64*1024**2
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def ident(p):return dict(path=str(p),bytes=Path(p).stat().st_size,sha256=sha(p))
def save(p,v):
    with Path(p).open('x',encoding='utf-8') as f:json.dump(v,f,ensure_ascii=False,indent=2);f.write('\n');f.flush();os.fsync(f.fileno())
def require(ok,message):
    if not ok:raise RuntimeError(message)
def pinned(p,digest):
    raw=Path(p).read_bytes();require(hashlib.sha256(raw).hexdigest()==digest,'Pinned input changed: '+str(p));return json.loads(raw)
def engine():
    require(sha(ENGINE)==ENGINE_SHA,'Tested original engine changed')
    spec=importlib.util.spec_from_file_location('_contract2_exact6_tested_engine',ENGINE);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
def runtime():
    r=read(BASE/'c32-online-epochs-space-plan-20261106/filesystem-and-runtime.json')
    require(platform.python_version()=='3.14.4' and zlib.ZLIB_RUNTIME_VERSION=='1.3.1.zlib-ng','Compression version drift')
    require(Path(sys.executable).resolve()==Path(r['compression_runtime']['path']).resolve(),'Compression executable drift')
    for name in ('compression_runtime','python_runtime_dll'):require(ident(Path(r[name]['path']))==r[name],name+' identity drift')
    return {k:r[k] for k in ('compression_runtime','python_runtime_dll')}
def current_authority():
    freeze=pinned(SUITE/'CONTRACT-FREEZE.json',FREEZE_SHA)
    for row in freeze['artifacts']:require(ident(Path(row['path']))==row,'Contract artifact drift')
    auth=read(SUITE/'AUTHORIZATION.json');proposal=pinned(PROPOSAL,PROPOSAL_SHA);mapping=pinned(MAPPING,MAPPING_SHA)
    require(auth['exact_archival_files']==6 and auth['no_seventh_archive'] and auth['stop_on_any_stage_failure'],'Exact six-file authority required')
    require(auth['archive_proposal_sha256']==PROPOSAL_SHA and auth['restore_mapping_sha256']==MAPPING_SHA,'Authorization mapping drift')
    require(proposal['entries']==mapping['entries'] and len(mapping['entries'])==6,'Exact proposal/map entries differ')
    require(proposal['authorization']=='PROPOSAL_ONLY_NOT_AUTHORIZED','Old proposal state must remain preserved')
    return freeze,auth,proposal,mapping
def preservation_paths():
    old=BASE/'c32-online-epochs-space-plan-20261106';plan=read(old/'file-plan.json')
    paths={old/'file-plan.json',old/'restore-map.json',old/'evidence-index.json',old/'historical/gzip-candidates.json',PROPOSAL,MAPPING}
    originals=[]
    for row in plan['files']:paths.add(Path(row['archive']));originals.append(Path(row['source']))
    last=read(BASE/'c32-online-epochs-resume17-20261106/archive17/completion.json');paths.add(Path(last['archive']['path']));originals.append(Path(last['source']))
    for root in (BASE/'c32-online-epochs-execution-20261106/archive-tool/state',BASE/'c32-online-epochs-resume17-20261106/archive17/state'):
        paths.update(p for p in root.rglob('*') if p.is_file())
    for original in originals:
        for parent in original.parents:
            manifest=parent/'SHA256SUMS'
            if manifest.is_file():paths.add(manifest)
    # These are read-only old-archive/metadata paths. No original source is opened.
    return sorted(paths,key=str)
def prepare():
    freeze,auth,proposal,mapping=current_authority();r=runtime();entries=[]
    prior={x['source'] for x in read(BASE/'c32-online-epochs-space-plan-20261106/file-plan.json')['files']}
    prior.add(read(BASE/'c32-online-epochs-resume17-20261106/archive17/plan.json')['entry']['source'])
    for row in mapping['entries']:
        i=row['original_identity'];require(row['source'] not in prior,'Old seventeen source scope overlap')
        entries.append(dict(rank=row['rank'],source=row['source'],source_bytes=row['source_bytes'],source_sha256=row['source_sha256'],archive=row['proposed_archive'],archive_bytes=row['archive_bytes'],archive_sha256=row['archive_sha256'],mtime_ns=row['original_mtime_ns'],volume_serial=i['volume_serial'],file_index=i['file_index'],hardlink_count=1,original_allocated_bytes=i['allocated_bytes'],held_open_allocation_cap_bytes=CAP))
    require(len({x['source'] for x in entries})==len({x['archive'] for x in entries})==6 and {x['rank'] for x in entries}==set(range(18,24)),'Exact six entries required')
    plan=dict(schema='current_authorized_exact6_source_plan_v1',scope='contract2_exact6_no_seventh',contract_freeze_sha256=FREEZE_SHA,root_authorization=ident(SUITE/'AUTHORIZATION.json'),old_proposal=ident(PROPOSAL),old_mapping=ident(MAPPING),old_proposal_state_preserved=True,engine=ident(ENGINE),wrapper=ident(Path(__file__)),runtime=r,recipe=dict(python='3.14.4',zlib='1.3.1.zlib-ng',level=6,mtime=0,filename='',chunk_bytes=1048576),entries=entries,preservation_paths=[str(p) for p in preservation_paths()],held_open_allocation_cap_bytes=CAP,all_prior_targets_guarded_until_batch_close=True,source_data_opened_during_prepare=0,requires_offline_validation_passed=True)
    save(HERE/'source-plan.json',plan)
    save(HERE/'authorization.json',dict(schema='current_explicit_exact6_execution_authorization_v1',source_plan_sha256=sha(HERE/'source-plan.json'),contract_freeze_sha256=FREEZE_SHA,root_authorization=ident(SUITE/'AUTHORIZATION.json'),exact_file_count=6,allow_verified_archive_then_original_handle_removal=True,no_seventh_file=True,no_cache_cleanup=True,restore_no_overwrite=True,requires_offline_validation_passed=True,authority='Current explicit user exact-six authority; prior proposal files remain unmodified and unapproved in their historical state.'))
    print(json.dumps(dict(prepared=True,source_data_opened=0,plan=ident(HERE/'source-plan.json'),authorization=ident(HERE/'authorization.json'))))
class AllocationCaps:
    """Sample every held target by its actual handle, before and after writes."""
    def __init__(self,allowed,host=lambda:None,cap=CAP):self.allowed={str(Path(p)) for p in allowed};self.host=host;self.cap=cap;self.active={};self.maxima={};self.checks=0;self.failure=None;self.cleanup_errors=[]
    def add(self,obj):
        key=str(obj.path);require(key in self.allowed,'Unexpected seventh archive target');self.active[id(obj)]=obj;self.check()
    def discard(self,obj):self.active.pop(id(obj),None)
    def check(self):
        require(self.failure is None,'Latched allocation failure: '+str(self.failure))
        try:
            for obj in list(self.active.values()):
                info=obj.info();key=str(obj.path);used=info['allocated_bytes'];self.checks+=1;self.maxima[key]=max(self.maxima.get(key,0),used)
                require(used<=self.cap,'Held-open64MiB archive allocation cap exceeded; retain original and stop: '+key)
        except BaseException as exc:self.failure=repr(exc);raise
    def __call__(self):self.host();self.check()
def install_caps(m,guard):
    old_locked,old_writer=m.Locked,m.CappedWriter
    class CappedLocked(old_locked):
        def __enter__(self):
            value=super().__enter__()
            try:
                if self.kind=='new_archive':guard.add(self)
                return value
            except BaseException:
                guard.discard(self);super().__exit__();raise
        def sync(self):super().sync();guard.check()
        def readonly(self):guard.check();super().readonly();guard.check()
        def mark_delete(self):guard.check();super().mark_delete()
        def __exit__(self,*exc):
            try:
                if id(self) in guard.active:
                    try:guard.check()
                    except BaseException as error:guard.cleanup_errors.append(dict(path=str(self.path),error=repr(error)))
            finally:guard.discard(self);super().__exit__(*exc)
    class CappedWriter(old_writer):
        def write(self,raw):
            guard.check();count=super().write(raw);guard.check();return count
        def flush(self):super().flush();guard.check()
    m.Locked=CappedLocked;m.CappedWriter=CappedWriter
def contract(args):
    current_authority();runtime()
    p=pinned(HERE/'source-plan.json',args.plan_sha256);a=pinned(HERE/'authorization.json',args.authorization_sha256)
    require(a['source_plan_sha256']==args.plan_sha256 and a['exact_file_count']==6 and a['no_seventh_file'],'Archive authority drift')
    require(p['wrapper']==ident(Path(__file__)) and p['engine']==ident(ENGINE),'Archive code changed')
    require(p['contract_freeze_sha256']==FREEZE_SHA and len(p['entries'])==6,'Archive contract drift')
    return p
def execute(args):
    require(args.execute,'Explicit --execute required');p=contract(args)
    offline=pinned(args.offline_receipt,args.offline_sha256)
    require(offline.get('offline_validation_passed') is True and offline.get('contract_freeze_sha256')==FREEZE_SHA and offline.get('archive_plan_sha256')==args.plan_sha256,'Explicit frozen OFFLINE validation PASS for this archive plan required')
    require(not (HERE/'state').exists() and not (HERE/'completion.json').exists(),'Consumed archive attempt; no automatic retry')
    for e in p['entries']:require(os.path.lexists(e['source']) and not os.path.lexists(e['archive']),'Source absent or archive already exists; preserve and stop')
    before=[ident(Path(path)) for path in p['preservation_paths']];save(HERE/'preserved-before.json',before)
    m=engine();guard=AllocationCaps([e['archive'] for e in p['entries']],m.ResourceGuard());guard();install_caps(m,guard)
    try:
        result=m.Batch(p['entries'],HERE/'state',args.plan_sha256,guard=guard).run()
        require(guard.failure is None and not guard.cleanup_errors,'Allocation/cleanup cap validation failed; retain evidence and stop')
        after=[ident(Path(x['path'])) for x in before];require(after==before,'Prior archives/maps/hash manifests changed')
        save(HERE/'preserved-after.json',after)
        archives=[]
        for e in p['entries']:
            require(not os.path.lexists(e['source']),'Committed source path remains/reappeared')
            with m.Locked(e['archive'],'archive') as archive:m.verify_archive(archive,e,guard);closed=archive.info()
            require(closed['allocated_bytes']<=CAP,'Closed target allocation exceeds the same64MiB cap')
            archives.append(dict(rank=e['rank'],source=e['source'],source_absent=True,archive=ident(Path(e['archive'])),closed_identity=closed,original_mtime_ns=e['mtime_ns'],roundtrip_bytes=e['source_bytes'],roundtrip_sha256=e['source_sha256'],restore_map=ident(HERE/'state'/f"{e['rank']:02d}"/'restore-map.json'),delete_ready=ident(HERE/'state'/f"{e['rank']:02d}"/'delete-ready.json')))
        save(HERE/'completion.json',dict(passed=result['passed'],exact_file_count=6,prior17_and_hash_manifests_unchanged=True,protected_records=len(before),plan=ident(HERE/'source-plan.json'),authorization=ident(HERE/'authorization.json'),contract_freeze_sha256=FREEZE_SHA,batch_receipt=ident(HERE/'state/batch-receipt.json'),archives=archives,allocation_cap_bytes=CAP,allocation_handle_checks=guard.checks,held_open_peak_by_target=guard.maxima,all_targets_guarded_until_batch_close=True,actual_logical_savings_bytes=sum(e['source_bytes']-e['archive_bytes'] for e in p['entries']),actual_allocated_savings_bytes=sum(e['original_allocated_bytes']-a['closed_identity']['allocated_bytes'] for e,a in zip(p['entries'],archives)),restore_never_overwrites=True,source_path_read_requires_restore=True,new_charge_seconds=0))
    except BaseException as exc:
        save(HERE/f'failure-{time.time_ns()}-{uuid.uuid4().hex}.json',dict(passed=False,error=repr(exc),allocation_checks=guard.checks,allocation_failure=guard.failure,allocation_cleanup_errors=guard.cleanup_errors,held_open_peak_by_target=guard.maxima,action='STOP. Retain all remaining originals and targets. Consult durable journals/maps; no automatic retry.'))
        raise
    print(json.dumps(dict(passed=True,exact_files=6,completion=ident(HERE/'completion.json'))))
def main():
    ap=argparse.ArgumentParser();ap.add_argument('action',choices=['prepare','inspect','archive','restore']);ap.add_argument('--plan-sha256');ap.add_argument('--authorization-sha256');ap.add_argument('--offline-receipt');ap.add_argument('--offline-sha256');ap.add_argument('--rank',type=int);ap.add_argument('--execute',action='store_true');args=ap.parse_args()
    if args.action=='prepare':return prepare()
    p=contract(args)
    if args.action=='inspect':print(json.dumps(dict(passed=True,exact_files=6,source_data_opened=0)));return
    if args.action=='archive':return execute(args)
    require(args.execute and args.rank in {e['rank'] for e in p['entries']},'Explicit authorized restore rank required')
    m=engine();result=m.restore_entry(next(e for e in p['entries'] if e['rank']==args.rank),HERE/'state',args.plan_sha256,m.ResourceGuard());print(json.dumps(dict(passed=result['passed'],action='restore')))
if __name__=='__main__':main()
