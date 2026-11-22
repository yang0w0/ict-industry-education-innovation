"""Independent evidence and runtime-parameter checks, not a performance pass."""
import collections,json,math,psutil,time
from fractions import Fraction
from pathlib import Path
from prepare import R,read,sha,save

def main():
    m=read(R/'manifest.json');s=read(R/'summary.json');checks=[]
    def check(name,ok):checks.append(dict(name=name,passed=bool(ok)))
    check('all_72_complete',s['completed']==s['planned']==72 and s['all_complete'])
    check('all_audits_pass',s['all_audits_pass'])
    check('all_ports_closed',read(R/'closed.json').get('all_ports_free') is True)
    check('no_runtime_lock',not (R/'runtime.lock.json').exists())
    for p,h in m['artifacts'].items():check('artifact:'+p,sha(p)==h)
    for n,h in m['harness_sha256'].items():check('harness:'+n,sha(R/n)==h)
    check('protocol',sha(R/'protocol.json')==m['protocol_sha256'])
    check('rerank_runtime',sha(R/'reranker-runtime.json')==m['reranker_runtime_sha256'])
    request_count=0;errors=0;new_reuse=0;quantiles=0
    for a in s['arms']:
        f=R/'runs'/a['name'];rec=read(f/'receipt.json');rr=read(f/'requests-audited.json');request_count+=len(rr)
        check(a['name']+':60s',rec['aiperf_command'][rec['aiperf_command'].index('--benchmark-duration')+1]=='60')
        check(a['name']+':C',int(rec['aiperf_command'][rec['aiperf_command'].index('--concurrency')+1])==a['concurrency'])
        check(a['name']+':config',sha(R/'configs'/(a['name']+'.json'))==m['config_sha256'][a['name']])
        errors+=sum(not r['success'] for r in rr);new_reuse+=sum(r['cohort']=='NEW' and r['cached'] for r in rr)
        check(a['name']+':count',len(rr)==a['requests']==a['native_request_count'])
        success=[r for r in rr if r['success']];vv=sorted(r['raw_ttft_ms'] for r in success)
        for label,n,d in [('p99',99,100),('p95',95,100),('p55',55,100)]:
            expected=vv[(len(vv)*n+d-1)//d-1] if vv else None
            check(a['name']+':'+label,expected==a['raw_wire_ttft_ms'][label]);quantiles+=1
        check(a['name']+':tpot',bool(success) and abs(sum(r['tpot_ms'] for r in success)/len(success)-a['all']['tpot_ms']['mean'])<1e-8)
        processes=read(f/'processes.json');closed=read(f/'closures.json')
        check(a['name']+':owned_closed',{p['pid'] for p in processes}<={p['pid'] for p in closed} and all('cleanup_error' not in p for p in closed))
        for p in processes:
            try:alive=psutil.Process(p['pid']).create_time()<rec['finished_unix']
            except psutil.NoSuchProcess:alive=False
            check(a['name']+':dead:'+str(p['pid']),not alive)
            if p['name']=='reranker':
                args=p['args'];check(a['name']+':16threads',args[args.index('-t')+1]==args[args.index('-tb')+1]=='16')
                check(a['name']+':16slots',args[args.index('-np')+1]=='16' and args[args.index('-c')+1]=='4096')
    check('errors_zero',errors==0);check('new_reuse_zero',new_reuse==0)
    failures=[c for c in checks if not c['passed']]
    save('verification.json',dict(status='PASS' if not failures else 'FAIL',scope='evidence integrity and bookkeeping only; no performance or business semantic acceptance',
        checks=len(checks),failures=failures,requests=request_count,errors=errors,new_reuse=new_reuse,quantile_checks=quantiles,
        semantic_correctness='UNKNOWN',real_model_performance='NOT_RUN',completed=s['completed'],planned=72,created_unix=time.time()))
    print(json.dumps(dict(status='PASS' if not failures else 'FAIL',requests=request_count,errors=errors,new_reuse=new_reuse,checks=len(checks),failures=failures[:10])))
    if failures:raise SystemExit(1)

if __name__=='__main__':main()
