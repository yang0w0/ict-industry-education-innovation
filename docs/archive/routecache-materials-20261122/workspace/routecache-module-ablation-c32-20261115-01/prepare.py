"""Pin the C32 counterpart to the completed C128 experiment; no source rebuild."""
import copy,hashlib,json,os,platform,shutil,subprocess,time
from pathlib import Path
import psutil

R=Path(__file__).resolve().parent
W=R.parent
SOURCE=W/'routecache-stage-delivery-20261106/ch15-main'
CLIENT=W/'aiperf-mock-c200-60s-20261103-002925-0bb14c'
PRIOR=W/'routecache-module-ablation-c128-20261114-01'
C=32

def save(name,value):
    p=R/name;p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

def sha(path):
    with Path(path).open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()

def main():
    started=time.perf_counter()
    assert not (R/'manifest.json').exists(),'already prepared; do not overwrite a frozen experiment'
    old=json.loads((PRIOR/'manifest.json').read_text('utf-8'))
    verified=json.loads((PRIOR/'verification.json').read_text('utf-8'))
    assert verified['errors']==0 and verified['all_ports_free']
    assert subprocess.check_output(['git','-C',str(SOURCE),'rev-parse','HEAD'],text=True).strip()==old['source_commit']
    assert not subprocess.check_output(['git','-C',str(SOURCE),'status','--porcelain'],text=True).strip()
    for name,digest in old['source_sha256'].items():assert sha(SOURCE/name)==digest,name
    for name in ['bin','temp','mmap','configs','runs','dependencies']:(R/name).mkdir(exist_ok=True)
    t=time.perf_counter()
    for name,key in [('inputs.jsonl','inputs_sha256'),('labels.jsonl','labels_sha256'),('primes.json','prime_sha256')]:
        assert sha(PRIOR/name)==old[key];shutil.copy2(PRIOR/name,R/name);assert sha(R/name)==old[key]
    input_seconds=time.perf_counter()-t;t=time.perf_counter()
    for name,digest in old['binaries'].items():
        assert sha(PRIOR/'bin'/name)==digest;shutil.copy2(PRIOR/'bin'/name,R/'bin'/name);assert sha(R/'bin'/name)==digest
    reuse_seconds=time.perf_counter()-t
    order=['D0','B0','M1','M2','M7','M8_exact','M8_serial','M8_semantic','M9_dependency','M10','M11_retry','B1','B2']
    arms=[]
    for name in order:
        arm=copy.deepcopy(next(a for a in old['arms'] if a['name']==name));arm.pop('supplement',None)
        if name=='B1':arm['title']='结束基线一'
        if name=='B2':arm['title']='结束基线二'
        if name=='M8_semantic':arm['title']='M8 L3 staged 协调模式对照'
        cfg=(PRIOR/'configs'/(name+'.json')).read_bytes()
        (R/'configs'/(name+'.json')).write_bytes(cfg);arms.append(arm)
    shutil.copy2(PRIOR/'summary.json',R/'c128-reference-summary.json')
    manifest=copy.deepcopy(old)
    manifest.update(schema='module-ablation-c32-v1',concurrency=C,arms=arms,created_unix=time.time(),
        platform=platform.platform(),memory_available_bytes=psutil.virtual_memory().available,
        disk_free_bytes=shutil.disk_usage(R).free,reference_experiment=PRIOR.name,
        reference_summary_sha256=sha(R/'c128-reference-summary.json'),
        config_sha256={name:sha(R/'configs'/(name+'.json')) for name in order},
        binary_reuse='Identical SHA256 binaries from completed C128 run; no rebuild.',
        primary_change='AIPerf concurrency 128 -> 32. Workload, output units, Mock curves, seeds, configs and quality gates unchanged.',
        timings=dict(inputs_validation_seconds=input_seconds,build_seconds=0,binary_reuse_seconds=reuse_seconds,
            preparation_seconds=time.perf_counter()-started))
    manifest['limitations']=[x.replace('C128','C32') for x in old['limitations']]
    save('manifest.json',manifest)
    print('PREPARED_C32',json.dumps(dict(arms=len(arms),source_commit=manifest['source_commit'],seconds=manifest['timings']['preparation_seconds'])),flush=True)

if __name__=='__main__':main()
