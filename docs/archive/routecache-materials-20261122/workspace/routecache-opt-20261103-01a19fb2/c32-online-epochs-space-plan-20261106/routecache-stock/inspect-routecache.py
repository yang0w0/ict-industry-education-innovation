"""Read-only targeted storage audit. Gzip bytes are counted in memory, never saved."""
from pathlib import Path
from collections import Counter, defaultdict
from datetime import datetime, timezone
import csv, gzip, hashlib, importlib.util, json, os, sys, time

sys.dont_write_bytecode = True
OUT = Path(__file__).resolve().parent
ROOT = OUT.parent.parent
EXCLUSIONS = ('venv', 'tiktoken-cache', 'uv-cache')
CACHE = ROOT/'c32-online-epochs-candidate-20261106/scratch/go-cache'
spec = importlib.util.spec_from_file_location('_routecache_readonly_inventory', ROOT/'storage_inventory.py')
inventory = importlib.util.module_from_spec(spec)
spec.loader.exec_module(inventory)
KERNEL = inventory._kernel()

def utc(): return datetime.now(timezone.utc).isoformat()
def dump(name, value): (OUT/name).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def read(p): return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def sha(p):
    with Path(p).open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
def metadata(p, hash_bytes=False):
    p=p.resolve(strict=True)
    if not p.is_relative_to(ROOT): raise ValueError('Only the assigned root may be inspected')
    st=p.stat(follow_symlinks=False)
    if getattr(st,'st_file_attributes',0)&0x400: raise ValueError('Reparse point requires review')
    allocated,links=inventory.allocated_file_bytes(p,KERNEL)
    z={'path':str(p),'logical_bytes':st.st_size,'allocated_bytes':allocated,'device':st.st_dev,'inode':st.st_ino,'links':links,'mtime_ns':st.st_mtime_ns,'attributes':getattr(st,'st_file_attributes',0)}
    if hash_bytes:
        z['sha256']=sha(p)
        end=p.stat(follow_symlinks=False)
        z['stable_during_hash']=(end.st_dev,end.st_ino,end.st_size,end.st_mtime_ns,end.st_nlink)==(st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_nlink)
    return z
def writecsv(name, rows):
    keys=list(rows[0]) if rows else ['path']
    with (OUT/name).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,keys);w.writeheader();w.writerows(rows)

class CountOnly:
    def __init__(self): self.count=0;self.digest=hashlib.sha256()
    def write(self, value): self.count+=len(value);self.digest.update(value);return len(value)
    def flush(self): pass

def compressed_count(p):
    before=metadata(p)
    with p.open('rb') as f: magic=f.read(2)
    if magic==b'\x1f\x8b': return {**before,'already_gzip':True,'proposed_net_bytes':0}
    target=CountOnly();source=hashlib.sha256();rows=0
    with p.open('rb') as f,gzip.GzipFile(filename='',fileobj=target,mode='wb',compresslevel=6,mtime=0) as z:
        for block in iter(lambda:f.read(1024**2),b''):
            source.update(block);rows+=block.count(b'\n');z.write(block)
    after=metadata(p)
    stable=all(before[k]==after[k] for k in ('device','inode','logical_bytes','allocated_bytes','links','mtime_ns'))
    rounded=(target.count+4095)//4096*4096
    return {**before,'sha256':source.hexdigest(),'newline_count':rows,'already_gzip':False,
        'gzip_count_only_bytes':target.count,'gzip_count_only_sha256':target.digest.hexdigest(),
        'gzip_allocated_rounded4096_bytes':rounded,'logical_net_if_authorized_bytes':before['logical_bytes']-target.count,
        'allocated_net_if_authorized_bytes':before['allocated_bytes']-rounded,
        'conservative_net_if_authorized_bytes':max(0,min(before['logical_bytes']-target.count,before['allocated_bytes']-rounded)) if before['links']==1 and stable else 0,
        'stable_during_count':stable,'gzip_parameters':'level6;mtime0;empty filename; stream counted only; no archive generated'}

def closure(path):
    parts=path.parts
    if 'batches' not in parts: return {'status':'derived_offline_artifact; no original native producer receipt at this path'}
    batch=Path(*parts[:parts.index('batches')+2]);receipts=[]
    for p in (batch/'window.json',batch/'native/closed.json'):
        if not p.is_file():continue
        z=read(p);receipts.append({'path':str(p),'sha256':sha(p),**{k:z[k] for k in ('state','closed','exit_code','case','pid','create_time') if k in z}})
    return {'receipts':receipts,'status':'receipt facts only; future exclusive no-writer guard remains required'}

def main():
    begin=utc();started=time.monotonic()
    # Inspect existing inventory/manifests before touching exact candidate data.
    manifest_paths=[ROOT/'constraints-audit.json',ROOT/'archive-preparation.json',ROOT/'archive-ownership-review.json',ROOT/'archive-replacement-inventory.json',
        ROOT/'c32-online-epochs-abba-20261106/final-resource/stock-current.json',
        ROOT/'c32-online-epochs-candidate-20261106/evidence-index.json',ROOT/'c32-online-epochs-candidate-20261106/cache-cleanup-receipt.json',
        ROOT/'c32-zero-load-diagnosis-20261106/evidence-index.json',ROOT/'c32-toolchain-fixed-20261106/evidence-index.json']
    manifests={str(p):read(p) for p in manifest_paths if p.is_file()}
    assert manifests[str(ROOT/'constraints-audit.json')]['evidence_inventory']['exclusions']==list(EXCLUSIONS)
    refs=defaultdict(list)
    def strings(value,manifest):
        if isinstance(value,str): refs[value.replace('\\','/').lower()].append(manifest)
        elif isinstance(value,list):
            for x in value:strings(x,manifest)
        elif isinstance(value,dict):
            for k,x in value.items():strings(k,manifest);strings(x,manifest)
    for name,value in manifests.items():strings(value,name)
    cache=[];errors=[]
    # This is an exact cache subtree walk, not a repeated full stock scan.
    for folder,dirs,names in os.walk(CACHE,followlinks=False):
        dirs[:]=[name for name in dirs if name not in EXCLUSIONS]
        for name in names:
            p=Path(folder)/name
            try:
                z=metadata(p,True);z['classification']='rebuildable Go build/test result cache; not module source or runtime dependency'
                cache.append(z)
            except Exception as exc:errors.append({'path':str(p),'error':repr(exc)})
    cache.sort(key=lambda z:z['path'])
    writecsv('cache-files.csv',cache)
    byid=defaultdict(list)
    for z in cache:byid[(z['device'],z['inode'])].append(z)
    external_aliases=[x for group in byid.values() for x in group if x['links']>len(group)]
    csum={'root':str(CACHE),'files':len(cache),'unique_physical_files':len(byid),'logical_path_sum_bytes':sum(x['logical_bytes'] for x in cache),
        'allocated_path_sum_bytes':sum(x['allocated_bytes'] for x in cache),
        'unique_logical_bytes':sum(v[0]['logical_bytes'] for v in byid.values()),'unique_allocated_bytes':sum(v[0]['allocated_bytes'] for v in byid.values()),
        'files_with_links_gt1':sum(x['links']>1 for x in cache),'possible_external_aliases':len(external_aliases),
        'stable_hashed_files':sum(x['stable_during_hash'] for x in cache),'sha256_recorded_per_file':True,
        'current_authorized_reclaim_bytes':0,'rebuild_requires':'preserved compiler, source and existing module dependencies; no rebuild attempted',
        'deletion_proposed':False,'prior_cleanup_receipt_is_new_authorization':False}
    targets=[ROOT/'c32-zero-load-diagnosis-20261106/guard-logs/guard-decisions.jsonl',
        ROOT/'c32-online-epochs-candidate-20261106/replay/historical-guard-inputs.jsonl',ROOT/'c32-zero-load-diagnosis-20261106/p50/requests-G.csv']
    for number in range(1,4):
        for arm in ('baseline','l3'):
            batch=ROOT/f'round-{number:03d}/screen/batches/c1024-{arm}'
            targets.extend([batch/'classified-requests.csv',batch/'artifacts/logs/aiperf.log'])
    candidates=[]
    for p in targets:
        z=compressed_count(p);z['classification']='existing evidence; lossless archive-only candidate, no deletion of meaning or samples'
        z['known_manifest_refs']=sorted(set(refs.get(str(p).replace('\\','/').lower(),[])))
        z['references_exhaustive']=False;z['original_consumer_contract']='may require same path or restore; do not replace raw path before approved mapping/consumer plan'
        z['closure']=closure(p)
        candidates.append(z)
    candidates.sort(key=lambda z:z.get('conservative_net_if_authorized_bytes',0),reverse=True)
    dump('raw-log-candidates.json',candidates)
    writecsv('raw-log-candidates.csv',[{k:v for k,v in z.items() if k not in ('closure','known_manifest_refs')} for z in candidates])
    # Current inputs and native outputs with misleading plain suffixes are protected.
    protected=[]
    for p in [ROOT/'labels.jsonl',ROOT/'requests.jsonl',ROOT/'c32-long-20261106/data-plan/data/labels.jsonl',ROOT/'c32-long-20261106/data-plan/data/requests.jsonl',
        ROOT/'l32ab/a02/batches/c032-gateway/artifacts/profile_export.jsonl',ROOT/'l32fx/a02/batches/c032-gateway/artifacts/profile_export.jsonl']:
        z=metadata(p)
        with p.open('rb') as f:z['gzip_magic']=f.read(2)==b'\x1f\x8b'
        z['classification']='already gzip despite plain suffix; preserve' if z['gzip_magic'] else 'frozen workload/input; preserve in place; hardlink aliases do not multiply reclaim'
        protected.append(z)
    dump('protected-examples.json',protected)
    import psutil
    usage=[]
    for proc in psutil.process_iter(['pid','name','create_time']):
        name=(proc.info['name'] or '').lower()
        if name not in ('go.exe','compile.exe','link.exe','aiperf.exe','gateway.exe','gateway-online-epochs.exe','gateway-online-epochs-race.exe','mock-backend.exe'):continue
        row=dict(proc.info);row['open_cache_files']=[]
        try:row['open_cache_files']=[f.path for f in proc.open_files() if str(f.path).lower().startswith(str(CACHE).lower())]
        except (psutil.AccessDenied,psutil.NoSuchProcess) as exc:row['open_files_probe_error']=type(exc).__name__
        usage.append(row)
    result={'schema':'routecache_root_targeted_readonly_storage_plan_v1','started_at_utc':begin,'finished_at_utc':utc(),'scan_seconds':time.monotonic()-started,
        'assigned_root':str(ROOT),'excluded_dependency_names':list(EXCLUSIONS),'scope':'existing inventories read first; metadata-only discovery followed by exact cache enumeration and15 selected raw streams; no full-root stock rerun',
        'cache':csum,'candidate_files':len(candidates),'candidate_raw_logical_bytes':sum(z['logical_bytes'] for z in candidates),
        'candidate_gzip_count_only_bytes':sum(z['gzip_count_only_bytes'] for z in candidates),'candidate_conservative_net_if_later_authorized_bytes':sum(z['conservative_net_if_authorized_bytes'] for z in candidates),
        'named_toolchain_or_load_processes_observed':usage,'process_probe_limits':'named process/open-file snapshot only; not a universal no-writer proof; future exact-file exclusive guard and fresh identity checks required',
        'source_manifests':[{'path':p,'sha256':sha(p)} for p in manifests],
        'protection_policy':['preserve all source, binaries, configs, manifests, ledger and runtime/module dependencies in place','frozen workload input aliases are protected, no path-sum savings','already gzip native exports/logs protected; do not claim decoded bytes as reclaimable physical storage','failed-window evidence may only be proposed for exact-byte lossless archive with verified restore map and unchanged failure classification','no cache removal proposal needed from this subtask; exact file inventory is supplied for separate review','all savings conditional on later approval, unchanged IDs/mtime/SHA, closed owners and consumer-safe mapping; current authorized savings0'],
        'mutations':{'original_files_modified':0,'archives_created':0,'originals_deleted':0,'originals_renamed_or_moved':0,'originals_copied':0,'services_started':0,'builds_or_race_rerun':0,'performance_load_seconds':0,'budget_reserved_or_charged_seconds':0},'errors':errors}
    dump('SUMMARY.json',result)
    print(json.dumps({'cache':csum,'candidate_raw_bytes':result['candidate_raw_logical_bytes'],'conditional_net_bytes':result['candidate_conservative_net_if_later_authorized_bytes'],'top_candidates':[{k:z[k] for k in ('path','logical_bytes','gzip_count_only_bytes','conservative_net_if_authorized_bytes')} for z in candidates[:5]],'errors':errors},ensure_ascii=False))

if __name__=='__main__':main()
