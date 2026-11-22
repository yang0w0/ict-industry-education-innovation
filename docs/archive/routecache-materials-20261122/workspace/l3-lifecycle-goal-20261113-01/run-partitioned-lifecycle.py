"""Native Qdrant H-to-L and recovery, with optional partitioned instances."""
import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys
import time
import traceback
import uuid
import zipfile

import httpx
import benchlib as b

parser=argparse.ArgumentParser()
parser.add_argument('name')
parser.add_argument('--qualified',default='v7-waterline')
parser.add_argument('--inject-fault',action='store_true')
parser.add_argument('--single-instance',action='store_true')
args=parser.parse_args()
b.require_no_parallel_jobs()
assert b.a.read(b.ROOT.parent/'routecache-origin-routing-goal-20261113-01/performance-window.json')['state']=='RELEASED'
assert b.a.read(b.ROOT/'performance-window.json')['state']=='RELEASED'
qualified=b.ROOT/'qualified'/args.qualified
binding=b.a.read(qualified/'QUALIFIED.json')
assert b.a.sha(qualified/'gateway.exe')==binding['binary_sha256']
assert b.a.sha(qualified/'tested-source.zip')==binding['source_zip_sha256']
with zipfile.ZipFile(qualified/'tested-source.zip') as archive:
    fixture=json.loads(archive.read('internal/cache/testdata/answer_guard_counterexample.json'))
out=b.ROOT/'service'/args.name
out.mkdir(exist_ok=False,parents=True)
window=b.ROOT/'performance-window.json'
state=dict(state='ACTIVE',pid=os.getpid(),root=str(out),phase='native single-instance functional lifecycle' if args.single_instance else 'native partitioned functional lifecycle',started_unix=time.time())
window.write_text(json.dumps(state,indent=2),encoding='utf-8')
services=[];current={};observations=[];completed_checks=None;shutdown_errors=[]
client=None
collections={tag:f'goal_partition_{tag}_v7' for tag in (('a',) if args.single_instance else ('a','b'))}
ports=dict(a=28190,b=28191)
headers={'Authorization':'Bearer '+b.a.h.KEY}
template=fixture['SourceQuestion'].replace('51','{a}').replace('57','{b}')
target=fixture['TargetQuestion'].replace('51','{a}').replace('57','{b}')

def wait_for(label,check,seconds=40):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        value=check()
        if value:return value
        time.sleep(.15)
    raise TimeoutError(label)

def stats(tag):
    response=client.get(f'http://127.0.0.1:{ports[tag]}/debug/cache',headers=headers)
    response.raise_for_status();return response.json()['semantic_l3']

def points(tag):
    result=b.qrequest('POST',f'/collections/{collections[tag]}/points/scroll',dict(limit=64,with_payload=True,with_vector=True))['result']
    assert result['next_page_offset'] is None
    return result['points']

def managed(tag):return [p for p in points(tag) if p['payload'].get('lifecycle_owner')=='partition-'+tag]

def invoke(tag,a,bb,variant='source',stream=False,expect=None):
    question=(template if variant=='source' else target).format(a=a,b=bb)
    body=dict(model=b.a.h.MODEL,messages=[dict(role='user',content=question)],temperature=0,max_tokens=128,stream=stream)
    before=stats(tag)
    response=client.post(f'http://127.0.0.1:{ports[tag]}/v1/chat/completions',headers=headers,json=body)
    response.raise_for_status()
    if stream:
        records=[line[6:] for line in response.text.splitlines() if line.startswith('data: ')]
        assert records.count('[DONE]')==1
        packets=[json.loads(s) for s in records if s!='[DONE]']
        text=''.join(choice.get('delta',{}).get('content','') or '' for packet in packets for choice in packet.get('choices',[]))
        assert any(c.get('finish_reason')=='stop' for packet in packets for c in packet.get('choices',[]))
    else:text=response.json()['choices'][0]['message']['content']
    assert text==f'面积为 {a*bb} 平方厘米。',text
    status=response.headers.get('X-Cache-Status');layer=response.headers.get('X-Cache-Layer')
    row=dict(tag=tag,a=a,b=bb,variant=variant,stream=stream,cache_status=status,cache_layer=layer,
        request_id=response.headers.get('X-Request-Id'),question_sha256=hashlib.sha256(question.encode()).hexdigest(),
        semantic_before=before,semantic_after=stats(tag))
    observations.append(row)
    if expect=='L3':assert status=='HIT' and layer=='L3',row
    elif expect:assert status==expect,row
    return row

def start_gateway(tag,restart=False):
    folder=out/(tag+(f'-restart-{int(restart)}' if restart else ''))
    folder.mkdir()
    config=copy.deepcopy(configs[tag])
    b.save(folder/'config.json',config)
    command=[str(qualified/'gateway.exe'),'-config',str(folder/'config.json'),'-routing','round_robin','-semantic-shutdown-drain','8s']
    proc,log=b.start(folder,'gateway',command,f'http://127.0.0.1:{ports[tag]}/readyz',[ports[tag]])
    services.append((tag,proc,log,folder));current[tag]=(proc,log,folder)
    wait_for('owned metadata ready '+tag,lambda:stats(tag).get('lifecycle',{}).get('ready') and stats(tag).get('stage1_index',{}).get('ready'))

def stop_gateway(tag):
    proc,log,folder=current.pop(tag)
    b.a.close_owned(proc,log,folder/'gateway-closed.json')
    closed=b.a.read(folder/'gateway-closed.json')
    assert not closed['forced'] and closed['exit_code']==0,closed
    events=[]
    for line in (folder/'gateway.log').read_text(encoding='utf-8').splitlines():
        try:record=json.loads(line)
        except ValueError:continue
        if record.get('msg')=='semantic_shutdown_drained':events.append(record)
    b.save(folder/'shutdown.json',events)
    assert len(events)==1 and events[0]['worker_joined'] and events[0]['pending_semantic_tasks']==0 and events[0]['active_work_after_join']==0 and not events[0]['forced_cancel'] and events[0]['elapsed_ms']<=8000,events

try:
    client=httpx.Client(trust_env=False,timeout=8)
    b.save(out/'INPUTS.json',dict(qualified_version=args.qualified,binary_sha256=binding['binary_sha256'],
        native_source_zip_sha256=binding['source_zip_sha256'],fixture_sha256=binding['source_sha256']['internal/cache/testdata/answer_guard_counterexample.json'],
        script_sha256={name:b.a.sha(b.ROOT/name) for name in ['run_partitioned_lifecycle.py','rectangle_oracle.py','qdrant_fault_proxy.py']},
        template_receipt_sha256=b.a.sha(b.ROOT/'banks/tagged-template/TAG-RECEIPT.json'),inject_fault=args.inject_fault,single_instance=args.single_instance))
    template_bank=b.ROOT/'banks/tagged-template'
    copy_bytes=sum(p.stat().st_size for role in ('storage_path','snapshots_path','temp_path') for p in (template_bank/role).rglob('*') if p.is_file())
    free=shutil.disk_usage(b.ROOT).free
    b.save(out/'disk-preflight.json',dict(copy_logical_bytes=copy_bytes,free_bytes=free,required_free_bytes=2*copy_bytes))
    assert free>=2*copy_bytes,'insufficient free space for owned bank plus native working headroom'
    bank=out/'bank';bank.mkdir()
    for role in ('storage_path','snapshots_path','temp_path'):shutil.copytree(b.ROOT/'banks/tagged-template'/role,bank/role)
    expected_bank=b.a.read(b.ROOT/'service/guard-publication-wait-01/initial-bank-sha256.json')
    copied_bank={p.relative_to(bank).as_posix():b.a.sha(p) for role in ('storage_path','snapshots_path','temp_path') for p in sorted((bank/role).rglob('*')) if p.is_file()}
    b.save(out/'initial-copy-sha256.json',dict(files=copied_bank,matched=copied_bank==expected_bank))
    assert copied_bank==expected_bank,'owned initial bank differs from frozen file manifest'
    b.qconfig(bank);proc,log=b.start_q(bank);services.append(('qdrant',proc,log,bank))
    original=b.qrequest('GET',f'/collections/{b.COLLECTION}')['result']
    original_count=b.a.h.count(b.COLLECTION)
    params=original['config']['params']
    for tag,name in collections.items():
        create=dict(vectors=params['vectors'])
        if params.get('sparse_vectors') is not None:create['sparse_vectors']=params['sparse_vectors']
        b.qrequest('PUT',f'/collections/{name}',create)
    for item in b.a.read(b.OLD/'dependencies/processes.json'):
        if item['role'] not in ('embedding','reranker'):continue
        command=list(item['command'])
        if '-tb' not in command:command.extend(['-tb','4'])
        port=28181 if item['role']=='embedding' else 28182
        proc,log=b.start(out,item['role'],command,f'http://127.0.0.1:{port}/health',[port])
        services.append((item['role'],proc,log,out))
    command=[sys.executable,'-B','-u',str(b.ROOT/'rectangle_oracle.py'),'--port','29121','--audit',str(out/'oracle-audit.jsonl')]
    proc,log=b.start(out,'oracle',command,'http://127.0.0.1:29121/health',[29121]);services.append(('oracle',proc,log,out))
    if args.inject_fault:
        command=[sys.executable,'-B','-u',str(b.ROOT/'qdrant_fault_proxy.py'),'--port','28335','--upstream',b.QURL,
            '--collection',collections['a'],'--owner','partition-a','--audit',str(out/'fault-proxy-audit.jsonl')]
        proc,log=b.start(out,'fault-proxy',command,'http://127.0.0.1:28335/health',[28335]);services.append(('fault-proxy',proc,log,out))
    configs={}
    for tag in collections:
        cfg=b.bound_config(copy.deepcopy(b.PROFILE['face_configs']['gateway']))
        cfg['server']['listen']=f'127.0.0.1:{ports[tag]}'
        cfg['models'][0]['endpoints']=[dict(id='oracle',url='http://127.0.0.1:29121',weight=1)]
        l3=cfg['cache']['l3'];l3['vector_store']['collection']=collections[tag];l3['max_entries']=64
        if args.inject_fault and tag=='a':l3['vector_store']['address']='http://127.0.0.1:28335'
        l3['reuse_shadow'].update(enabled=False,mode='shadow')
        l3['answer_guard']=dict(enabled=True,max_answer_bytes=4096)
        l3['eviction']=dict(enabled=True,publication_wait=True,owner='partition-'+tag,exclusive_collection=True,
            capacity=12,high_watermark=.8,low_watermark=.5,delete_ratio=.3,strategy='weighted',
            weight_age=.5,weight_frequency=.25,weight_never=.25,new_grace_ms=2000,hit_grace_ms=30000,
            age_scale_ms=2000,frequency_half_life_ms=10000,frequency_scale=2,interval_ms=1000,batch_size=2,work_budget_ms=100)
        configs[tag]=cfg
        start_gateway(tag)
    b.save(out/'PROTOCOL.json',dict(qualified_version=args.qualified,binary_sha256=binding['binary_sha256'],collections=collections,
        configs=configs,inject_fault=args.inject_fault,single_instance=args.single_instance,oracle_sha256=b.a.sha(b.ROOT/'rectangle_oracle.py'),driver_sha256=b.a.sha(Path(__file__)),
        scope='Functional native Qdrant only. Existing round_robin with one closed arithmetic oracle, not Mock/real-model performance or generalization acceptance.',
        partition_contract='Separate collection per process, same authenticated scope, explicit different owners; no shared-collection lease/heat claim'))
    initial={tag:{} for tag in collections};markers={}
    for tag in collections:
        invoke(tag,51,57,expect='MISS')
        wait_for('first real profile '+tag,lambda:len(managed(tag))==1 and stats(tag)['stage1_index'].get('entries',0)>=1)
        invoke(tag,51,57,variant='target',stream=True,expect='L3')
        hot=managed(tag)[0]
        initial[tag][hot['id']]=hot
        marks=[]
        for kind in ('foreign','legacy'):
            point=dict(id=str(uuid.uuid5(uuid.NAMESPACE_DNS,'goal-'+tag+'-'+kind)),vector=copy.deepcopy(hot['vector']),payload=copy.deepcopy(hot['payload']))
            point['payload']['revision_scope']='out-of-scope-marker'
            if kind=='foreign':point['payload']['lifecycle_owner']='foreign-owner'
            else:point['payload']={k:v for k,v in point['payload'].items() if not k.startswith('lifecycle_')}
            marks.append(point)
        b.qrequest('PUT',f'/collections/{collections[tag]}/points?wait=true',dict(points=marks))
        markers[tag]={p['id']:p for p in points(tag) if p['id'] in {m['id'] for m in marks}}
    dimensions=[(51,57)]+[(61+i,101+i) for i in range(9)]
    for index,(a,bb) in enumerate(dimensions[1:],1):
        for tag in collections:
            invoke(tag,a,bb,stream=index%2==1,expect='MISS')
            wait_for('profile publication '+tag,lambda:stats(tag)['stores']>=index+1)
            initial[tag].update({p['id']:p for p in managed(tag)})
    for tag in collections:
        # Origin responses have reached the normal profile worker; capture all
        # admitted groups before waiting for the H-to-L phase to finish.
        wait_for('H-to-L completion '+tag,lambda:stats(tag)['lifecycle']['groups']<=6 and not stats(tag)['lifecycle']['cleaning'])
    before_restart={tag:stats(tag) for tag in collections}
    b.save(out/'before-restart.json',before_restart)
    for tag in collections:
        life=before_restart[tag]['lifecycle']
        assert life['deleted_groups']>0 and life['low_watermark_stops']>0 and life['confirmed_hits']>0 and life['errors']==0,life
        now={p['id']:p for p in points(tag)}
        assert all(now.get(pid)==point for pid,point in markers[tag].items()),'foreign/untagged marker changed'
    # Record an actually deleted cold question, then restart only A to clear its
    # process-local exact layers and prove reaccess travels the full origin path.
    final_ids={p['id'] for p in managed('a')}
    def dimensions_of(point):
        question=point['payload']['question']
        a=re.search(r'长\s*(\d+)\s*厘米',question)
        bb=re.search(r'宽\s*(\d+)\s*厘米',question)
        return (int(a[1]),int(bb[1])) if a and bb else None
    removed=[p for p in initial['a'].values() if p['id'] not in final_ids and dimensions_of(p)!=(51,57)]
    assert removed,'capture did not include a deleted cold point'
    pair=dimensions_of(removed[0])
    assert pair in dimensions
    wait_for('hot heat persisted',lambda:any(p['payload'].get('lifecycle_last_hit_ms',0)>0 for p in managed('a')))
    stop_gateway('a')
    if 'b' in collections:invoke('b',51,57,variant='target',stream=True,expect='HIT')
    start_gateway('a',restart=True)
    recovered=stats('a')
    assert recovered['lifecycle']['recovery_protected_until_ms']>recovered['lifecycle']['ready_at_ms']
    invoke('a',51,57,variant='target',stream=True,expect='L3')
    invoke('a',*pair,expect='MISS')
    wait_for('deleted entry relearned',lambda:stats('a')['stores']>=1 and stats('a')['lifecycle']['groups']==7)
    after={tag:stats(tag) for tag in collections}
    assert not after['a']['lifecycle']['cleaning'],'cleanup restarted below H after reaccess'
    assert all(after[tag]['lifecycle']['errors']==0 for tag in collections)
    fault=None
    if args.inject_fault:
        proxy='http://127.0.0.1:28335'
        response=client.post(proxy+'/control',json=dict(armed=True,block_recovery=True));response.raise_for_status()
        invoke('a',79,89,expect='MISS')
        wait_for('ambiguous Put held unready',lambda:stats('a')['lifecycle']['errors']>=1 and not stats('a')['lifecycle']['ready'])
        wait_for('actual recovery failure',lambda:client.get(proxy+'/status').json()['blocked_recoveries']>=1)
        assert any(dimensions_of(p)==(79,89) for p in managed('a')),'injected PUT did not actually commit'
        held=invoke('a',79,89,variant='target',stream=True,expect='MISS')
        assert held['request_id'],'native response request identity missing'
        def held_reason():
            for line in (current['a'][2]/'gateway.log').read_text(encoding='utf-8').splitlines():
                try:record=json.loads(line)
                except ValueError:continue
                if record.get('msg')=='request' and record.get('request_id')==held['request_id']:
                    return record.get('semantic_reason')=='lifecycle_not_ready'
            return False
        wait_for('unready ownership prevented L3 publication',held_reason)
        unready=stats('a')
        assert not unready['lifecycle']['ready'],'ownership publication was not held unready'
        response=client.post(proxy+'/control',json=dict(block_recovery=False));response.raise_for_status()
        wait_for('owner metadata recovered',lambda:stats('a')['lifecycle']['ready'])
        recovered_after_fault=stats('a')
        counters=client.get(proxy+'/status').json()
        assert counters['after_commit_failures']==1
        expected_errors=counters['after_commit_failures']+counters['blocked_recoveries']
        assert recovered_after_fault['lifecycle']['errors']==expected_errors,(recovered_after_fault,counters)
        stop_gateway('a')
        if 'b' in collections:invoke('b',51,57,variant='target',expect='HIT')
        start_gateway('a',restart=2)
        invoke('a',79,89,variant='target',stream=True,expect='L3')
        fault=dict(unready=unready,recovered=recovered_after_fault,proxy=counters,expected_background_errors=expected_errors,held_request=held,
            final_process=stats('a'),note='Error counters reset only because process restarted; prior injected errors remain recorded above and in audit/logs.')
        b.save(out/'FAULT-PHASE.json',fault)
    for tag in collections:
        now={p['id']:p for p in points(tag)}
        assert all(now.get(pid)==point for pid,point in markers[tag].items())
    assert b.a.h.count(b.COLLECTION)==original_count==33000
    b.save(out/'observations.json',observations)
    b.save(out/'after.json',after)
    for tag in list(current):stop_gateway(tag)
    completed_checks=dict(passed=True,collections=collections,original_collection_unchanged_count=original_count,
        before_restart=before_restart,after=after,reaccess_dimensions=pair,fault=fault,
        single_instance=args.single_instance,
        evidence='Native Qdrant owner-scoped deletion, actual L reached, hot hit protection, foreign/untagged preservation, deleted entry reaccess/relearn and graceful restart/drain.'+(' Independent instance continuity.' if 'b' in collections else ''),
        limitations=['No shared-collection leader lease, heat merge, lease-loss fencing or crash takeover proof.',
            'Only the partitioned compatibility scheme; existing one-backend round_robin functional fixture, no latency/CPU/generalization acceptance.'])
except BaseException as error:
    debug={}
    for tag in current:
        try:debug[tag]=dict(semantic=stats(tag),managed_points=len(managed(tag)))
        except BaseException as diagnostic_error:debug[tag]=dict(diagnostic_error=str(diagnostic_error))
    b.save(out/'failure-stages.json',debug)
    b.save(out/'FAILED.json',dict(error=str(error),traceback=traceback.format_exc()))
    raise
finally:
    for tag in list(current):
        try:stop_gateway(tag)
        except BaseException as error:
            shutdown_errors.append(str(error));print('gateway shutdown check: '+str(error),flush=True)
    for role,proc,log,folder in reversed(services):
        if proc.poll() is None:
            try:b.a.close_owned(proc,log,folder/(role+'-closed.json'))
            except BaseException as error:shutdown_errors.append(role+': '+str(error))
    if client is not None:client.close()
    if not (out/'observations.json').exists():b.save(out/'observations.json',observations)
    all_stopped=all(proc.poll() is not None for _,proc,_,_ in services)
    state.update(state='RELEASED' if all_stopped else 'FAILED_STILL_OWNED',released_unix=time.time(),all_owned_processes_stopped=all_stopped)
    window.write_text(json.dumps(state,indent=2),encoding='utf-8')
    closures=[]
    for path in out.rglob('*closed.json'):
        record=b.a.read(path)
        closures.append(dict(path=path.relative_to(out).as_posix(),**record))
    allowed=(0,3221225786)
    closed_ok=state['all_owned_processes_stopped'] and not shutdown_errors and all(not r.get('forced') and r.get('exit_code') in allowed for r in closures)
    b.save(out/'CLOSED.json',dict(passed=closed_ok,closures=closures,shutdown_errors=shutdown_errors))
    if completed_checks is not None:
        completed_checks['passed']=closed_ok
        b.save(out/'RESULT.json',completed_checks)
        assert closed_ok,'native processes did not all close normally'
        print('native partitioned lifecycle passed',flush=True)
