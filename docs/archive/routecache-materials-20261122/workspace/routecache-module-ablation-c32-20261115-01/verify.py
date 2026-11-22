"""Final checks of the actual benchmark evidence, pins, isolation and closure."""
import csv, json, math, subprocess, sys, time
import psutil
from html.parser import HTMLParser
from pathlib import Path
from prepare import R,SOURCE,W,save,sha
from run import PORTS,free_ports

class Tables(HTMLParser):
    def __init__(self):super().__init__();self.rows=[];self.current=0;self.expected=None;self.links=[]
    def handle_starttag(self,tag,attrs):
        if tag=='table':self.expected=None
        if tag=='tr':self.current=0
        if tag in ['td','th']:self.current+=1
        if tag=='a':self.links.extend(v for k,v in attrs if k=='href')
    def handle_endtag(self,tag):
        if tag=='tr':
            if self.expected is None:self.expected=self.current
            assert self.current==self.expected,(self.current,self.expected)
            self.rows.append(self.current)

def main():
    start=time.perf_counter();summary=json.loads((R/'summary.json').read_text('utf-8'))
    manifest=json.loads((R/'manifest.json').read_text('utf-8'));checks=[]
    assert summary['all_complete'] and summary['completed']==13 and summary['all_audits_pass']
    assert len(summary['arms'])==13
    assert subprocess.check_output(['git','-C',str(SOURCE),'rev-parse','HEAD'],text=True).strip()==manifest['source_commit']
    assert not subprocess.check_output(['git','-C',str(SOURCE),'status','--porcelain'],text=True).strip()
    for name,digest in manifest['source_sha256'].items():assert sha(SOURCE/name)==digest,name
    for name,digest in manifest['binaries'].items():assert sha(R/'bin'/name)==digest,name
    for key,name in [('inputs_sha256','inputs.jsonl'),('labels_sha256','labels.jsonl'),('prime_sha256','primes.json')]:assert sha(R/name)==manifest[key]
    checks.append('published source clean and unchanged; input and binary pins match')
    total=0
    for arm in summary['arms']:
        name=arm['name'];folder=R/'runs'/name;receipt=json.loads((folder/'receipt.json').read_text('utf-8'))
        assert receipt['state']=='complete' and receipt['export_complete'] and receipt['aiperf_exit_code']==0
        args=receipt['aiperf_command']
        for flag,value in [('--concurrency','32'),('--benchmark-duration','60'),('--benchmark-grace-period','120'),('--workers-max','4'),('--record-processors','2')]:assert args[args.index(flag)+1]==value,(name,flag)
        assert arm['errors']==0 and arm['cancelled']==0 and arm['audit']['peak_client_inflight']==32
        assert arm['audit']['complete_input_prefix']==1 and arm['audit']['cohort_count_difference']<=1
        assert arm['audit']['new_reused']==0 and arm['audit']['payload_mismatch']==0
        assert arm['audit']['output_units_mismatch']==0 and arm['audit']['raw_native_ttft_mismatch']==0
        if name=='M8_serial':assert arm['audit']['cache_upstream_started']==0
        assert receipt['ports_free']==PORTS
        closures=json.loads((folder/'closures.json').read_text('utf-8'))
        assert not any(x.get('forced') or x.get('cleanup_error') for x in closures)
        cfg=json.loads((R/'configs'/(name+'.json')).read_text('utf-8'))
        assert sha(R/'configs'/(name+'.json'))==manifest['config_sha256'][name],name
        exported=json.loads((folder/'aiperf/profile_export_aiperf.json').read_text('utf-8'))
        assert exported['aiperf_version']==manifest['aiperf_version']
        assert cfg['cache']['enabled']==(name in ['M8_exact','M8_semantic','M8_serial'])
        assert cfg['cache']['l3']['enabled']==(name in ['M8_semantic','M8_serial'])
        assert cfg['prefix']['enabled']==(name=='M9_dependency')
        assert cfg['metrics']['enabled']==(name=='M2')
        assert not cfg['metrics'].get('latency_phases',{}).get('enabled',False)
        assert cfg['rate_limit']['enabled']==(name=='M10')
        assert cfg['retry']['enabled']==(name=='M11_retry')
        assert cfg['logging']['access_log']==(name=='M1')
        before=json.loads((folder/'nodes-before.json').read_text('utf-8'));after=json.loads((folder/'nodes-after.json').read_text('utf-8'))
        for index,(a,b) in enumerate(zip(before,after)):
            assert a['deterministic_request_seed'] and b['deterministic_request_seed']
            assert a['inflight']==b['inflight']==0
            assert a['rng_seed']==b['rng_seed']==20261114+index
            for key,value in dict(base_latency_ms=120 if index<2 else 260,tpot_ms=8 if index<2 else 14,
                queue_threshold=16,queue_slope_ms=40,max_queue_delay_ms=1500,max_inflight=200,
                tpot_batch_profile='legacy',tpot_batch_threshold=6,tpot_batch_slope=.08,tpot_max_multiple=4,
                error_rate=0,overload_rate=0,unavailable_rate=0).items():assert a[key]==b[key]==value,(name,index,key)
            assert a['tokens_range']==b['tokens_range']==[128,128]
        total+=arm['requests']
    checks.append('13 primary groups: actual C32 raw I/O peak, 60s command, 50/50 prefix, no errors, no NEW reuse')
    diagnostic=json.loads((R/'diagnostic-summary.json').read_text('utf-8'))
    assert len(diagnostic['arms'])==3
    diag_total=0
    for a in diagnostic['arms']:
        assert a['audit']=='PASS' and a['n']==a['aiperf_metrics']['requests']
        assert a['aiperf_metrics']['errors']==0
        assert a['coverage_ratio']['n']+a['coverage_missing_cached']==a['n']
        assert a['coverage_missing_origin']==0
        assert .90<a['coverage_ratio']['mean']<=1.01
        diag_total+=a['n']
    checks.append('three diagnostic groups joined by request ID; origin phase coverage verified; cache first-content markers missing and disclosed')
    routing=json.loads((R/'routing-decision-audit.json').read_text('utf-8'))
    route_group=next(a for a in diagnostic['arms'] if a['name']=='P_M7')
    assert routing['n']==route_group['n']==sum(routing['strategies'].values())
    assert 0<=routing['slow_selected_when_fast_had_lower_cost_inside_epsilon']<=routing['slow_selected']<=routing['n']
    checks.append('routing candidate-score evidence joined to all P_M7 business requests')
    document=(R/'report.html').read_text('utf-8');parser=Tables();parser.feed(document);parser.close()
    assert len(parser.rows)>100
    for link in parser.links:
        if link.startswith('http'):continue
        assert (R/link.split('#')[0]).is_file(),link
    checks.append('HTML tables align and local links resolve')
    assert free_ports()==PORTS
    checks.append('all owned experiment ports released')
    for path in (R/'runs').glob('*/processes.json'):
        for item in json.loads(path.read_text('utf-8')):
            if not psutil.pid_exists(item['pid']):continue
            try:cmdline=psutil.Process(item['pid']).cmdline()
            except (psutil.NoSuchProcess,psutil.AccessDenied):continue
            assert cmdline!=item['args'],('owned process still alive',item['pid'])
    checks.append('recorded owned process commands no longer running')
    # These are end-of-run provenance pins; raw performance remains Mock-only.
    assets=[W/'tools/l3/qdrant/qdrant.exe',W/'tools/l3/llamacpp/llama-server.exe',
        W/'tools/l3/models/bge-small-zh-v1.5-f16.gguf',W/'tools/l3/models/bge-reranker-base-q4_k_m.gguf']
    dependency_pins={str(p.relative_to(W)):dict(sha256=sha(p),size_bytes=p.stat().st_size,mtime_ns=p.stat().st_mtime_ns) for p in assets}
    save('dependency-pins-after-run.json',dependency_pins)
    provenance=json.loads((R/'harness-provenance.json').read_text('utf-8'))
    provenance['final_authored_sha256']={name:sha(R/name) for name in provenance['adapted_sha256']}
    provenance['scope']='adapted_sha256 records bootstrap; final_authored_sha256 records delivered scripts. Execution timing remains live until execute.py exits.'
    save('harness-provenance.json',provenance)
    output_pins={str(p.relative_to(R)).replace('\\','/'):sha(p) for p in R.rglob('*') if p.is_file() and p.suffix in ['.py','.csv','.html','.json','.jsonl'] and p.name not in ['evidence-manifest.json','verification.json','execution.json'] and 'qdrant' not in p.parts and '__pycache__' not in p.parts}
    save('evidence-manifest.json',output_pins)
    result=dict(status='PASS_MEASUREMENTS_WITH_DOCUMENTED_ISOLATION_LIMITS',primary_groups=13,diagnostic_groups=3,
        primary_requests=total,diagnostic_requests=diag_total,errors=0,new_reuse=0,checks=checks,
        all_ports_free=True,production_source_changed=False,solutions_implemented=False,real_gpu='NOT_RUN',
        strict_isolation_limitations=['M7 includes required registry/collector','M9 requires dynamic routing','L1/L2/SingleFlight have no independent switches','mandatory protocol/config/bootstrap modules are fixed'],
        validation_seconds=time.perf_counter()-start)
    save('verification.json',result)
    print(json.dumps(result,ensure_ascii=False),flush=True)

if __name__=='__main__':main()
