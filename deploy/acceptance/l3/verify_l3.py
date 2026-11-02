#!/usr/bin/env python3
"""Small real CPU L3 correctness scenario; never a performance qualification."""
import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import platform
import signal
import shutil
import socket
import subprocess
import time
import urllib.error
import urllib.request
import uuid
import l3ctl as L
from install_resources import digest,install,uninstall


def read_rows(path):
    if not path.exists():return []
    if path.stat().st_size>16*1024*1024:raise ValueError('Synthetic correctness log exceeds bound')
    rows=[]
    for line in path.read_text(encoding='utf-8',errors='replace').splitlines():
        start=line.find('{')
        if start<0:continue
        try:row=json.loads(line[start:])
        except ValueError:continue
        if isinstance(row,dict):rows.append(row)
    return rows


def wait_for(test,seconds=15):
    until=time.monotonic()+seconds
    while time.monotonic()<until:
        value=test()
        if value:return value
        time.sleep(.1)
    return None


def http(url,body=None,key=None,method=None):
    headers={'Content-Type':'application/json'}
    if key:headers['Authorization']='Bearer '+key
    raw=None if body is None else json.dumps(body).encode()
    try:response=urllib.request.urlopen(urllib.request.Request(url,data=raw,method=method,headers=headers),timeout=20)
    except urllib.error.HTTPError as error:response=error
    with response:
        content=response.read(4*1024*1024+1)
        if len(content)>4*1024*1024:raise ValueError('Synthetic response exceeds bound')
        return response.status,dict(response.headers),content


def content_text(raw):
    text=''
    for line in raw.decode('utf-8').splitlines():
        if not line.startswith('data:'):continue
        data=line[5:].strip()
        if not data or data=='[DONE]':continue
        event=json.loads(data)
        for choice in event.get('choices',[]):
            content=choice.get('delta',{}).get('content')
            if isinstance(content,str):text+=content
    return text


def complete_stream(raw):
    events=[line[5:].strip() for line in raw.decode('utf-8').splitlines() if line.startswith('data:')]
    return bool(events) and events[-1]=='[DONE]' and events.count('[DONE]')==1 and raw.endswith((b'\n\n',b'\r\n\r\n'))


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--resources',required=True,type=Path);parser.add_argument('--manifest-sha256',required=True);parser.add_argument('--gateway',required=True,type=Path);parser.add_argument('--mock',required=True,type=Path);parser.add_argument('--output',required=True,type=Path);parser.add_argument('--isolated-build-host',action='store_true')
    args=parser.parse_args()
    if not args.isolated_build_host or os.environ.get('ROUTECACHE_ISOLATED_BUILD')!='1' or platform.system()!='Linux':raise ValueError('Explicit isolated Linux CI host required')
    if not args.output.is_absolute() or args.output.exists():raise ValueError('Use a new absolute scenario output')
    out=args.output;out.mkdir(parents=True);evidence=out/'evidence';evidence.mkdir();logs=out/'logs';logs.mkdir();private=out/'private';private.mkdir()
    state=private/'state';installed=private/'installed';upgrade=private/'installed-upgrade';processes=[];results=[];failures=[];owned_stopped=False;lifecycle={}
    business='ci-'+uuid.uuid4().hex;tenant_b='ci-'+uuid.uuid4().hex;admin='ci-'+uuid.uuid4().hex
    source=subprocess.check_output(['git','-C',str(Path(__file__).resolve().parents[3]),'rev-parse','HEAD'],text=True).strip()
    seed='怎样重置账户密码？';paraphrase='怎么重置账户密码？'
    runtime_profiles={}
    try:
        manifest=L.verify(args.resources,args.manifest_sha256)
        if manifest.get('source_commit')!=source:raise ValueError('L3 resources and gateway scenario must use the same source candidate')
        install(args.resources,installed,args.manifest_sha256)
        L.configure(installed,state,args.manifest_sha256,49390)
        health=L.start(state);L.save(evidence/'actual-dependency-health.json',health)
        L.save(evidence/'actual-model-probe.json',L.probe(state))
        # All load is serial and explicitly small; existing Mock capacity and
        # latency defaults are unchanged. This is not a concurrency search.
        for port in (49394,49395):
            with socket.socket() as check:check.bind(('127.0.0.1',port))
        def spawn(name,argv,environment=None):
            with (logs/(name+'.log')).open('ab') as output:
                process=subprocess.Popen(list(map(str,argv)),cwd=private,env=environment,stdout=output,stderr=subprocess.STDOUT,start_new_session=True)
            processes.append(process);return process
        mock=spawn('mock',[args.mock,'-addr','127.0.0.1:49395','-model-name','test-l3-model','-node-id','test-l3-owned','-seed','20261102'])
        if not wait_for(lambda: _ready('http://127.0.0.1:49395/health',mock),30):raise ValueError('Owned Mock did not become ready')
        cfg={'server':{'listen':'127.0.0.1:49394','read_header_timeout_ms':10000},
             'auth':{'api_keys':[business,tenant_b],'key_tenants':{business:'test-l3-tenant-a',tenant_b:'test-l3-tenant-b'},'admin_api_keys':[admin],'allow_anonymous':False,'allow_admin_with_api_key':False},
             'models':[{'name':name,'backend_model':'test-l3-model','cache_revision':'task-a','max_context':32768,
                        'endpoints':[{'id':name+'-endpoint','url':'http://127.0.0.1:49395','weight':1}]} for name in ('test-l3-model','test-l3-model-b')],
             'logging':{'level':'info','access_log':True},'routing':{'max_concurrency_per_instance':200},
             'upstream':{'response_header_timeout_ms':30000},'collector':{'health_interval_ms':3000,'metrics_interval_ms':5000},
             'prefix':{'enabled':False},'metrics':{'enabled':True,'stats_interval_ms':5000},
             'cache':{'enabled':True,'l1':{'max_entries':1000,'ttl_seconds':300,'admission':{'enabled':True,'min_frequency':2,'counters':16384,'reset_after':100000}},
                      'l2':{'driver':'memory','ttl_seconds':300},'policy':{'allow_non_zero_temperature':False,'deny_tools':True,'deny_stream':False}}}
        cfg['cache']['l3']=json.loads((state/'gateway-l3-overlay.json').read_text())['cache']['l3']
        default_l3=copy.deepcopy(cfg['cache']['l3'])
        # This slow CPU correctness profile does not qualify the deployed 45ms
        # budget. It only changes this scenario's new private gateway copy.
        cfg['cache']['l3']['query_budget_ms']=15000
        cfg['cache']['l3']['embedding']['timeout_ms']=5000
        cfg['cache']['l3']['reranker']['timeout_ms']=10000
        runtime_profiles={'deployment_defaults':{'query_budget_ms':45,'embedding_timeout_ms':60,'reranker_timeout_ms':200},
                          'cpu_correctness':{'query_budget_ms':15000,'embedding_timeout_ms':5000,'reranker_timeout_ms':10000},
                          'threshold':.92,'margin':.08,'performance_qualification':False}
        L.save(evidence/'runtime-profiles.json',runtime_profiles)
        L.save(private/'gateway.yaml',cfg)
        env=os.environ.copy();env['MAAS_GATEWAY_ENABLE_L3_DIAGNOSTICS']='1'
        subprocess.run([str(args.gateway),'-config',str(private/'gateway.yaml'),'-check-config'],check=True,env=env,stdout=subprocess.DEVNULL)
        gateway=spawn('gateway',[args.gateway,'-config',private/'gateway.yaml'],env)
        if not wait_for(lambda:_ready('http://127.0.0.1:49394/readyz',gateway),60):raise ValueError('Owned L3 gateway did not become ready')
        base='http://127.0.0.1:49394'
        config=L.load(state)
        def points():return L.request(f"http://127.0.0.1:49390/collections/{config['collection']}/points/scroll",{'limit':128,'with_payload':True,'with_vector':False},'POST')['result']['points']
        def call(identity,text,expected,model='test-l3-model',key=business):
            status,headers,body=http(base+'/v1/chat/completions',{'model':model,'stream':True,'temperature':0,'max_tokens':24,'messages':[{'role':'user','content':text}]},key)
            rid=headers.get('X-Request-Id',headers.get('X-Request-ID',''))
            row=wait_for(lambda:next((r for r in read_rows(logs/'gateway.log') if r.get('request_id')==rid and r.get('msg')=='request'),None))
            stages=((row or {}).get('l3_diagnostic') or {}).get('stages',[])
            find_mock=lambda:next((r for r in read_rows(logs/'mock.log') if r.get('request_id')==rid and r.get('event')=='mock_request_stages'),None)
            mock_row=wait_for(find_mock,3) if expected in ('origin','low_confidence') else find_mock()
            answer=content_text(body);stream_complete=complete_stream(body)
            actual={'case_id':identity,'expected':expected,'status':status,'request_id':rid,
                    'cache_status':headers.get('X-Cache-Status'),'cache_layer':headers.get('X-Cache-Layer'),
                    'semantic_query_ms':headers.get('X-Semantic-Query-Ms'),'semantic_reason':(row or {}).get('semantic_reason'),
                    'content_sha256':hashlib.sha256(answer.encode()).hexdigest(),'nonempty_content':bool(answer),
                    'stream_complete':stream_complete,
                    'access_row_observed':row is not None,'trace_stages':stages,'mock_request_observed':mock_row is not None,
                    'runtime_profile':'deployment-defaults' if expected=='default_budget' else 'cpu-correctness'}
            (evidence/(identity+'.response.sse')).write_bytes(body)
            passed=status==200 and row is not None and bool(answer) and stream_complete
            if expected=='origin':passed &= actual['cache_status']=='MISS' and actual['cache_layer']!='L3' and actual['mock_request_observed']
            elif expected=='exact':passed &= actual['cache_status']=='HIT' and actual['cache_layer'] in ('L1','L2') and not actual['mock_request_observed']
            elif expected=='semantic':
                final=next((s for s in stages if s.get('stage')=='final'),{})
                seed_ids={str(p['id']) for p in points() if (p.get('payload') or {}).get('question')==seed}
                passed &= actual['cache_layer']=='L3' and actual['cache_status']=='HIT' and not actual['mock_request_observed']
                passed &= all(any(s.get('stage')==name and s.get('status')=='completed' for s in stages) for name in ('embedding','rerank'))
                passed &= any(s.get('stage')=='qdrant' for s in stages) and final.get('reason')=='accepted' and str(final.get('profile_id')) in seed_ids
                passed &= actual['content_sha256']==results[0]['content_sha256'] and text!=seed
            elif expected=='low_confidence':
                passed &= actual['cache_layer']!='L3' and actual['mock_request_observed'] and actual['semantic_reason'] in ('low_score','low_margin')
            elif expected=='default_budget':
                # A safe miss under this budget is retained as a miss, never a
                # semantic or latency pass. A real hit still requires provenance.
                if actual['cache_layer']=='L3':
                    passed &= actual['cache_status']=='HIT' and not actual['mock_request_observed']
                    passed &= any(s.get('stage')=='qdrant' for s in stages)
                    passed &= any(s.get('stage')=='final' and s.get('reason')=='accepted' for s in stages)
                else:
                    mock_row=wait_for(find_mock,3)
                    actual['mock_request_observed']=mock_row is not None
                    passed &= actual['cache_status']=='MISS' and mock_row is not None
                    passed &= actual['semantic_reason'] in ('timeout','dependency_error','no_candidates','low_score','low_margin','busy','budget','breaker_open')
            actual['passed']=bool(passed);results.append(actual)
            if not passed:failures.append(identity)
            L.save(evidence/'cases.json',results);return actual
        call('01-first-miss',seed,'origin')
        indexed=wait_for(lambda:any((p.get('payload') or {}).get('question')==seed for p in points()),60)
        if not indexed:failures.append('seed_profile_not_observed_in_actual_qdrant')
        L.save(evidence/'seed-qdrant-points.json',points())
        call('02-exact-repeat',seed,'exact')
        call('03-semantic-paraphrase',paraphrase,'semantic')
        call('04-unrelated','太阳的表面温度是多少？','origin')
        call('05-low-confidence','如何修改账户的登录方式？','low_confidence')
        call('06-model-isolation',seed,'origin',model='test-l3-model-b')
        call('07-tenant-isolation',seed,'origin',key=tenant_b)
        registration={'Name':'test-l3-model','BackendModel':'test-l3-model','CacheRevision':'task-b',
                      'Endpoints':[{'ID':'test-l3-model-endpoint','URL':'http://127.0.0.1:49395','Weight':1}]}
        registered,_,_=http(base+'/admin/models',registration,admin)
        if registered!=200:failures.append('task_revision_registration_failed')
        readback_status,_,readback=http(base+'/admin/models',key=admin)
        mapping=json.loads(readback)
        if readback_status!=200 or not any(m.get('name')=='test-l3-model' and m.get('cache_revision')=='task-b' for m in mapping.get('models',[])):failures.append('task_revision_readback_mismatch')
        call('08-task-revision-isolation',seed,'origin')
        (state/'retained-user-data.txt').write_text('retained user data\n')
        # Same-version program upgrade proves that this install path preserves
        # the actual Qdrant data and instance settings; it is not a new-version claim.
        before=L.load(state);before_points={str(p['id']) for p in points()}
        with L.operation(state):L.stop_inner(state)
        install(args.resources,upgrade,args.manifest_sha256,upgrade_state=state)
        L.start(state)
        after=L.load(state);after_points={str(p['id']) for p in points()}
        retained=all(before[key]==after[key] for key in ('instance_id','ports','collection','knowledge_revision','model_asset_sha256'))
        retained &= before_points<=after_points and (state/'retained-user-data.txt').exists()
        lifecycle={'same_version_upgrade':True,'configuration_preserved':bool(retained),'qdrant_points_before':len(before_points),'qdrant_points_after':len(after_points)}
        L.save(evidence/'upgrade-receipt.json',lifecycle)
        if not retained:failures.append('upgrade_did_not_preserve_owned_state')
        # Reopen a new gateway with the unmodified deployment overlay and fresh
        # in-memory L1/L2. Reuse only this scenario's real persisted L3 profiles.
        os.killpg(gateway.pid,signal.SIGTERM);gateway.wait(timeout=12)
        cfg['cache']['l3']=default_l3
        L.save(private/'gateway.yaml',cfg)
        gateway=spawn('gateway',[args.gateway,'-config',private/'gateway.yaml'],env)
        if not wait_for(lambda:_ready('http://127.0.0.1:49394/readyz',gateway),60):raise ValueError('Default-budget owned L3 gateway did not become ready')
        observed=call('09-deployment-budget-observation',paraphrase,'default_budget')
        L.save(evidence/'deployment-budget-observation.json',{
            'case':observed,'profile':runtime_profiles['deployment_defaults'],
            'semantic_hit_observed':observed['cache_layer']=='L3','performance_qualification':False,
            'scope':'single actual default-budget request; miss and fallback are retained, no latency target is certified'})
    except Exception as error:
        failures.append('scenario_exception:'+type(error).__name__)
        L.save(evidence/'exception.json',{'type':type(error).__name__,'message':str(error)})
    finally:
        for process in reversed(processes):
            if process.poll() is None:
                os.killpg(process.pid,signal.SIGTERM)
                try:process.wait(timeout=12)
                except subprocess.TimeoutExpired:os.killpg(process.pid,signal.SIGKILL);process.wait()
        if state.exists() and (state/'instance.json').exists():
            try:
                with L.operation(state):L.stop_inner(state)
                owned_stopped=True
                L.save(evidence/'uninstall-receipt.json',uninstall(installed,state))
                if upgrade.exists():L.save(evidence/'upgrade-uninstall-receipt.json',uninstall(upgrade,state))
                if not (state/'retained-user-data.txt').exists():failures.append('user_data_retention_not_verified')
            except Exception as error:failures.append('cleanup_failed:'+type(error).__name__)
        # Only synthetic cases and scrubbed logs are uploaded. Raw config stays private.
        if (state/'logs').exists():
            for path in (state/'logs').glob('*.log'):
                shutil.copy2(path,logs/('l3-native-'+path.name))
        for name in ('stop-evidence.json','port-evidence.json','confirmed-stop.json','upgrade-transition.json'):
            if (state/name).exists():shutil.copy2(state/name,evidence/name)
        for path in logs.glob('*.log'):
            text=path.read_text(encoding='utf-8',errors='replace')
            for secret in (business,tenant_b,admin):text=text.replace(secret,'<redacted>')
            path.write_text(text,encoding='utf-8')
        receipt={'schema':'routecache_cpu_l3_acceptance_v1','source_commit':source,'resource_manifest_sha256':args.manifest_sha256,
                 'success':not failures,'cases':results,'failures':failures,'owned_processes_stopped':owned_stopped,
                 'lifecycle':lifecycle,
                 'score_threshold':0.92,'margin':0.08,'runtime_profiles':runtime_profiles,'concurrency':1,
                 'model_sources':'actual pinned BGE GGUF through CPU llama.cpp and independent Qdrant',
                 'backend':'existing Go Mock via actual Go gateway; no bypass','performance_qualification':False}
        L.save(evidence/'l3-acceptance-receipt.json',receipt);print(json.dumps(receipt,ensure_ascii=False))
    return 0 if not failures else 1


def _ready(url,process):
    if process.poll() is not None:raise ValueError('Owned service exited during readiness')
    try:return http(url)[0]==200
    except OSError:return False


if __name__=='__main__':raise SystemExit(main())
