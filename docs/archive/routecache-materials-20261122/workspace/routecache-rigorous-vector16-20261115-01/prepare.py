"""Freeze a finite 72-window campaign before starting any service."""
import copy, hashlib, json, platform, time
from pathlib import Path
import psutil

R=Path(__file__).resolve().parent
W=R.parent
SOURCE=W/'routecache-stage-delivery-20261106/ch15-main'
CLIENT=W/'aiperf-mock-c200-60s-20261103-002925-0bb14c'
BIN=W/'routecache-full-vs-baseline-20261115-01/bin'
PRIOR=W/'routecache-cache-stability-20261115-01'
PROFILE=W/'routecache-l3-vector16-20261115-01'
PARENT=json.loads((PRIOR/'manifest.json').read_text(encoding='utf-8-sig'))
INPUT,LABELS,PRIMES=[Path(PARENT[k]) for k in ['inputs_path','labels_path','primes_path']]
CANDIDATE=W/'routecache-l3-latency-implementation-20261115-01/bin/gateway.exe'

def sha(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(path):return json.loads(Path(path).read_text(encoding='utf-8-sig'))
def save(name,value):
    p=R/name;p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def gateway_for(arm):return CANDIDATE
def changed(a,b,p=''):
    if isinstance(a,dict) and isinstance(b,dict):return [v for k in sorted(a.keys()|b.keys()) for v in changed(a.get(k),b.get(k),p+'.'+k if p else k)]
    return [] if a==b else [p]

def main():
    assert not (R/'manifest.json').exists(),'frozen campaign already exists'
    for n in ['configs','runs','checks','temp','mmap']:(R/n).mkdir(exist_ok=True)
    assert sha(CANDIDATE)=='f1b33051abfc803544414f19569c7169795e216a9184540adf4949006f4aaaf2'
    arms=[];configs={};proofs=[]
    cache=read(PROFILE/'gateway-c32-vector16.json')['cache']
    runtime=read(PROFILE/'reranker-runtime16.json')
    assert runtime['cpu_threads']==runtime['cpu_batch_threads']==runtime['parallel_slots']==16
    assert runtime['context_tokens_per_slot']==256
    assert cache['l3']['max_concurrent_queries']==cache['l3']['vector_store']['search_concurrency']==16
    assert cache['l3']['sync_budget_ms']==100 and cache['l3']['score']['threshold']==.92 and cache['l3']['score']['margin']==.08
    save('reranker-runtime.json',runtime)
    def add(c,name,cfg,mode='round_robin',semantic=False,full=False,reference=None,**metadata):
        defaults=dict(scenario='SCREEN',block='SCREEN',block_index=0,order=0,arm='S',pair_id='',scene_pair_index=0,
            phase='module-screen',module=name,enabled=[],title=name)
        defaults.update(metadata)
        arms.append(dict(name=name,concurrency=c,mode=mode,semantic=semantic,full=full,candidate=True,
            gateway_binary=str(CANDIDATE),reference=reference,sequence_global=len(arms)+1,**defaults))
        configs[name]=copy.deepcopy(cfg)
    for c in [32,128]:
        historical=W/'routecache-module-ablation-c32-20261115-01/configs'
        screen=['D0','B0','M1','M2','M7','M8_exact','M8_L3','M9_dependency','M10','M11_retry','B1','D1']
        for order,module in enumerate(screen,1):
            parent='B0' if module in ['D0','D1','B1','M8_L3'] else module
            cfg=read(historical/(parent+'.json'))
            cfg['cache']=copy.deepcopy(cache)
            cfg['cache']['enabled']=module in ['M8_exact','M8_L3']
            cfg['cache']['l3']['enabled']=module=='M8_L3'
            mode='direct' if module in ['D0','D1'] else 'dynamic' if module in ['M7','M9_dependency'] else 'round_robin'
            reference=f'C{c}_M7' if module=='M9_dependency' else None if module in ['D0','B0'] else f'C{c}_B0'
            add(c,f'C{c}_{module}',cfg,mode=mode,semantic=module=='M8_L3',reference=reference,
                module=module,order=order,title=f'C{c} {module}',enabled={
                    'M1':['logging'],'M2':['metrics'],'M7':['routing'],'M8_exact':['cache'],
                    'M8_L3':['cache','cache.l3'],'M9_dependency':['routing_required','prefix'],
                    'M10':['rate_limit'],'M11_retry':['retry']}.get(module,[]))
    for scenario in ['ISO_CACHE','FULL_CACHE','OVERALL']:
        for c in [32,128]:
            full=read(PROFILE/f'gateway-c{c}-vector16.json')
            iso=copy.deepcopy(configs[f'C{c}_M8_L3'])
            b=iso if scenario=='ISO_CACHE' else full
            a=copy.deepcopy(b)
            if scenario!='OVERALL':a['cache']['enabled']=a['cache']['l3']['enabled']=False
            else:a=copy.deepcopy(configs[f'C{c}_B0'])
            proofs.append(dict(concurrency=c,scenario=scenario,config_diff=changed(a,b),
                A='direct round-robin baseline' if scenario=='OVERALL' else 'cache off',
                B='full gateway' if scenario=='OVERALL' else 'cache on'))
            for block_index,block in enumerate(['ABBA','BAAB'],1):
                names=[f'C{c}_{scenario}_{block}_W{i}_{letter}' for i,letter in enumerate(block,1)]
                for order,(letter,name) in enumerate(zip(block,names),1):
                    pair=(order-1)//2+1;indices=[0,1] if pair==1 else [2,3]
                    ref=next(names[i] for i in indices if block[i]=='A') if letter=='B' else None
                    mode='direct' if scenario=='OVERALL' and letter=='A' else 'round_robin' if scenario=='ISO_CACHE' else 'dynamic'
                    add(c,name,a if letter=='A' else b,mode=mode,semantic=letter=='B',full=scenario!='ISO_CACHE' and mode!='direct',reference=ref,
                        phase='paired-confirmation',scenario=scenario,block=block,block_index=block_index,order=order,arm=letter,
                        pair_id=f'C{c}_{scenario}_{block}_P{pair}',scene_pair_index=(block_index-1)*2+pair,
                        title=f'C{c} {scenario} {block} W{order} {letter}')
    assert len(arms)==72
    for arm in arms:save('configs/'+arm['name']+'.json',configs[arm['name']])
    for c in [32,128]:
        for scenario in ['ISO_CACHE','FULL_CACHE','OVERALL']:
            selected=[a for a in arms if a['concurrency']==c and a['scenario']==scenario]
            assert ''.join(a['arm'] for a in selected)=='ABBABAAB'
            assert len({a['pair_id'] for a in selected})==4
    protocol=dict(schema='rigorous-vector16-v1',groups=72,concurrency=[32,128],dispatch_seconds=60,grace_seconds=120,
        screen='24 serial module windows; descriptive single-window estimates only; no stability claim',
        confirmation='ISO_CACHE, FULL_CACHE, OVERALL x C32/C128 x ABBA/BAAB; 4 adjacent pairs per cell',
        mock=PARENT['mock'],inputs='frozen 50% NEW / 50% semantic REPEAT; no exact duplicates; no eligible shared prefix',
        l3=dict(max_concurrent_queries=16,vector_search_concurrency=16,reranker_slots=16,cpu_threads=16,cpu_batch_threads=16,sync_budget_ms=100,threshold=.92,margin=.08),
        metric_basis='successful raw-wire TTFT exact rational nearest-rank P99/P95/P55; native AIPerf separate; mean per-request TPOT includes cached zeros; origin-only TPOT separate; RPS native',
        inference='window is experimental unit; 4 paired percentage improvements; t95 df3 interval; stable gain only all 4 positive and lower bound>0; small-n/model assumptions limited; descriptive Mock evidence, not formal certification',
        quality='HTTP/SSE/payload/source bookkeeping and NEW-reuse checked; business semantic correctness UNKNOWN without independent truth oracle',
        isolation='mandatory API/adapter/registry/collector retained; M9 depends on M7 and is compared with M7; exact/prefix/retry are negative controls for this workload',
        process_policy='one runtime owner; no concurrent load; only terminate processes started in this root; preserve failures, no overwrite or silent retry',
        failure_policy='stop campaign on runtime/closure/quality failure; retain all raw artifacts and require explicit new attempt mapping for recovery',
        frozen_unix=time.time(),configuration_proofs=proofs)
    save('protocol.json',protocol)
    artifacts=copy.deepcopy(PARENT['artifacts'])
    artifacts[str(CANDIDATE)]=sha(CANDIDATE)
    artifacts[str(SOURCE/'deploy/final/local_stack.py')]=sha(SOURCE/'deploy/final/local_stack.py')
    manifest=dict(schema='rigorous-vector16-v1',created_unix=time.time(),source=str(SOURCE),arms=arms,artifacts=artifacts,
        inputs_path=str(INPUT),labels_path=str(LABELS),primes_path=str(PRIMES),inputs_sha256=sha(INPUT),labels_sha256=sha(LABELS),prime_sha256=sha(PRIMES),
        source_snapshot_path=PARENT['source_snapshot_path'],source_snapshot_sha256=PARENT['source_snapshot_sha256'],
        config_sha256={a['name']:sha(R/'configs'/(a['name']+'.json')) for a in arms},protocol_sha256=sha(R/'protocol.json'),
        reranker_runtime_sha256=sha(R/'reranker-runtime.json'),mock=PARENT['mock'],aiperf_version=PARENT['aiperf_version'],aiperf_exe=PARENT['aiperf_exe'],
        concurrency=[32,128],dispatch_seconds=60,grace_seconds=120,prime_per_arm=4,output_work_units=128,platform=platform.platform(),
        cpu_logical=psutil.cpu_count(),memory_available_bytes=psutil.virtual_memory().available,
        harness_sha256={n:sha(R/n) for n in ['prepare.py','run.py','analyze.py','paired_stats.py','verify.py','report.py']})
    save('manifest.json',manifest);save('plan.json',dict(groups=72,sequence=[a['name'] for a in arms]))
    print(json.dumps(dict(status='FROZEN',groups=72,candidate_sha256=sha(CANDIDATE),protocol_sha256=manifest['protocol_sha256']),ensure_ascii=False),flush=True)

if __name__=='__main__':main()
