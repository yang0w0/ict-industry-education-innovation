"""Offline-only preparation of a new exact891 plan. Never imports native helpers."""
import hashlib,json,pathlib,shutil,sys,zipfile

ROOT=pathlib.Path(__file__).resolve().parent
BASE=ROOT.parents[1]
OUT=ROOT/'native-plan-v13-891-01'
OLD=ROOT/'native-plan-v12-03'
E2E=ROOT.parent/'e2e/versions/final-replay-guard-v12-891-04'
LEAD=ROOT.parent/'cache-lead'
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def save(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')
def replace(s,a,b):
    assert s.count(a)==1,(a,s.count(a))
    return s.replace(a,b,1)

def main():
    OUT.mkdir(exist_ok=False);(OUT/'controls').mkdir();(OUT/'support').mkdir()
    binding=LEAD/'ENGINEERING891-GATE-BINDING-01.json'
    assert sha(binding)=='8ba1e6f819472353d8a2d22303c67c6ed94ed296a06120badb77219ba60118cd'
    gate=read(binding);matrix=pathlib.Path(gate['matrix02']['path'])
    assert sha(matrix)==gate['matrix02']['sha256']
    assert sha(OLD/'FILES-SHA256.json')=='7d90961dd903f6fb1bd0252d72aded39a51bed29ddc076c90ee7391b2d20e02f'
    assert all(sha(OLD/n)==h for n,h in read(OLD/'FILES-SHA256.json').items())
    refs={}
    def pin(p,kind):
        p=pathlib.Path(p).resolve();refs[str(p)]={'sha256':sha(p),'bytes':p.stat().st_size,'kind':kind};return str(p)
    for key in ('public_result','public_return','race_result','race_return'):
        p=pathlib.Path(gate[key]['path']);assert sha(p)==gate[key]['sha256'];pin(p,key)
    pin(binding,'coordinator_baseline_binding');pin(matrix,'protocol_matrix02');pin(OLD/'FILES-SHA256.json','historical_template_manifest')
    source=E2E/'inputs/source891.zip';smap=E2E/'FILES-SHA256.json'
    assert sha(source)==gate['source_zip_sha256'] and sha(smap)==gate['source_map_sha256']
    files=read(smap)
    with zipfile.ZipFile(source) as z:
        names=[n for n in z.namelist() if not n.endswith('/')]
        assert len(names)==len(files)==891 and set(names)==set(files)
        assert all(hashlib.sha256(z.read(n)).hexdigest()==h for n,h in files.items())
    for k,h in [('gateway_path','gateway_sha256'),('mock_path','mock_sha256')]:assert sha(pathlib.Path(gate[k]))==gate[h]
    for p,k in [(source,'source_zip'),(smap,'source_map'),(gate['gateway_path'],'gateway'),(gate['mock_path'],'mock'),(E2E/'SOURCE-IDENTITY.json','historical_prep_identity')]:pin(p,k)
    bindings={'source_zip':str(source),'source_zip_sha256':gate['source_zip_sha256'],'source_map':str(smap),'source_map_sha256':gate['source_map_sha256'],'source_files':891,'gateway':gate['gateway_path'],'binary_sha256':gate['gateway_sha256'],'mock':gate['mock_path'],'mock_binary_sha256':gate['mock_sha256'],'engineering_gate_binding':str(binding),'engineering_gate_binding_sha256':sha(binding),'public_result':gate['public_result'],'public_return':gate['public_return'],'race_result':gate['race_result'],'race_return':gate['race_return'],'matrix02_sha256':sha(matrix),'old888_template_manifest_sha256':sha(OLD/'FILES-SHA256.json'),'prep_caveat':'SOURCE-IDENTITY and nested prep fields retain NOT_RUN/null; actual qualification and binaries are RESULT top-level. Original receipts unchanged.','native':'NOT_RUN','defaults_changed':False,'SSE892':'EXCLUDED','private792':'UNTOUCHED'}
    save(OUT/'BINDINGS.json',bindings)
    plan=read(OLD/'PLAN.json')
    for specs in ('frozen_controls','effective_configs'):
        for spec in plan[specs].values():
            old=ROOT/spec['path'];new=OUT/'controls'/old.name
            shutil.copyfile(old,new);spec['path']=str(new.relative_to(ROOT)).replace('\\','/')
            assert sha(new)==spec['sha256']
    plan.update(status='PREPARED_ONLY_NO_TICKET_NOT_RUN',source_archive_sha256=bindings['source_zip_sha256'],binary_sha256=bindings['binary_sha256'],mock_binary_sha256=bindings['mock_binary_sha256'])
    plan['phases']={
        'pilot2':{'order':['guard-only','memo-only'],'purpose':'Minimum opportunity/health/cost diagnosis only; not stable gain','dispatch_seconds_per_arm':60,'concurrency':32},
        'gref2':{'order':['Gref-memo','Gref'],'purpose':'Separate optional combination diagnosis, separate ticket','dispatch_seconds_per_arm':60,'concurrency':32}}
    plan['limits']={'total_seconds':1500,'per_arm_seconds':600,'return_reserve_seconds':120,'preflight_and_analysis_reserve_seconds':180,'cores':4,'peak_tree_rss_mib':12288,'request_drain_seconds':120,'gateway_semantic_shutdown_ms':8000,'write_drain':'worker_joined=true, active_work_after_join=0, pending_semantic_tasks=0, forced_cancel=false','raw_logs_mib':1024}
    plan['confirmation']={'memo_isolation':'At least three NEW independent off/on pairs per comparison, reversed order AB/BA/AB; diagnostic pilot not counted as confirmation. Each requires fresh authorization/reset.','final_C_vs_G0':'Separate at least three independent ABBA blocks (12arms), not six AB/BA diagnostic arms.','formal':'Separate contemporaneous same-final-source/config direct D/G three pairs:40/30; stretch50/40. Engineering B is distinct.','reset_on_change':'Any complete source/CFG/controller/tool/input/reset/timing change requires fresh confirmation; never pool888 pilot with891 or another candidate.'}
    plan.pop('confirmation_reuse_constraints',None);plan.pop('expected_time_minutes',None)
    plan['identifiability']='Original raw-payload grouping/revisit is descriptive only, not actual Go key identity. Actual Go-key/time trace UNKNOWN if891 does not emit it; probe and invalidation counters are real observations. Zero visible repeated requests or zero hits cannot separate exact-cache filtering, TTL, capacity, ineligibility and global invalidation.'
    plan['memory']='capacity1024 and value/payload max_bytes16MiB do not bound total Go heap/RSS. Record entries/value bytes plus actual heap/RSS; do not infer peak between samples.'
    save(OUT/'PLAN.json',plan)
    for n in ('benchlib.py','driver.py'):shutil.copyfile(OLD/'support'/n,OUT/'support'/n)
    origin=BASE/'l3-retrieval-opt-20261111-01';prior=origin/'aiperf-full-c32-2round-20261113-03'
    for src,name in [(prior/'local_compare.py','local_compare.py'),(origin/'harness.py','harness.py'),(origin/'console_control_v5.py','console_control_v5.py'),(BASE/'routecache-final-engineering-20261106/deploy/final/local_stack.py','local_stack.py')]:
        pin(src,'support_preimage');shutil.copyfile(src,OUT/'support'/name)
    for n in ('owned_job.py','process_instances.py','json_persistence.py'):
        pin(E2E/n,'owned_job_preimage');shutil.copyfile(E2E/n,OUT/'support'/n)
    p=OUT/'support/owned_job.py';s=p.read_text(encoding='utf-8');s=replace(s,"self.allowed=self.parent.cpu_affinity()[:limits['cores']];assert len(self.allowed)==2","self.allowed=self.parent.cpu_affinity()[:limits['cores']];assert len(self.allowed)==limits['cores']")
    s=replace(s,"CreateJobObject(None,'')","CreateJobObject(None,os.environ['MEMO891_JOB_NAME'])");p.write_text(s,encoding='utf-8')
    p=OUT/'support/benchlib.py';s=p.read_text(encoding='utf-8');s=replace(s,"PRIOR/'local_compare.py'","Path(__file__).resolve().parent/'local_compare.py'");s=replace(s,'sys.path.insert(0,str(OLD))','sys.path.insert(0,str(Path(__file__).resolve().parent))');p.write_text(s,encoding='utf-8')
    p=OUT/'support/local_compare.py';s=p.read_text(encoding='utf-8');s=replace(s,'sys.path.insert(0,str(Path(__file__).resolve().parent.parent))','sys.path.insert(0,str(Path(__file__).resolve().parent))');p.write_text(s,encoding='utf-8')
    p=OUT/'support/harness.py';s=p.read_text(encoding='utf-8');s=replace(s,'OUT=Path(__file__).resolve().parent','OUT=Path('+repr(str(origin))+')');s=replace(s,"ROOT/'deploy/final/local_stack.py'","Path(__file__).resolve().parent/'local_stack.py'");p.write_text(s,encoding='utf-8')
    # Data, public labels, model/tool binaries and imported support are hashed,
    # never imported or queried. No private blind-set directories are traversed.
    paths=[prior/'full-profile.json',prior/'r1/manifest.json',prior/'r1/inputs.jsonl',prior/'r1/labels.jsonl',prior/'mock_judge.py',origin/'aiperf-hit30-c64-20261112-01/mock_judge.py',origin/'dependencies/processes.json',origin/'dependencies/qdrant.yaml',BASE/'l3-lifecycle-goal-20261113-01/dataset-split.json',BASE/'l3-lifecycle-goal-20261113-01/banks/tagged-template/TAG-RECEIPT.json',pathlib.Path(sys.executable)]
    for item in read(origin/'dependencies/processes.json'):
        if item['role'] in ('embedding','reranker','qdrant'):
            cmd=item['command'];paths.append(pathlib.Path(cmd[0]));paths.extend(pathlib.Path(v) for v in cmd if v.lower().endswith('.gguf'))
            paths.extend(pathlib.Path(cmd[0]).parent.glob('*.dll'))
    aiperf=BASE/'aiperf-mock-c200-60s-20261103-002925-0bb14c'
    paths.extend([aiperf/'venv/Scripts/aiperf.exe',aiperf/'venv/Scripts/python.exe',aiperf/'venv/pyvenv.cfg'])
    for p in sorted(set(paths)):pin(p,'tool_or_public_input')
    # Pin installed Python distributions without importing any service/runner.
    import importlib.metadata as md
    for package in ('httpx','httpcore','psutil','pywin32','anyio','h11','certifi','idna','sniffio'):
        dist=md.distribution(package)
        for f in dist.files or []:
            p=pathlib.Path(dist.locate_file(f)).resolve()
            if p.is_file() and p.suffix not in ('.pyc',):pin(p,'controller_runtime_'+package)
    for p in (aiperf/'venv/Lib/site-packages').rglob('*'):
        if p.is_file() and '__pycache__' not in p.parts and p.suffix not in ('.pyc',):pin(p,'aiperf_runtime')
    save(OUT/'EXTERNAL-FILES.json',refs)
    print(json.dumps({'state':'COPIED_AND_BOUND_NOT_RUN','out':str(OUT),'external_files':len(refs)}))

if __name__=='__main__':main()
