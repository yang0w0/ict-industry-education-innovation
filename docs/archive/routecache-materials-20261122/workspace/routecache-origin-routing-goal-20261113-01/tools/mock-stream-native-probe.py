"""Granted-only old/new Mock SSE controls with real guarded Store/Qdrant Put.

This is a schema-only synthetic response fixture, not mathematical gold or C32.
"""
import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import time
import httpx
import bench as b
import local_compare as a
import run as helper
from health_ledger_v2 import drain_from_log,strict_stop

ROOT=Path(__file__).resolve().parents[1]
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
question='Please describe a result cache.'
expected='[mock:mock-1] 针对「'+question+'」的回答：'+''.join(('这是','用于','压测','的','模拟','输出','内容。')[i%7] for i in range(127))

def decode(response,stream):
    if not stream:return response.json()['choices'][0]['message']['content'],0
    text=[];empty_roles=0;done=0
    for line in response.text.splitlines():
        if not line.startswith('data:'):continue
        payload=line[5:].strip()
        if payload=='[DONE]':done+=1;continue
        obj=json.loads(payload)
        for c in obj.get('choices',[]):
            delta=c.get('delta') or {}
            empty_roles+=delta.get('role')=='' and 'role' in delta
            if delta.get('content'):text.append(delta['content'])
    assert done==1
    return ''.join(text),empty_roles

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--grant',type=Path,required=True);ap.add_argument('--gateway',type=Path,required=True);ap.add_argument('--gateway-sha256',required=True);ap.add_argument('--new-mock',type=Path,required=True);ap.add_argument('--name',required=True);args=ap.parse_args()
    grant=a.read(args.grant);assert grant['state']=='GRANTED' and grant['owner_thread']=='01a1d27a-5d9d-7303-9ee8-a0c26b83976a'
    assert grant['not_before_unix']<=time.time()<grant['expires_unix']
    out=(ROOT/'service'/args.name).resolve();assert out.is_relative_to(ROOT/'service');out.mkdir(parents=True,exist_ok=False)
    old_mock=ROOT/'build-minimal-v11/mock-backend.exe';assert sha(old_mock)=='0d31b83b006b2830c8631bc0b60654cec58813d03de655ce23cbaacc59309490'
    assert args.gateway.resolve().is_relative_to(ROOT) and args.new_mock.resolve().is_relative_to(ROOT)
    assert sha(args.gateway)==args.gateway_sha256
    assert sha(args.new_mock)=='28ea7e8989df5a69216199d68466ab87065b913eb5fc9ffb084a9d7ed676681a'
    a.save(out/'PROTOCOL.json',dict(grant=str(args.grant),grant_sha256=sha(args.grant),started_unix=time.time(),gateway=str(args.gateway),gateway_sha256=args.gateway_sha256,new_mock=str(args.new_mock),new_mock_sha256=sha(args.new_mock),old_mock_sha256=sha(old_mock),script_sha256=sha(Path(__file__)),question=question,expected_text=expected,scope='three schema controls only; not math correctness or native performance'))
    profile=a.read(ROOT/'tools/full-profile.json');a.REQUIRED_ENVIRONMENT={k:str(v) for k,v in profile['required_environment'].items()};a.GATEWAY=args.gateway.resolve();a.PORTS=(39111,)
    window=ROOT/'performance-window.json';assert a.read(window)['state']=='RELEASED'
    a.save(window,dict(state='ACTIVE',pid=os.getpid(),scope='Mock role three-arm native schema controls; no AIPerf',grant_sha256=sha(args.grant)))
    dependencies=[];qd=None;results=[];failure=None
    try:
        dependencies=b.start_dependencies(out,fresh_judge=True)
        bank=out/'bank';bank.mkdir();cfg=a.read(b.HIST.parent/'dependencies/qdrant.yaml');cfg['service'].update(http_port=38333,grpc_port=38334)
        for key,name in [('storage_path','storage'),('snapshots_path','snapshots'),('temp_path','temp')]:cfg['storage'][key]=str(bank/name)
        a.save(bank/'qdrant.yaml',cfg);helper.RUN=out
        qd=helper.start_owned('qdrant',[str(ROOT.parent/'tools/l3/qdrant/qdrant.exe'),'--config-path',str(bank/'qdrant.yaml'),'--disable-telemetry'],a.h.Q+'/healthz',[38333,38334])
        vector_path=ROOT/'banks/initial/collections'/profile['collection']/'config.json';vectors=a.read(vector_path)['params']['vectors']
        with httpx.Client(trust_env=False,timeout=15) as client:
            for name,mock,stream,allowed in [('old-stream',old_mock,True,False),('new-stream',args.new_mock.resolve(),True,True),('old-nonstream',old_mock,False,True)]:
                arm=out/name;arm.mkdir();cluster=a.Cluster(arm);gw=None;a.MOCK=mock
                collection='origin_mock_role_'+name.replace('-','_')
                response=client.put(a.h.Q+'/collections/'+collection,json=dict(vectors=vectors));response.raise_for_status()
                try:
                    cluster.start()
                    body=dict(model=a.h.MODEL,messages=[dict(role='user',content=question)],temperature=0,max_tokens=128,stream=stream)
                    raw=client.post('http://127.0.0.1:39111/v1/chat/completions',json=body);raw.raise_for_status();(arm/'mock-direct-response.bin').write_bytes(raw.content)
                    direct,empty_roles=decode(raw,stream);assert direct==expected
                    if stream:assert (empty_roles>0)==(name=='old-stream')
                    # Reuse the already exercised empty-bank native fixture,
                    # keeping the production benchmark configuration separate.
                    config=b.remap(copy.deepcopy(a.read(ROOT/'handoff/qualified-minimal-v11-01/INTEGER-HTTP-PROTOCOL.json')['config']))
                    config['server']['listen']='127.0.0.1:38090'
                    config['models'][0]['endpoints']=[dict(id='mock-role',url='http://127.0.0.1:39111',weight=1)]
                    config['cache']['l3']['vector_store']['collection']=collection
                    config['cache']['l3']['reuse_shadow'].update(enabled=False,mode='shadow')
                    gw=a.Gateway.__new__(a.Gateway);gw.__init__(arm/'gateway',config);gw.wait_index(0)
                    before=gw.stats();headers={'Authorization':'Bearer '+a.h.KEY}
                    received=client.post(a.h.BASE+'/v1/chat/completions',headers=headers,json=body);received.raise_for_status();(arm/'gateway-response.bin').write_bytes(received.content)
                    text,_=decode(received,stream);assert text==expected and received.headers.get('X-Cache-Status')=='MISS'
                    deadline=time.monotonic()+(8 if allowed else .75)
                    while True:
                        after=gw.stats();sem=after.get('semantic_l3') or {};rpc=((sem.get('rpc') or {}).get('background') or {}).get('vector_put',0)
                        if allowed and sem.get('stores',0)>0 and rpc>0:break
                        if time.monotonic()>=deadline:break
                        time.sleep(.1)
                    count=client.post(a.h.Q+'/collections/'+collection+'/points/count',json=dict(exact=True));count.raise_for_status();points=count.json()['result']['count']
                    if allowed:
                        assert sem.get('stores',0)>0 and rpc>0 and points>0,'schema-positive must actually Store and Put'
                        repeated=client.post(a.h.BASE+'/v1/chat/completions',headers=headers,json=body);repeated.raise_for_status();assert decode(repeated,stream)[0]==expected
                        assert repeated.headers.get('X-Cache-Status')=='HIT' and repeated.headers.get('X-Cache-Layer') in ('L1','L2')
                    else:assert after.get('stores',0)==0 and sem.get('stores',0)==0 and rpc==0 and points==0
                    result=dict(case=name,stream=stream,allowed_expected=allowed,mock_sha256=sha(mock),gateway_sha256=sha(args.gateway),config_sha256=sha(arm/'gateway/config.json'),empty_role_packets=empty_roles,semantic_before=before.get('semantic_l3'),semantic_after=sem,actual_point_count=points,answer_contract='schema_only; no mathematical truth assertion')
                    a.save(arm/'OBSERVATION.json',result);results.append(result)
                finally:
                    if gw is not None and hasattr(gw,'proc'):
                        if hasattr(gw,'client'):gw.close()
                        else:a.close_owned(gw.proc,gw.log,arm/'gateway/closed.json')
                    cluster.close()
                    if (arm/'gateway/gateway.log').exists():
                        ack,log_sha,n=drain_from_log(arm/'gateway/gateway.log');a.save(arm/'DRAIN.json',dict(raw_count=n,log_sha256=log_sha,ack=ack,strict=strict_stop(ack)))
    except BaseException as error:
        failure=repr(error);raise
    finally:
        if qd:a.close_owned(*qd,out/'qdrant-closed.json')
        for role,proc,log in reversed(dependencies):a.close_owned(proc,log,out/(role+'-closed.json'))
        closures=[(p,a.read(p)) for p in out.rglob('*-closed.json')]+[(p,a.read(p)) for p in out.glob('*/gateway/closed.json')]
        invalid=[str(p.relative_to(out)) for p,d in closures if d.get('forced') is not False or d.get('exit_code') not in ((0,) if p.name=='closed.json' or p.name.startswith('mock-') else (0,3221225786))]
        started=[a.read(p)['pid'] for p in out.rglob('*-started.json')]+[a.read(p)['pid'] for p in out.glob('*/gateway/started.json')]
        missing_closure=sorted(set(started)-{d['pid'] for _,d in closures})
        drains=[a.read(p) for p in out.glob('*/DRAIN.json')]
        a.save(out/'RESULT.json',dict(passed=failure is None and len(results)==3 and not invalid and not missing_closure and len(drains)==3 and all(d['strict'] is True for d in drains),error=failure,invalid_closures=invalid,missing_closure_pids=missing_closure,observations=results,scope='three schema-envelope controls, not math correctness, heldout, throughput or C32; no proof all historical zero stores had the same cause'))
        a.save(window,dict(state='IDLE_RESERVED',pid=os.getpid(),scope='Mock fixture terminal; owner child/port audit and explicit return pending'))

if __name__=='__main__':main()
