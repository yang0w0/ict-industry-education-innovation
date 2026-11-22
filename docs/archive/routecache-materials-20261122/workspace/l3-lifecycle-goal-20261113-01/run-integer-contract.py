"""Native HTTP/SSE wrong-origin rejection and valid exact-cache reuse, not L3 recall."""
import argparse
import copy
import json
import os
from pathlib import Path
import shutil
import sys
import time
import traceback
import httpx
import benchlib as b

parser=argparse.ArgumentParser();parser.add_argument('name');parser.add_argument('--qualified',default='v9-integer-guard');parser.add_argument('--probe-l3',action='store_true');args=parser.parse_args()
b.require_no_parallel_jobs()
assert b.a.read(b.ROOT/'performance-window.json')['state']=='RELEASED'
assert b.a.read(b.ROOT.parent/'routecache-origin-routing-goal-20261113-01/performance-window.json')['state']=='RELEASED'
qualified=b.ROOT/'qualified'/args.qualified;binding=b.a.read(qualified/'QUALIFIED.json')
assert b.a.sha(qualified/'gateway.exe')==binding['binary_sha256']
assert b.a.sha(qualified/'tested-source.zip')==binding['source_zip_sha256']
out=b.ROOT/'service'/args.name;out.mkdir(parents=True,exist_ok=False)
window=b.ROOT/'performance-window.json';state=dict(state='ACTIVE',pid=os.getpid(),root=str(out),phase='native integer contract HTTP/SSE exact-cache functional fixture; no performance',started_unix=time.time())
window.write_text(json.dumps(state,indent=2),encoding='utf-8')
services=[];observations=[];completed=None;shutdown_errors=[];client=None
cases=[
    ('area','矩形长14厘米、宽9厘米，求面积，以平方厘米为单位。仅输出一个整数。','126'),
    ('perimeter','矩形长13厘米、宽7厘米，求周长，以厘米为单位。只返回整数。','40'),
    ('mixed_units','矩形长1.6米、宽25厘米，求面积，以平方厘米为单位。仅输出整数。','4000'),
    ('diagonal_squared','矩形长8厘米、宽15厘米，求对角线平方，以平方厘米为单位。只输出一个整数。','289'),
]
headers={'Authorization':'Bearer '+b.a.h.KEY}
def stats():
    response=client.get('http://127.0.0.1:28190/debug/cache',headers=headers);response.raise_for_status();return response.json()['semantic_l3']
def invoke(name,question,answer,stream,expected,history=None):
    body=dict(model=b.a.h.MODEL,messages=(history or [])+[dict(role='user',content=question)],temperature=0,max_tokens=128,stream=stream)
    before=stats();response=client.post('http://127.0.0.1:28190/v1/chat/completions',headers=headers,json=body);response.raise_for_status()
    if stream:
        data=[line[len('data:'):].strip() for line in response.text.splitlines() if line.startswith('data:')]
        assert data.count('[DONE]')==1
        packets=[json.loads(x) for x in data if x!='[DONE]']
        text=''.join(c.get('delta',{}).get('content','') or '' for p in packets for c in p.get('choices',[]))
        assert any(c.get('finish_reason')=='stop' for p in packets for c in p.get('choices',[]))
    else:
        value=response.json();assert value['choices'][0]['finish_reason']=='stop';text=value['choices'][0]['message']['content']
    row=dict(case=name,stream=stream,expected_status=expected,status=response.headers.get('X-Cache-Status'),layer=response.headers.get('X-Cache-Layer'),request_id=response.headers.get('X-Request-Id'),actual=text,expected=answer,semantic_before=before,semantic_after=stats())
    observations.append(row);assert text==answer and (expected=='OBSERVE_L3' or row['status']==expected),row
    if expected=='HIT':assert row['layer'] in ['L1','L2'],'Exact-layer proof must not be called semantic L3 recall'
    return row
try:
    client=httpx.Client(trust_env=False,timeout=8)
    frozen=b.ROOT/'banks/tagged-template/storage_path/collections'/b.COLLECTION/'config.json'
    frozen_map=b.a.read(b.ROOT/'service/guard-publication-wait-01/initial-bank-sha256.json')
    assert b.a.sha(frozen)==frozen_map['storage_path/collections/'+b.COLLECTION+'/config.json']
    vectors=b.a.read(frozen)['params']['vectors']
    bank=out/'bank';bank.mkdir();b.qconfig(bank)
    proc,log=b.start_q(bank);services.append(('qdrant',proc,log,bank))
    collection='goal_integer_contract_v9'
    b.qrequest('PUT','/collections/'+collection,dict(vectors=vectors))
    for item in b.a.read(b.OLD/'dependencies/processes.json'):
        if item['role'] not in ['embedding','reranker']:continue
        command=list(item['command'])
        if '-tb' not in command:command.extend(['-tb','4'])
        port=28181 if item['role']=='embedding' else 28182
        proc,log=b.start(out,item['role'],command,f'http://127.0.0.1:{port}/health',[port]);services.append((item['role'],proc,log,out))
    command=[sys.executable,'-B','-u',str(b.ROOT/'rectangle_oracle.py'),'--port','29121','--audit',str(out/'oracle-audit.jsonl'),'--integer-mode']
    proc,log=b.start(out,'oracle',command,'http://127.0.0.1:29121/health',[29121]);services.append(('oracle',proc,log,out))
    config=b.bound_config(copy.deepcopy(b.PROFILE['face_configs']['gateway']))
    config['server']['listen']='127.0.0.1:28190';config['models']=config['models'][:1]
    config['models'][0]['endpoints']=[dict(id='oracle',url='http://127.0.0.1:29121',weight=1)]
    l3=config['cache']['l3'];l3['vector_store']['collection']=collection;l3['max_entries']=64
    l3['answer_guard']=dict(enabled=True,max_answer_bytes=4096);l3['eviction']=dict(enabled=False);l3['query_memo']=dict(enabled=False)
    l3['reuse_shadow'].update(enabled=False,mode='shadow')
    gateway=out/'gateway';gateway.mkdir();b.save(gateway/'config.json',config)
    scripts=['run_integer_contract.py','rectangle_oracle.py','benchlib.py'];harness=out/'harness';harness.mkdir()
    for n in scripts:shutil.copy2(b.ROOT/n,harness/n)
    b.save(out/'PROTOCOL.json',dict(binary_sha256=binding['binary_sha256'],source_zip_sha256=binding['source_zip_sha256'],config=config,config_sha256=b.a.sha(gateway/'config.json'),scripts_sha256={n:b.a.sha(b.ROOT/n) for n in scripts},vectors_config_source_sha256=b.a.sha(frozen),cases=cases,probe_L3=args.probe_l3,initial_collection='Empty independent collection with frozen vector shape, original bank not opened or copied.',scope='Independent closed arithmetic development fixture. Four deliberately bad current origin replies must stay MISS and uncached; then valid origin MISS plus JSON/SSE exact hits. Optional restart/L3 paraphrases and numeric/unit/format/context negatives are separate from exact hits; not broad semantic accuracy, lifecycle, performance or terminal-set utility.'))
    command=[str(qualified/'gateway.exe'),'-config',str(gateway/'config.json'),'-routing','round_robin','-semantic-shutdown-drain','8s']
    proc,log=b.start(gateway,'gateway',command,'http://127.0.0.1:28190/readyz',[28190]);services.append(('gateway',proc,log,gateway))
    for index,(name,question,answer) in enumerate(cases):
        response=client.post('http://127.0.0.1:29121/control',json=dict(wrong_next=True));response.raise_for_status()
        bad=invoke(name,question,str(int(answer)+1),bool(index%2),'MISS')
        assert bad['semantic_after']['answer_guard']['admission_rejected']>bad['semantic_before']['answer_guard']['admission_rejected']
        invoke(name,question,answer,bool(index%2),'MISS')
        invoke(name,question,answer,False,'HIT');invoke(name,question,answer,True,'HIT')
    snapshot=stats();origin=client.get('http://127.0.0.1:29121/status').json()
    assert origin['wrong_injected']==4 and origin['invalid']==0
    aliases=[]
    if args.probe_l3:
        _,proc,log,folder=services[-1]
        b.a.close_owned(proc,log,folder/'gateway-closed.json')
        persisted_count=b.a.h.count(collection)
        b.save(out/'pre-restart-point-count.json',dict(count=persisted_count,semantic_before_stop=snapshot))
        restart=out/'gateway-restart';restart.mkdir();b.save(restart/'config.json',config)
        command=[str(qualified/'gateway.exe'),'-config',str(restart/'config.json'),'-routing','round_robin','-semantic-shutdown-drain','8s']
        proc,log=b.start(restart,'gateway',command,'http://127.0.0.1:28190/readyz',[28190]);services.append(('gateway',proc,log,restart))
        deadline=time.monotonic()+30
        while time.monotonic()<deadline:
            recovered=stats()
            if recovered.get('stage1_index',{}).get('ready'):break
            time.sleep(.15)
        else:raise TimeoutError('restart metadata index did not become ready')
        b.save(out/'restart-index-ready.json',recovered)
        import re
        for name,question,answer in cases:
            match=re.search(r'长([^、]+)、宽([^，]+)',question);assert match
            alias=question[:match.start()]+f'长{match[2]}、宽{match[1]}'+question[match.end():]
            row=invoke(name+'-swapped',alias,answer,True,'OBSERVE_L3');aliases.append(row)
        invoke('numeric-negative',cases[0][1].replace('宽9厘米','宽10厘米'),'140',True,'MISS')
        invoke('unit-negative',cases[0][1].replace('以平方厘米为单位','以平方毫米为单位'),'12600',False,'MISS')
        invoke('format-negative',cases[0][1].replace('仅输出一个整数。','只输出“面积为 N 平方厘米。”'),'面积为 126 平方厘米。',True,'MISS')
        history=[dict(role='user',content='本轮所有面积结果再加1。'),dict(role='assistant',content='已记录。')]
        invoke('context-negative',cases[0][1],'127',False,'MISS',history)
    l3_hits=sum(x['status']=='HIT' and x['layer']=='L3' for x in aliases)
    completed=dict(passed=True,requests=len(observations),deliberately_bad_current_origins=4,bad_reused=0,valid_origin_misses=4,correct_exact_hits=8,semantic_snapshot=snapshot,semantic_final=stats(),origin_initial=origin,origin_final=client.get('http://127.0.0.1:29121/status').json(),L3_recall='NOT_TESTED' if not args.probe_l3 else dict(hits=l3_hits,total=len(aliases)),new_L3_contract_pass=not args.probe_l3 or l3_hits==len(cases))
except BaseException as error:
    b.save(out/'FAILED.json',dict(error=str(error),traceback=traceback.format_exc()));raise
finally:
    if client is not None:client.close()
    for role,proc,log,folder in reversed(services):
        try:
            if proc.poll() is None:b.a.close_owned(proc,log,folder/(role+'-closed.json'))
        except BaseException as error:shutdown_errors.append(role+': '+str(error))
    b.save(out/'observations.json',observations)
    closures=[dict(path=str(p.relative_to(out)),**b.a.read(p)) for p in out.rglob('*-closed.json')]
    gateways=[p for role,_,_,p in services if role=='gateway'];drains=[]
    for folder in gateways:
        for line in (folder/'gateway.log').read_text(encoding='utf-8').splitlines():
            try:j=json.loads(line)
            except ValueError:continue
            if j.get('msg')=='semantic_shutdown_drained':drains.append(j)
    stopped=all(p.poll() is not None for _,p,_,_ in services)
    closed=stopped and not shutdown_errors and all(not x['forced'] and x['exit_code'] in [0,3221225786] for x in closures)
    gateway_closures=[x for x in closures if Path(x['path']).name=='gateway-closed.json']
    healthy=closed and len(gateway_closures)==len(gateways) and all(x['exit_code']==0 for x in gateway_closures) and len(drains)==len(gateways) and all(x['http_drained'] and x['worker_joined'] and not x['forced_cancel'] and x['pending_semantic_tasks']==0 and x['active_work_after_join']==0 and x['elapsed_ms']<=8000 for x in drains)
    b.save(out/'CLOSED.json',dict(passed=healthy,closures=closures,drains=drains,shutdown_errors=shutdown_errors))
    state.update(state='RELEASED' if stopped else 'FAILED_STILL_OWNED',released_unix=time.time(),all_owned_processes_stopped=stopped);window.write_text(json.dumps(state,indent=2),encoding='utf-8')
    if completed is not None:
        completed['passed']=healthy and completed['new_L3_contract_pass'];b.save(out/'RESULT.json',completed);assert healthy,'native shutdown gate failed';assert completed['new_L3_contract_pass'],'new integer paraphrase L3 utility failed; exact-layer success is separate';print('native integer HTTP/SSE admission and cache reuse passed',flush=True)
