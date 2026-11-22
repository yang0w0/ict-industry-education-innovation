"""Verify the frozen full-module conditions and actual AIPerf records."""
import json,subprocess,time
from html.parser import HTMLParser
import psutil
from prepare import R,SOURCE,save,sha
from run import PORTS,free_ports

class Tables(HTMLParser):
    def __init__(self):super().__init__();self.expected=None;self.cells=0;self.links=[]
    def handle_starttag(self,tag,attrs):
        if tag=='table':self.expected=None
        if tag=='tr':self.cells=0
        if tag in ['td','th']:self.cells+=1
        if tag=='a':self.links.extend(v for k,v in attrs if k=='href')
    def handle_endtag(self,tag):
        if tag=='tr':
            if self.expected is None:self.expected=self.cells
            assert self.cells==self.expected

def main():
    started=time.perf_counter();m=json.loads((R/'manifest.json').read_text('utf-8'));s=json.loads((R/'summary.json').read_text('utf-8'))
    assert s['all_complete'] and s['all_audits_pass'] and len(s['arms'])==10
    assert subprocess.check_output(['git','-C',str(SOURCE),'rev-parse','HEAD'],text=True).strip()==m['source_commit']
    assert not subprocess.check_output(['git','-C',str(SOURCE),'status','--porcelain'],text=True).strip()
    for name,digest in m['source_sha256'].items():assert sha(SOURCE/name)==digest
    for name,digest in m['binaries'].items():assert sha(R/'bin'/name)==digest
    for name,key in [('inputs.jsonl','inputs_sha256'),('labels.jsonl','labels_sha256'),('primes.json','prime_sha256')]:assert sha(R/name)==m[key]
    total=0
    for a in s['arms']:
        name=a['name'];root=R/'runs'/name;r=json.loads((root/'receipt.json').read_text('utf-8'));c=a['concurrency'];full=a['full']
        assert r['state']=='complete' and r['export_complete'] and r['aiperf_exit_code']==0
        args=r['aiperf_command'];assert args[args.index('--concurrency')+1]==str(c);assert args[args.index('--benchmark-duration')+1]=='60'
        assert a['errors']==0 and a['cancelled']==0 and a['audit']['peak_client_inflight']==c
        assert a['audit']['payload_mismatch']==a['audit']['new_reused']==a['audit']['output_units_mismatch']==0
        assert a['audit']['complete_input_prefix']==1 and a['audit']['cohort_count_difference']<=1
        cfg=json.loads((R/'configs'/(name+'.json')).read_text('utf-8'));assert sha(R/'configs'/(name+'.json'))==m['config_sha256'][name]
        for path in ['cache','prefix','metrics','rate_limit','retry']:assert cfg[path]['enabled']==full
        assert cfg['cache']['l3']['enabled']==full and cfg['logging']['access_log']==full
        if full:
            assert cfg['cache']['l1']['admission']['enabled'] and cfg['cache']['l3']['stage1']['enabled']
            assert a['cache_after']['enabled'] and a['cache_after']['semantic_l3']['enabled']
            assert a['affinity_after']['enabled'] and a['ratelimit_after']['enabled']
            assert a['ratelimit_after']['rejected']==0
            assert (root/'metrics-after.json').exists()
        if name.endswith('FULL_SERIAL'):assert a['audit']['cache_upstream_started']==0
        before=json.loads((root/'nodes-before.json').read_text('utf-8'));after=json.loads((root/'nodes-after.json').read_text('utf-8'))
        for i,(b,e) in enumerate(zip(before,after)):
            for key,value in dict(base_latency_ms=120 if i<2 else 260,tpot_ms=8 if i<2 else 14,queue_threshold=16,
                queue_slope_ms=40,max_queue_delay_ms=1500,max_inflight=200,tpot_batch_profile='legacy',tpot_batch_threshold=6,
                tpot_batch_slope=.08,tpot_max_multiple=4,error_rate=0,overload_rate=0,unavailable_rate=0,rng_seed=20261114+i).items():assert b[key]==e[key]==value,(name,key)
            assert b['tokens_range']==e['tokens_range']==[128,128] and b['inflight']==e['inflight']==0
        closures=json.loads((root/'closures.json').read_text('utf-8'));assert not any(v.get('forced') or v.get('cleanup_error') for v in closures)
        assert r['ports_free']==PORTS;total+=a['requests']
    assert free_ports()==PORTS
    for path in (R/'runs').glob('*/processes.json'):
        for item in json.loads(path.read_text('utf-8')):
            if not psutil.pid_exists(item['pid']):continue
            try:cmd=psutil.Process(item['pid']).cmdline()
            except (psutil.NoSuchProcess,psutil.AccessDenied):continue
            assert cmd!=item['args'],item['pid']
    parser=Tables();parser.feed((R/'report.html').read_text('utf-8'));parser.close()
    for link in parser.links:
        if not link.startswith('http') and link.split('#')[0] not in ['verification.json','execution.json']:assert (R/link.split('#')[0]).is_file(),link
    save('verification.json',dict(status='PASS_FULL_MAIN_MODULE_COMPARISON',groups=10,requests=total,errors=0,new_reuse=0,
        source_commit=m['source_commit'],production_source_changed=False,all_ports_free=True,
        full_definition=m['main_module_definition'],experimental_defaults=m['experimental_defaults'],
        limitations=['single 60-second observation per explicit configuration','prefix workload has zero eligible reuse','rate limit passing path and no-fault retry only','Mock output quality and real GPU not validated'],
        validation_seconds=time.perf_counter()-started))
    pins={str(p.relative_to(R)).replace('\\','/'):sha(p) for p in R.rglob('*') if p.is_file() and p.suffix in ['.py','.json','.csv','.html','.jsonl'] and p.name not in ['verification.json','evidence-manifest.json','execution.json'] and 'qdrant' not in p.parts and '__pycache__' not in p.parts}
    save('evidence-manifest.json',pins)
    print('VERIFIED_FULL_COMPARISON',total,'requests',flush=True)

if __name__=='__main__':main()
