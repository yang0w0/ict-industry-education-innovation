"""Prepare a frozen 50/50 workload; run owned four-Mock arms only with --run.

This compares the complete routing/cache gateway contribution. Cached gold QA
and synthetic Mock output are different sources, not real LLM generation.
"""
from collections import Counter,defaultdict,deque
import argparse
import copy
import hashlib
import json
import math
import os
from pathlib import Path
import re
import socket
import subprocess
import time
import traceback

import httpx
import psutil
import harness as h

OUT=h.OUT
PORTS=(29111,29112,29113,29114)
AUDIT=OUT.parent/'routecache-audit-opt-20261111-01'
MOCK=AUDIT/'build/mock-backend.exe'
AIPERF_HOME=OUT.parent/'aiperf-mock-c200-60s-20261103-002925-0bb14c'
AIPERF=AIPERF_HOME/'venv/Scripts/aiperf.exe'
GATEWAY=OUT/'bin/candidate-gateway.exe'
COUNT=65536


def bounded(path):
    path=Path(path)
    path=(OUT/path).resolve() if not path.is_absolute() else path.resolve()
    if not path.is_relative_to(OUT) or path==OUT:raise ValueError('path must be below experiment output root')
    return path


def save(path,value):
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')


def read(path):return json.loads(path.read_text(encoding='utf-8-sig'))


def rows(path):
    with path.open(encoding='utf-8-sig') as stream:
        for line in stream:
            if line.strip():yield json.loads(line)


def sha(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def finite(value):return isinstance(value,(int,float)) and not isinstance(value,bool) and math.isfinite(value)


def metrics(values):
    values=sorted(value for value in values if finite(value))
    if not values:return dict(n=0,avg=None,p50=None,p95=None,p99=None,max=None)
    return dict(n=len(values),avg=sum(values)/len(values),max=values[-1],
        **{f'p{p}':values[max(0,math.ceil(len(values)*p/100)-1)] for p in (50,95,99)})


def make_config(collection,options,face):
    cfg=h.configuration(collection,readonly=True,**options)
    for model_index,model in enumerate(cfg['models']):
        model['endpoints']=[dict(id=f'bench-{model_index}-{index+1}',url=f'http://127.0.0.1:{port}',weight=1)
            for index,port in enumerate(PORTS)]
    cfg['prefix']['enabled']=False
    if face=='baseline':
        cfg['cache']['enabled']=False
        cfg['cache']['l3']['enabled']=False
    else:
        assert cfg['cache']['enabled'] and cfg['cache']['l3']['enabled']
    return cfg


def prepare(args):
    folder=bounded(args.output);folder.mkdir(parents=True,exist_ok=True)
    if any((folder/face).exists() for face in ('baseline','gateway')):
        raise FileExistsError('arm artifacts already exist; use a new output path, retain old attempt')
    selection_path=bounded(args.selection);positive_path=bounded(args.positive_queries)
    selection=read(selection_path);options=selection.get('options',selection.get('l3_options'))
    if not isinstance(options,dict) or 'score.threshold' not in options:
        raise ValueError('selection JSON requires options object including score.threshold')
    if selection.get('collection',args.collection)!=args.collection:raise ValueError('collection differs from selection')
    if not args.collection.startswith('opt_'):raise ValueError('only isolated opt_ collections may be evaluated')
    positives=list(rows(positive_path))
    if not positives:raise ValueError('positive query file is empty')
    for row in positives:
        assert row.get('expected_l3_hit') is True and row.get('kind')!='fence'
        assert isinstance(row.get('expected_answer'),str) and row['expected_answer']
        request=row['request']
        assert request['model']==h.MODEL and request.get('temperature')==0 and request.get('stream') is True
        assert request.get('max_tokens')==128
        assert row['tenant_id']=='test-retrieval'
        assert request['messages']==[dict(role='user',content=row['prompt'])]
    # Different RPS gives the arms different-length prefixes. Balance each
    # prefix by family so a sorted source file does not change their task mix.
    grouped=defaultdict(deque)
    for row in positives:grouped[row['family']].append(row)
    positives=[]
    while any(grouped.values()):
        for family in sorted(grouped):
            if grouped[family]:positives.append(grouped[family].popleft())
    binary_hash=sha(GATEWAY);mock_hash=sha(MOCK)
    if selection.get('candidate_binary_sha256') not in (None,binary_hash):raise ValueError('candidate binary differs from selection')
    manifest=dict(schema='aiperf-retrieval-4mock-v1',collection=args.collection,options=options,
        selection_sha256=sha(selection_path),positive_queries_sha256=sha(positive_path),positive_queries=len(positives),
        gateway_sha256=binary_hash,mock_sha256=mock_hash,aiperf_executable_sha256=sha(AIPERF),
        workload_records=COUNT,concurrency=64,dispatch_seconds=60,grace_seconds=120,
        positive_rotation='round-robin sorted family; preserve source order within each family',
        baseline='same candidate binary, all cache disabled, round_robin CLI',
        gateway='same candidate binary, selected routing and read-only semantic bank',
        models=h.MODEL,nodes=[dict(node_id=f'mock-{i+1}',port=port,base_ms=120 if i<2 else 260,
            tpot_ms=8 if i<2 else 14,rng_seed=20261111+i) for i,port in enumerate(PORTS)],
        output_work_units=128,new_request_minimum_operand=700000000000,
        origin_note='Mock-origin completion content is not an LLM correctness sample',
        unit_note='Cached seed usage and origin Mock work units may differ; mixed output token throughput is not GPU throughput')
    files=[folder/'inputs.jsonl',folder/'labels.jsonl']
    temporary=[folder/'inputs-prepared.jsonl',folder/'labels-prepared.jsonl']
    with temporary[0].open('w',encoding='utf-8') as inputs,temporary[1].open('w',encoding='utf-8') as labels:
        for sequence in range(COUNT):
            pair=sequence//2;cohort='NEW' if sequence%2==0 else 'REPEAT'
            session=f'{cohort}-{pair:05d}'
            if cohort=='NEW':
                left=1000000000000+pair*101;right=700000000000+pair*103
                prompt=f'请计算整数{left}与{right}的和，只返回精确整数结果。'
                payload=dict(model=h.MODEL,messages=[dict(role='user',content=prompt)],temperature=0,max_tokens=128,stream=True)
                label=dict(sequence=sequence,session_id=session,cohort=cohort,prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest(),
                    expected_answer=str(left+right),operation='unique_large_integer_addition',left=left,right=right)
            else:
                positive=positives[pair%len(positives)];payload=copy.deepcopy(positive['request']);prompt=positive['prompt']
                label=dict(sequence=sequence,session_id=session,cohort=cohort,prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest(),
                    expected_answer=positive['expected_answer'],intent_id=positive['intent_id'],family=positive['family'],
                    positive_record_id=positive['record_id'])
            inputs.write(json.dumps(dict(session_id=session,payload=payload),ensure_ascii=False)+'\n')
            labels.write(json.dumps(label,ensure_ascii=False)+'\n')
    for path,temp in zip(files,temporary):
        if path.exists():
            assert sha(path)==sha(temp),'frozen workload differs from previous plan'
            # Keep the redundant prepared file as evidence; do not delete artifacts.
        else:temp.replace(path)
    manifest['inputs_sha256']=sha(files[0]);manifest['labels_sha256']=sha(files[1])
    old=folder/'manifest.json'
    if old.exists():assert read(old)==manifest,'frozen manifest changed; use a new output directory'
    else:save(old,manifest)
    save(folder/'planned-configs.json',{face:make_config(args.collection,options,face) for face in ('baseline','gateway')})
    return folder,manifest


def free_ports(ports):
    for port in ports:
        with socket.socket() as probe:probe.bind(('127.0.0.1',port))


def close_owned(proc,log,path):
    result=dict(pid=proc.pid,forced=False)
    if proc.poll() is None:
        result['interrupt_helper_exit']=h.owned.interrupt_owned_console(proc.pid)
        try:proc.wait(timeout=18)
        except subprocess.TimeoutExpired:
            result['forced']=True
            try:children=psutil.Process(proc.pid).children(recursive=True)
            except psutil.NoSuchProcess:children=[]
            for child in children:
                try:child.kill()
                except psutil.NoSuchProcess:pass
            proc.kill();proc.wait(timeout=5)
    result['exit_code']=proc.returncode;log.close();save(path,result)


class Cluster:
    def __init__(self,folder):self.folder=folder;self.children=[]
    def start(self):
        free_ports(PORTS)
        for i,port in enumerate(PORTS):
            command=[str(MOCK),'-addr',f'127.0.0.1:{port}','-node-id',f'mock-{i+1}',
                '-model-name',h.MODEL,'-base-latency-ms',str(120 if i<2 else 260),'-tpot-ms',str(8 if i<2 else 14),
                '-tokens-min','128','-tokens-max','128','-queue-threshold','16','-queue-slope-ms','40',
                '-max-queue-delay-ms','1500','-max-inflight','200','-prefix-cache-capacity','0',
                '-rng-seed',str(20261111+i),'-deterministic-request-seed']
            log=(self.folder/f'mock-{i+1}.log').open('xb')
            proc=subprocess.Popen(command,cwd=self.folder,env=dict(os.environ,GOMAXPROCS='4'),
                stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,**h.owned.hidden_console())
            self.children.append((proc,log,i));save(self.folder/f'mock-{i+1}-started.json',dict(pid=proc.pid,command=command,sha256=sha(MOCK)))
            deadline=time.monotonic()+30
            while time.monotonic()<deadline:
                if proc.poll() is not None:raise RuntimeError(f'Mock {i+1} exited {proc.returncode}')
                try:
                    with httpx.Client(trust_env=False,timeout=1) as client:
                        if client.get(f'http://127.0.0.1:{port}/health').status_code==200:break
                except httpx.HTTPError:pass
                time.sleep(.1)
            else:raise TimeoutError(f'Mock {i+1} not ready')
    def status(self):
        with httpx.Client(trust_env=False,timeout=2) as client:
            result=[]
            for port in PORTS:
                response=client.get(f'http://127.0.0.1:{port}/admin/status');response.raise_for_status();result.append(response.json())
            return result
    def close(self):
        for proc,log,i in reversed(self.children):close_owned(proc,log,self.folder/f'mock-{i+1}-closed.json')


def aiperf_command(folder):
    return [str(AIPERF),'profile','--model',h.MODEL,'--url',h.BASE,'--endpoint-type','chat',
        '--api-key',h.KEY,'--streaming','--input-file',str(folder.parent/'inputs.jsonl'),
        '--custom-dataset-type','mooncake_trace','--no-fixed-schedule','--dataset-sampling-strategy','sequential',
        '--concurrency','64','--request-count',str(COUNT),'--benchmark-duration','60','--benchmark-grace-period','120',
        '--request-timeout-seconds','120','--wait-for-model-timeout','0','--tokenizer','builtin','--use-server-token-count',
        '--use-legacy-max-tokens','--random-seed','20261111','--workers-max','4','--record-processors','2',
        '--ui','none','--no-gpu-telemetry','--no-server-metrics','--export-level','raw','--export-http-trace',
        '--artifact-dir',str(folder/'aiperf')]


def mock_states_match(states,manifest):
    actual={node.get('node_id'):node for node in states}
    if set(actual)!={node['node_id'] for node in manifest['nodes']}:return False
    for expected in manifest['nodes']:
        node=actual[expected['node_id']]
        required=dict(base_latency_ms=expected['base_ms'],tpot_ms=expected['tpot_ms'],rng_seed=expected['rng_seed'],
            queue_threshold=16,queue_slope_ms=40,max_queue_delay_ms=1500,max_inflight=200,tokens_range=[128,128],
            model_name=h.MODEL,tpot_batch_profile='legacy',tpot_batch_threshold=6,tpot_batch_slope=.08,
            tpot_max_multiple=4,deterministic_request_seed=True,error_rate=0,overload_rate=0,unavailable_rate=0)
        if any(node.get(key)!=value for key,value in required.items()):return False
    return True


def run_arm(root,manifest,face):
    folder=root/face;folder.mkdir()
    receipt=dict(face=face,state='starting',started_unix=time.time(),dispatch_seconds=60,concurrency=64,
        gateway_sha256=sha(GATEWAY),mock_sha256=sha(MOCK))
    cluster=Cluster(folder);gateway=None;client=None;client_log=None
    try:
        assert sha(GATEWAY)==manifest['gateway_sha256'] and sha(MOCK)==manifest['mock_sha256']
        assert sha(root/'inputs.jsonl')==manifest['inputs_sha256'] and sha(root/'labels.jsonl')==manifest['labels_sha256']
        free_ports([28090]);cluster.start()
        config=make_config(manifest['collection'],manifest['options'],face)
        gateway=h.Gateway.__new__(h.Gateway)
        gateway.__init__(str((folder/'instance').relative_to(OUT)),config,diagnostics=False,
            extra_args=['-routing=round_robin'] if face=='baseline' else None)
        if face=='gateway':gateway.wait_index(h.count(manifest['collection']))
        time.sleep(2)
        receipt['initial_status']=cluster.status();save(folder/'cache-before.json',gateway.stats())
        assert all(node.get('inflight')==0 for node in receipt['initial_status'])
        assert mock_states_match(receipt['initial_status'],manifest),'Mock runtime settings differ from frozen manifest'
        assert all(node.get('completed')==0 for node in receipt['initial_status']),'Mock state was not fresh'
        command=aiperf_command(folder);receipt['command']=command;receipt['state']='running';save(folder/'receipt.json',receipt)
        env={key:value for key,value in os.environ.items() if not key.upper().startswith(('QDRANT__','LLAMA_ARG_'))}
        temp=folder/'temp';temp.mkdir()
        env.update(PYTHONUTF8='1',PYTHONIOENCODING='utf-8',NO_PROXY='127.0.0.1,localhost',no_proxy='127.0.0.1,localhost',
            TEMP=str(temp),TMP=str(temp),GOMAXPROCS='4',HF_HUB_OFFLINE='1',TOKENIZERS_PARALLELISM='false',
            TIKTOKEN_CACHE_DIR=str(AIPERF_HOME/'tiktoken-cache'),AIPERF_HTTP_CONNECTION_LIMIT='128',
            AIPERF_SERVICE_HEARTBEAT_MISSED_THRESHOLD='24',AIPERF_DATASET_MMAP_CACHE_ENABLED='false',AIPERF_DATASET_MMAP_BASE_PATH=str(folder/'mmap'))
        client_log=(folder/'aiperf-console.log').open('xb')
        client=subprocess.Popen(command,cwd=folder,env=env,stdin=subprocess.DEVNULL,stdout=client_log,
            stderr=subprocess.STDOUT,**h.owned.hidden_console())
        receipt['aiperf_pid']=client.pid;save(folder/'receipt.json',receipt)
        print(face+': AIPerf C64/60s started',flush=True)
        deadline=time.monotonic()+300
        with (folder/'telemetry.jsonl').open('x',encoding='utf-8') as telemetry:
            while client.poll() is None:
                if time.monotonic()>deadline:raise TimeoutError('AIPerf outer execution deadline')
                telemetry.write(json.dumps(dict(unix=time.time(),nodes=cluster.status(),memory_available=psutil.virtual_memory().available))+'\n')
                telemetry.flush();time.sleep(1)
        receipt['aiperf_exit_code']=client.returncode
        export=read(folder/'aiperf/profile_export_aiperf.json');receipt['export_complete']=export.get('is_complete') is True
        receipt['final_status']=cluster.status();receipt['finished_unix']=time.time();receipt['state']='finished'
        cache=gateway.stats();save(folder/'cache-after.json',cache)
        response=gateway.client.get(h.BASE+'/metrics');response.raise_for_status();(folder/'metrics-after.txt').write_text(response.text,encoding='utf-8')
        save(folder/'receipt.json',receipt)
        if client.returncode!=0 or not receipt['export_complete']:raise RuntimeError('AIPerf did not exit0 with complete export')
        if any(node.get('inflight') for node in receipt['final_status']):raise RuntimeError('origin requests still active after complete export')
        if face=='gateway':
            assert cache['semantic_l3']['stores']==0
            assert not any(cache['layer_hits'].values())
            assert cache.get('stores',0)==0 and cache.get('l1_admissions',0)==0
        print(face+': complete export, exit0',flush=True)
    except BaseException as error:
        receipt.update(state='failed',error=str(error),traceback=traceback.format_exc(),finished_unix=time.time())
        save(folder/'receipt.json',receipt);raise
    finally:
        if client is not None:close_owned(client,client_log,folder/'aiperf-closed.json')
        elif client_log is not None:client_log.close()
        if gateway is not None and hasattr(gateway,'proc'):
            if hasattr(gateway,'client'):gateway.close()
            else:close_owned(gateway.proc,gateway.log,folder/'gateway-startup-failure-closed.json')
        cluster.close()


def decode(raw):
    text=[];done=finish=False;first=last=None;events=0;usage={};invalid=0;node=None
    for response in raw.get('responses') or []:
        for packet in response.get('packets') or []:
            value=packet.get('value')
            if value=='[DONE]':done=True;continue
            try:body=json.loads(value)
            except (TypeError,ValueError):invalid+=1;continue
            if not isinstance(body,dict):invalid+=1;continue
            match=re.fullmatch(r'chatcmpl-mock-(.+)-[a-z0-9]+',body.get('id',''))
            if match:node=match.group(1)
            if isinstance(body.get('usage'),dict):usage=body['usage']
            for choice in body.get('choices') or []:
                finish|=choice.get('finish_reason') is not None
                content=(choice.get('delta') or {}).get('content')
                if isinstance(content,str):
                    text.append(content)
                    if content and isinstance(response.get('perf_ns'),int):
                        stamp=response['perf_ns'];first=stamp if first is None else first;last=stamp;events+=1
    began=raw.get('start_perf_ns');units=usage.get('completion_tokens')
    return dict(answer=''.join(text),done=done,finish=finish,invalid_sse_packets=invalid,
        body_origin_node=node,output_units=units,content_events=events,
        content_ttft_ms=(first-began)/1e6 if first is not None and isinstance(began,int) else None,
        receive_tpot_ms=(last-first)/1e6/(units-1) if events>=2 and finite(units) and units>1 else None)


def peak(intervals,basis='half-open request intervals'):
    changes=Counter();invalid=0
    for start,end in intervals:
        if not isinstance(start,int) or not isinstance(end,int) or end<start:invalid+=1;continue
        changes[start]+=1;changes[end]-=1
    active=maximum=0
    over64=[];events=sorted(changes.items())
    for index,(at,change) in enumerate(events):
        active+=change;maximum=max(active,maximum)
        if active>64 and index+1<len(events) and events[index+1][0]>at:
            over64.append(dict(start_ns=at,end_ns=events[index+1][0],active=active))
    return dict(peak=maximum if changes else None,terminal_active=active,invalid_intervals=invalid,
        basis=basis,over64_segments=over64,over64_duration_ns=sum(row['end_ns']-row['start_ns'] for row in over64))


def raw_receive_interval(raw):
    # Same-host perf_counter_ns is shared across worker processes. Keep the
    # pre-dispatch start, which conservatively precedes header/body writes;
    # the final SSE [DONE] timestamp follows receiving the complete payload.
    start=raw.get('start_perf_ns');responses=raw.get('responses') or []
    times=[response.get('perf_ns') for response in responses]
    done=bool(responses) and any(packet.get('value')=='[DONE]' for packet in responses[-1].get('packets') or [])
    if type(start) is not int or not times or not all(type(value) is int for value in times) or not done:
        return None,None
    if times!=sorted(times) or times[0]<start:return None,None
    return start,times[-1]


def mock_stage_index(folder):
    result={};duplicates=0
    for path in folder.glob('mock-*.log'):
        for line in path.open(encoding='utf-8-sig',errors='replace'):
            at=line.find('{')
            if at<0:continue
            try:row=json.loads(line[at:])
            except ValueError:continue
            if row.get('event')=='mock_request_stages' and row.get('request_id'):
                duplicates+=row['request_id'] in result;result[row['request_id']]=row
    return result,duplicates


def analyze_arm(root,face,labels):
    folder=root/face;artifact=folder/'aiperf';receipt=read(folder/'receipt.json')
    export=read(artifact/'profile_export_aiperf.json')
    if receipt.get('state')!='finished' or receipt.get('aiperf_exit_code')!=0 or export.get('is_complete') is not True:
        raise RuntimeError('analyze only closed complete exit0 arms')
    native={};native_duplicates=0
    for row in rows(artifact/'profile_export.jsonl'):
        meta=row.get('metadata') or {}
        if meta.get('benchmark_phase','profiling')!='profiling':continue
        identity=meta.get('x_request_id');native_duplicates+=identity in native;native[identity]=row
    stage_index,stage_duplicates=mock_stage_index(folder)
    records=[];seen=set();duplicates=0
    for raw in rows(artifact/'profile_export_raw.jsonl'):
        meta=raw.get('metadata') or {}
        if meta.get('benchmark_phase','profiling')!='profiling':continue
        session=meta.get('conversation_id');client=meta.get('x_request_id');label=labels.get(session)
        if label is None:raise ValueError('unmapped raw session '+str(session))
        duplicates+=session in seen;seen.add(session)
        row=native.get(client,{})
        trace=row.get('trace_data') or {};headers={str(k).lower():str(v) for k,v in (trace.get('response_headers') or {}).items()}
        decoded=decode(raw);status=headers.get('x-cache-status');layer=headers.get('x-cache-layer')
        hit=status=='HIT';reused=hit or status=='MERGED';cancelled=bool(meta.get('was_cancelled'))
        success=raw.get('status')==200 and decoded['done'] and decoded['finish'] and not cancelled and not raw.get('error') and not row.get('error') and not decoded['invalid_sse_packets']
        correct_hit=success and hit and layer=='L3' and label['cohort']=='REPEAT' and decoded['answer']==label['expected_answer']
        wrong_hit=reused and (label['cohort']=='NEW' or decoded['answer']!=label['expected_answer'])
        generated=not reused;stage=stage_index.get(headers.get('x-request-id'),{})
        units=stage.get('output_work_units');wall=stage.get('decode_wall_ms')
        server_tpot=wall/units if generated and stage.get('status')=='completed' and finite(wall) and finite(units) and units>0 else None
        payload=raw.get('payload') or {};prompt=''.join(message.get('content','') for message in payload.get('messages',[]) if message.get('role')=='user')
        raw_start,raw_end=raw_receive_interval(raw)
        item=dict(session_id=session,sequence=label['sequence'],cohort=label['cohort'],client_request_id=client,
            gateway_request_id=headers.get('x-request-id'),http_status=raw.get('status'),success=success,cancelled=cancelled,
            error=raw.get('error') or row.get('error'),cache_status=status,cache_layer=layer,correct_l3_hit=correct_hit,wrong_reuse=wrong_hit,
            generated_origin=generated,gold_answer=label['expected_answer'],prompt_sha_matches=hashlib.sha256(prompt.encode()).hexdigest()==label['prompt_sha256'],
            http_start_ns=trace.get('request_headers_sent_ns'),http_end_ns=trace.get('response_receive_end_ns'),
            http_start_perf_ns=raw_start,http_end_perf_ns=raw_end,
            l3_ms=float(headers['x-semantic-query-ms']) if headers.get('x-semantic-query-ms') else None,
            native_ttft_ms=(row.get('metrics',{}).get('time_to_first_token') or {}).get('value'),
            e2e_ms=(row.get('metrics',{}).get('request_latency') or {}).get('value'),mock_decode_wall_per_work_unit_ms=server_tpot,
            mock_stage_found=bool(stage),**decoded)
        records.append(item)
    save(folder/'requests-audited.json',records)
    groups={}
    for name,predicate in [('ALL',lambda r:True),('NEW',lambda r:r['cohort']=='NEW'),('REPEAT',lambda r:r['cohort']=='REPEAT'),
        ('L3_correct_positive',lambda r:r['correct_l3_hit']),('origin_only',lambda r:r['generated_origin'])]:
        selected=[row for row in records if predicate(row)];complete=[row for row in selected if row['success']]
        groups[name]=dict(dispatched=len(selected),success=len(complete),errors=len(selected)-len(complete),
            paths=dict(Counter(str(row['cache_status'])+'/'+str(row['cache_layer']) for row in selected)),
            correct_l3_hits=sum(row['correct_l3_hit'] for row in selected),wrong_reuse=sum(row['wrong_reuse'] for row in selected),
            native_ttft_ms=metrics(row['native_ttft_ms'] for row in complete),content_ttft_ms=metrics(row['content_ttft_ms'] for row in complete),
            e2e_ms=metrics(row['e2e_ms'] for row in complete),l3_ms=metrics(row['l3_ms'] for row in complete),
            mock_decode_wall_per_work_unit_ms=metrics(row['mock_decode_wall_per_work_unit_ms'] for row in complete if row['generated_origin']),
            origin_receive_tpot_ms=metrics(row['receive_tpot_ms'] for row in complete if row['generated_origin']))
    cohorts=Counter(row['cohort'] for row in records)
    http=peak([(row['http_start_perf_ns'],row['http_end_perf_ns']) for row in records],
        basis='all-worker same-host monotonic application request/output interval: raw pre-dispatch start to final SSE [DONE] receive; not packet/EOF instrumentation')
    trace_http=peak([(row['http_start_ns'],row['http_end_ns']) for row in records],
        basis='diagnostic only: independently wall-anchored request-header callback to last body-chunk trace intervals')
    dispatched=sorted(row['sequence'] for row in records)
    cache=read(folder/'cache-after.json')
    manifest=read(root/'manifest.json')
    initial={node['node_id']:node for node in receipt.get('initial_status',[])}
    final={node['node_id']:node for node in receipt.get('final_status',[])}
    observed_origins=Counter(row['body_origin_node'] for row in records if row['success'] and row['generated_origin'])
    backend_deltas={node:final[node].get('completed',0)-initial[node].get('completed',0) for node in initial.keys()&final.keys()}
    checks=dict(all_mapped=True,unique_sessions=duplicates==0,unique_native_ids=native_duplicates==0,
        expected_aiperf_version=export.get('aiperf_version')=='0.13.0',
        native_records_match_raw=len(native)==len(records),all_payloads_match=all(row['prompt_sha_matches'] for row in records),
        contiguous_dispatched_workload_prefix=dispatched==list(range(len(records))),strict_5050_with_odd_tail=abs(cohorts['NEW']-cohorts['REPEAT'])<=1,
        all_requests_successful=all(row['success'] for row in records),no_wrong_reuse=not any(row['wrong_reuse'] for row in records),
        no_NEW_reuse=not any(row['cohort']=='NEW' and row['cache_status'] in ('HIT','MERGED') for row in records),
        valid_application_intervals=http['invalid_intervals']==0 and http['terminal_active']==0,
        actual_application_peak_at_most64=http['peak'] is not None and http['peak']<=64,
        raw_count_matches_export=len(records)==export.get('request_count',{}).get('avg'),
        complete_count_matches_export=sum(row['success'] for row in records)==export.get('completed_request_count',{}).get('avg'),
        no_duplicate_mock_stage_ids=stage_duplicates==0,
        all_origin_stages_matched=all(row['mock_stage_found'] for row in records if row['generated_origin']),
        actual_Mock_parameters_match=mock_states_match(list(initial.values()),manifest) and mock_states_match(list(final.values()),manifest),
        fresh_Mock_state=bool(initial) and all(node.get('completed')==0 for node in initial.values()),
        final_Mock_inflight_zero=bool(final) and all(node.get('inflight')==0 for node in final.values()),
        origin_completion_counts_match=None not in observed_origins and backend_deltas=={node['node_id']:observed_origins.get(node['node_id'],0) for node in manifest['nodes']})
    if face=='gateway':
        checks.update(readonly_no_l3_stores=cache['semantic_l3']['stores']==0,
            no_exact_promotions=not any(cache['layer_hits'].values()) and cache.get('l1_admissions',0)==0,
            cache_hits_are_L3=all(row['cache_layer']=='L3' for row in records if row['cache_status']=='HIT'))
    else:checks['baseline_no_reuse']=not any(row['cache_status'] in ('HIT','MERGED') for row in records)
    summary=dict(face=face,aiperf_version=export.get('aiperf_version'),cohorts=dict(cohorts),groups=groups,
        positive_correct_l3_hit_rate=groups['REPEAT']['correct_l3_hits']/groups['REPEAT']['dispatched'] if groups['REPEAT']['dispatched'] else None,
        http_concurrency=http,http_concurrency_trace_wall_diagnostic=trace_http,
        check_migrations={'valid_http_intervals':'valid_application_intervals',
            'actual_http_peak_at_most64':'actual_application_peak_at_most64; measures application request/output intervals, not wire/EOF activity'},
        checks=checks,all_checks_pass=all(checks.values()),cache_after=cache,
        backend_completed_deltas=backend_deltas,observed_origin_distribution=dict(observed_origins),
        native={key:export.get(key) for key in ('request_throughput','request_count','completed_request_count','request_error_rate',
            'benchmark_duration','time_to_first_token','request_latency','output_token_throughput','inter_token_latency')},
        errors=export.get('error_summary'),
        boundaries=['Only cached HIT answers are judged against supplied gold; Mock MISS output is not LLM correctness.',
            'TPOT is reported only for origin rows and labelled Mock output work unit. Cached replay is not generation.',
            'Server output unit counts differ by response source; mixed token throughput cannot establish real-model speed.'])
    save(folder/'analysis.json',summary)
    return summary


def analyze(root):
    labels={row['session_id']:row for row in rows(root/'labels.jsonl')}
    result={face:analyze_arm(root,face,labels) for face in ('baseline','gateway')}
    comparison={}
    for metric in ('request_throughput',):
        baseline=result['baseline']['native'][metric].get('avg');gateway=result['gateway']['native'][metric].get('avg')
        comparison[metric]=dict(baseline=baseline,gateway=gateway,change_percent=(gateway/baseline-1)*100 if baseline else None)
    for metric in ('native_ttft_ms','content_ttft_ms','e2e_ms'):
        comparison[metric]={}
        for percentile in ('avg','p50','p95','p99'):
            before=result['baseline']['groups']['ALL'][metric][percentile];after=result['gateway']['groups']['ALL'][metric][percentile]
            comparison[metric][percentile]=dict(baseline=before,gateway=after,reduction_percent=(1-after/before)*100 if finite(before) and before and finite(after) else None)
    summary=dict(arms=result,comparison=comparison,all_checks_pass=all(value['all_checks_pass'] for value in result.values()))
    save(root/'summary.json',summary)
    if not summary['all_checks_pass']:raise RuntimeError('closed-arm evidence checks failed; see summary.json')
    return summary


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--selection',required=True)
    parser.add_argument('--collection',required=True)
    parser.add_argument('--positive-queries',required=True)
    parser.add_argument('--output',required=True)
    parser.add_argument('--run',action='store_true',help='Explicitly start owned four-Mock arms; default only prepares files')
    args=parser.parse_args();root,manifest=prepare(args)
    if not args.run:
        print(json.dumps(dict(state='PREPARED_ONLY',output=str(root),network_requests=0,inputs_sha256=manifest['inputs_sha256'])))
        return
    execution=dict(state='running',started_unix=time.time(),root_dependency_controller_touched=False)
    try:
        free_ports([28090,*PORTS])
        run_arm(root,manifest,'baseline');run_arm(root,manifest,'gateway')
        result=analyze(root);execution.update(state='PASS',all_checks_pass=result['all_checks_pass'])
    except BaseException as error:
        execution.update(state='FAIL',error=str(error),traceback=traceback.format_exc());raise
    finally:
        execution['finished_unix']=time.time();save(root/'execution.json',execution)


if __name__=='__main__':main()
