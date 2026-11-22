"""Freeze a contemporaneous full-module vs baseline comparison at C32/C128."""
import ast,copy,hashlib,json,os,platform,shutil,subprocess,time
from pathlib import Path
import psutil

R=Path(__file__).resolve().parent;W=R.parent
PRIOR=W/'routecache-module-ablation-c32-20261115-01'
SOURCE=W/'routecache-stage-delivery-20261106/ch15-main'
CLIENT=W/'aiperf-mock-c200-60s-20261103-002925-0bb14c'

def save(name,value):
    p=R/name;p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def sha(p):
    with Path(p).open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()

def main():
    started=time.perf_counter();assert not (R/'manifest.json').exists()
    parent=json.loads((PRIOR/'manifest.json').read_text('utf-8'))
    assert subprocess.check_output(['git','-C',str(SOURCE),'rev-parse','HEAD'],text=True).strip()==parent['source_commit']
    assert not subprocess.check_output(['git','-C',str(SOURCE),'status','--porcelain'],text=True).strip()
    for path,digest in parent['source_sha256'].items():assert sha(SOURCE/path)==digest,path
    for name in ['bin','configs','runs','temp','mmap']:(R/name).mkdir(exist_ok=True)
    for name,key in [('inputs.jsonl','inputs_sha256'),('labels.jsonl','labels_sha256'),('primes.json','prime_sha256')]:
        assert sha(PRIOR/name)==parent[key];shutil.copy2(PRIOR/name,R/name)
    for name,digest in parent['binaries'].items():
        assert sha(PRIOR/'bin'/name)==digest;shutil.copy2(PRIOR/'bin'/name,R/'bin'/name)
    baseline=json.loads((PRIOR/'configs/B0.json').read_text('utf-8'))
    full=json.loads((PRIOR/'configs/M8_semantic.json').read_text('utf-8'))
    full['logging']=dict(level='info',access_log=True)
    full['metrics']['enabled']=True
    full['prefix']['enabled']=True
    full['routing']['weights']['prefix_affinity']=.2
    full['routing']['log_decisions']=False
    full['rate_limit'].update(enabled=True,default_qps=1000000,default_burst=1000000,global_qps=1000000,global_burst=1000000)
    full['retry']['enabled']=True
    full['cache']['l1']['admission']['enabled']=True
    full['cache']['l3']['stage1']['enabled']=True
    full['cache']['l3']['overlap_upstream']=False
    arms=[]
    for c in [32,128]:
        for suffix,title,mode in [('D0','直连轮询','direct'),('B0','网关全关闭基线','round_robin'),
            ('FULL_SERIAL','主模块全开 / legacy 串行','dynamic'),('FULL_STAGED','主模块全开 / staged 协调','dynamic'),
            ('B1','结束基线','round_robin')]:
            name=f'C{c}_{suffix}';isfull=suffix.startswith('FULL')
            cfg=copy.deepcopy(full if isfull else baseline)
            if isfull:cfg['cache']['l3']['execution_core']='legacy' if suffix=='FULL_SERIAL' else 'staged'
            save('configs/'+name+'.json',cfg)
            arms.append(dict(name=name,title=title,mode=mode,concurrency=c,full=isfull,semantic=isfull,
                reference=None if suffix=='B0' else f'C{c}_B0',
                enabled=['logging','metrics','routing','registry_collector_required','cache.l1','cache.l2','cache.singleflight','cache.l3','cache.l1.admission','cache.l3.stage1','prefix','rate_limit','retry'] if isfull else []))
    pins={}
    for name in ['run.py','analyze.py']:
        text=(PRIOR/name).read_text('utf-8');pins[name]=sha(PRIOR/name)
        if name=='run.py':
            assert "'--concurrency','32'" in text
            text=text.replace("'--concurrency','32'","'--concurrency',str(self.arm['concurrency'])")
            text=text.replace("self.arm['name']+' AIPERF C32 60s START'","self.arm['name']+' AIPERF C'+str(self.arm['concurrency'])+' 60s START'")
            text=text.replace("if self.arm['name']=='M2':","if self.arm.get('full') or self.arm['name']=='M2':")
        else:
            text=text.replace('if active>32:',"if active>arm['concurrency']:")
            text=text.replace('peak==32',"peak==arm['concurrency']")
            text=text.replace('metadata_epoch_over32_total_ms','metadata_epoch_over_limit_total_ms')
        ast.parse(text);(R/name).write_text(text,encoding='utf-8')
    m=copy.deepcopy(parent)
    m.update(schema='full-main-modules-c32-c128-v1',created_unix=time.time(),arms=arms,concurrency=[32,128],
        source=str(SOURCE),primary_change='Contemporaneous baseline vs full main modules; legacy/staged are separate explicit configurations.',
        config_sha256={a['name']:sha(R/'configs'/(a['name']+'.json')) for a in arms},
        main_module_definition='dynamic routing + L1/L2/SingleFlight/L3 + prefix + limiter + retry + logging + metrics; existing default L1 admission and L3 stage1 enabled.',
        experimental_defaults='query_memo, eviction, answer_guard, reuse judge, decode_guard, output pools and phase observer remain disabled; overlap_upstream=false in both explicit execution cores.',
        baseline_definition='B0/B1: same gateway with optional main modules disabled, weighted round-robin. D0: contemporaneous direct round-robin proxy.',
        rate_limit_definition='enabled with high passing limits; no artificial throughput from 429.',
        prefix_definition='enabled but frozen workload has no reusable prefix; Mock physical prefix cache stays 0 in every arm.',
        platform=platform.platform(),memory_available_bytes=psutil.virtual_memory().available,
        preparation_seconds=time.perf_counter()-started,parent_harness_sha256=pins)
    m.pop('build_command',None);m['binary_reuse']='Identical pinned binary SHA256; no production code or binary changes.'
    for key in ['reference_summary_sha256','reference_experiment']:m.pop(key,None)
    m['parent_preparation_timings']=m.pop('timings',{})
    m['timings']=dict(preparation_seconds=m['preparation_seconds'],build_seconds=0)
    save('manifest.json',m)
    print('PREPARED_FULL_COMPARISON',len(arms),'groups',flush=True)

if __name__=='__main__':main()
