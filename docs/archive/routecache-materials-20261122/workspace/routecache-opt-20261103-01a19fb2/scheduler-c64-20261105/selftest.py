"""Offline real-stack construction and launch graph fixture; never spawns servers."""
import importlib.util
import json
from pathlib import Path
import subprocess
import time

HERE=Path(__file__).resolve().parent
BASE=HERE.parent
spec=importlib.util.spec_from_file_location('_scheduler_runner_fixture',HERE/'run.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
if not m.RUNTIME.exists():
    assets=m.run.read(BASE/'h64/a01/c064/nt/asset-verification.json')['assets']
    m.runtime=lambda:{name:{'path':assets[role]['path'],'sha256':assets[role]['sha256']}
        for name,role in [('control','gateway'),('candidate','gateway'),('mock','mock')]}
m.selftest()
identity=m.runtime()
root=HERE/'fixtures'/str(time.time_ns());state=root/'c064';state.mkdir(parents=True)
g=m.graph('B24')
stack=g.Stack(state,capacity=1024,base_name='nt',owner_root=root)
argvs=[];requests=[]
def spawn(name,argv,*args,**kwargs):
    argvs.append({'name':name,'argv':argv})
    return {'fixture':True}
def request(url,body=None,api_key=None,timeout=15,method=None):
    requests.append({'url':url,'method':method,'body_present':body is not None})
    if url.endswith('/v1/chat/completions'):
        return 200,{'X-Request-Id':'fixture-'+str(len(requests))},b'data: [DONE]\n\n'
    if url.endswith('/admin/status'):
        return 200,{},json.dumps({'inflight':0,'waiting':0,'decoding_tokens':0}).encode()
    if url.endswith('/metrics'):return 200,{},b'fixture 1\n'
    raise AssertionError('Disabled dependency or unexpected HTTP request: '+url)
def capture(out,tag):
    stack._write(Path(out)/'native'/f'cache-stats-{tag}.json',{'enabled':False,'note':'fixture'})
stack._spawn=spawn;stack._wait=lambda *args,**kwargs:None;stack._request=request;stack.capture_cache=capture
try:
    stack.start_dependencies()
    assert stack._dependencies_ready is False and not stack.processes
    stack.set_role('gateway')
    assert stack.template['cache']['enabled'] is False and stack.template['cache']['l3']['enabled'] is False
    batch=root/'batches/c064-gateway';batch.mkdir(parents=True)
    stack.start_arm('l3',batch,'offline-graph-fixture')
    prime=stack.prime('l3')
    assert prime['source_requests']==4 and prime['convergence']['not_applicable'] is True
    stack.snapshot(batch,'before');stack.snapshot(batch,'after')
    assert [a['name'] for a in argvs]==['mock','mock-slow','gateway']
    for a in argvs[:2]:
        assert a['argv'].count('-deterministic-request-seed=true')==1
        assert a['argv'][a['argv'].index('-max-inflight')+1]=='1024'
    assert argvs[-1]['argv'].count('-routing')==1
    assert argvs[-1]['argv'][argvs[-1]['argv'].index('-routing')+1]=='dynamic'
    assert not any('/collections/' in r['url'] or 'embeddings' in r['url'] or 'rerank' in r['url'] for r in requests)
    private=batch/'native/private/gateway.yaml'
    config_checks={}
    for variant in ('control','candidate'):
        check=subprocess.run([identity[variant]['path'],'-config',str(private),'-routing','dynamic','-check-config'],
            stdout=subprocess.PIPE,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
        (root/f'check-{variant}.log').write_bytes(check.stdout)
        config_checks[variant]={'exit_code':check.returncode,'binary_sha256':identity[variant]['sha256']}
        assert check.returncode==0,check.stdout.decode('utf-8','replace')
    receipt={'passed':True,'offline_only':True,'servers_spawned':0,'business_requests_sent':0,
        'stack_set_role_and_real_start_function_executed':True,'mocked_process_and_HTTP_boundaries':True,
        'four_prime_requests_and_no_convergence':True,'disabled_dependency_requests':0,
        'declared_process_names':[a['name'] for a in argvs],'config_checks':config_checks,
        'native_cli':'C64/w8/RP4/60s','input_sha256':m.run.sha(BASE/'sc64/data/requests.jsonl')}
    m.run.save(root/'receipt.json',receipt)
    m.run.save(HERE/'selftest-latest.json',{'fixture':str(root),'receipt_sha256':m.run.sha(root/'receipt.json'),**receipt})
    print(json.dumps(receipt))
finally:
    stack._release(tuple(stack._reservations))
