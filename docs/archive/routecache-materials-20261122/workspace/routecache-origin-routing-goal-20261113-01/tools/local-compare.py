"""C32 full-cache comparison helpers; independent copy of the sealed old runner.

Only the new RUN is written. All reuse is audited against frozen exact GT.
"""
from collections import Counter
import copy
import hashlib
import json
import math
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import time
import traceback
from health_ledger_v2 import drain_from_log, strict_stop

import httpx
import psutil
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
import origin_support as h

OUT=h.OUT
PORTS=(39111,39112,39113,39114)
AUDIT=OUT.parent/'routecache-audit-opt-20261111-01'
MOCK=OUT/'build/mock-backend.exe'
AIPERF_HOME=OUT.parent/'aiperf-mock-c200-60s-20261103-002925-0bb14c'
AIPERF=AIPERF_HOME/'venv/Scripts/aiperf.exe'
GATEWAY=None  # Bound to the reviewed QUALIFIED.json binary by run.py before any arm.
COUNT=65536
CONCURRENCY=32
DURATION=60
GRACE=120
REQUIRED_ENVIRONMENT={}


def save(path,value):
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')


def read(path):return json.loads(path.read_text(encoding='utf-8-sig'))


def rows(path):
    with path.open(encoding='utf-8-sig') as stream:
        for line in stream:
            text=line.strip()
            if not text:continue
            if Path(path).name=='gateway.log' and text.startswith('[startup]'):continue
            value=json.loads(text)
            if not isinstance(value,dict):raise ValueError(f'non-object structured record: {path}')
            yield value


def sha(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def finite(value):return isinstance(value,(int,float)) and not isinstance(value,bool) and math.isfinite(value)


def metrics(values):
    values=sorted(value for value in values if finite(value))
    if not values:return dict(n=0,avg=None,min=None,p50=None,p90=None,p95=None,p99=None,max=None)
    return dict(n=len(values),avg=sum(values)/len(values),min=values[0],max=values[-1],
        **{f'p{p}':values[max(0,math.ceil(len(values)*p/100)-1)] for p in (50,90,95,99)})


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


class Gateway:
    def __init__(self,folder,config,extra_args=None):
        self.folder=folder;self.folder.mkdir(parents=True,exist_ok=False)
        self.config=config;save(self.folder/'config.json',config)
        env={key:value for key,value in os.environ.items() if not key.upper().startswith(('QDRANT__','LLAMA_ARG_'))}
        env.update(REQUIRED_ENVIRONMENT)
        env.update(MAAS_GATEWAY_ENABLE_TEST_CACHE_FIXTURE='0',MAAS_GATEWAY_ENABLE_L3_DIAGNOSTICS='0')
        env.setdefault('GOMAXPROCS','4')
        self.log=(self.folder/'gateway.log').open('xb')
        command=[str(GATEWAY),'-config',str(self.folder/'config.json'),'-semantic-shutdown-drain','8s',*(extra_args or [])]
        self.proc=subprocess.Popen(command,cwd=self.folder,env=env,stdin=subprocess.DEVNULL,
            stdout=self.log,stderr=subprocess.STDOUT,**h.owned.hidden_console())
        save(self.folder/'started.json',dict(pid=self.proc.pid,command=command,executable_sha256=sha(GATEWAY),
             required_environment={key:env[key] for key in (*REQUIRED_ENVIRONMENT,'MAAS_GATEWAY_ENABLE_TEST_CACHE_FIXTURE','MAAS_GATEWAY_ENABLE_L3_DIAGNOSTICS')}))
        self.client=httpx.Client(trust_env=False,timeout=120,limits=httpx.Limits(max_connections=80,max_keepalive_connections=80))
        deadline=time.monotonic()+90
        while time.monotonic()<deadline:
            if self.proc.poll() is not None:raise RuntimeError(f'gateway exited {self.proc.returncode}: {self.folder}')
            try:
                if self.client.get(h.BASE+'/readyz').status_code==200:return
            except httpx.HTTPError:pass
            time.sleep(.2)
        raise TimeoutError('gateway startup')

    def stats(self):
        response=self.client.get(h.BASE+'/debug/cache',headers={'Authorization':'Bearer '+h.KEY})
        response.raise_for_status();return response.json()

    def wait_index(self,expected,timeout=90):
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            stats=self.stats()['semantic_l3'];value=stats.get('stage1_index',{})
            if value.get('ready') and value.get('entries',0)>=expected:
                save(self.folder/'index-ready.json',value);break
            time.sleep(.2)
        else:raise TimeoutError('complete metadata index not ready')
        disabled=self.config['cache']['l3'].get('disable_vector_snapshot_warm',False)
        l3=self.config['cache']['l3']
        # Sealed lifecycle v7 warms with max(QueryBudget, Stage1.IndexRefresh).
        # Observe its declared bound without changing either service budget.
        warm_budget_ms=max(l3['query_budget_ms'],l3.get('stage1',{}).get('index_refresh_ms',0))
        wait_seconds=max(5,warm_budget_ms/1000+3)
        save(self.folder/'vector-warm-wait.json',dict(declared_budget_ms=warm_budget_ms,
             wait_seconds=wait_seconds,query_budget_ms=l3['query_budget_ms'],
             index_refresh_ms=l3.get('stage1',{}).get('index_refresh_ms')))
        deadline=time.monotonic()+wait_seconds
        terminal={'ready','timeout','canceled','too_large','incomplete','invalid','error','superseded'}
        while time.monotonic()<deadline:
            stats=self.stats()['semantic_l3'];status=stats.get('vectorwarm_result')
            if disabled:
                if stats.get('vectorwarm_enabled') is not False or status!='disabled':raise RuntimeError('vector warm disable mismatch')
                if any(stats.get(key,0) for key in ('vectorwarm_attempts','vectorwarm_success','vectorwarm_errors')):raise RuntimeError('disabled vector warm attempted work')
                break
            if stats.get('vectorwarm_enabled') is not True:raise RuntimeError('vector warm enable mismatch')
            if stats.get('vectorwarm_attempts',0)>=1 and status in terminal:break
            time.sleep(.1)
        else:
            save(self.folder/'vector-warm-not-terminal.json',dict(disabled=disabled,
                wait_seconds=wait_seconds,stats={key:value for key,value in stats.items() if key.startswith('vectorwarm_')}))
            raise TimeoutError('initial vector-warm operation not terminal within declared window')
        save(self.folder/'vector-warm-settled.json',dict(disabled=disabled,
             stats={key:value for key,value in stats.items() if key.startswith('vectorwarm_')},
             basis='initial optional client operation terminal; not proof remote server work stopped'))
        if globals().get('REQUIRE_VECTOR_WARM_READY',False):
            if (stats.get('vectorwarm_result')!='ready' or stats.get('vectorwarm_ready') is not True or
                    stats.get('vectorwarm_entries',0)<expected or stats.get('vectorwarm_success',0)<1 or
                    stats.get('vectorwarm_errors',0)!=0):
                raise RuntimeError('integrated stage requires complete successful vector warm with zero errors')

    def close(self):
        self.client.close()
        close_owned(self.proc,self.log,self.folder/'closed.json')


def aiperf_command(folder):
    return [str(AIPERF),'profile','--model',h.MODEL,'--url',h.BASE,'--endpoint-type','chat',
        '--api-key',h.KEY,'--streaming','--input-file',str(folder.parent/'inputs.jsonl'),
        '--custom-dataset-type','mooncake_trace','--no-fixed-schedule','--dataset-sampling-strategy','sequential',
        '--concurrency',str(CONCURRENCY),'--request-count',str(COUNT),'--benchmark-duration',str(DURATION),'--benchmark-grace-period',str(GRACE),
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
    receipt=dict(face=face,state='starting',started_unix=time.time(),dispatch_seconds=DURATION,concurrency=CONCURRENCY,
        gateway_sha256=sha(GATEWAY),mock_sha256=sha(MOCK))
    cluster=Cluster(folder);gateway=None;client=None;client_log=None
    try:
        assert sha(GATEWAY)==manifest['gateway_sha256'] and sha(MOCK)==manifest['mock_sha256']
        assert sha(root/'inputs.jsonl')==manifest['inputs_sha256'] and sha(root/'labels.jsonl')==manifest['labels_sha256']
        free_ports([38090]);cluster.start()
        config=copy.deepcopy(manifest['configs'][face])
        gateway=Gateway.__new__(Gateway)
        gateway.__init__(folder/'instance',config,
            extra_args=['-routing=round_robin'] if face=='baseline' else None)
        if face=='gateway':gateway.wait_index(h.count(manifest['collection']))
        time.sleep(2)
        receipt['initial_status']=cluster.status();cache_before=gateway.stats();save(folder/'cache-before.json',cache_before)
        assert not any(cache_before.get('layer_hits',{}).values()),'fresh gateway had prior exact/cache hits'
        assert cache_before.get('l1_admissions',0)==0,'L1 was not cold'
        assert all(node.get('inflight')==0 for node in receipt['initial_status'])
        assert mock_states_match(receipt['initial_status'],manifest),'Mock runtime settings differ from frozen manifest'
        assert all(node.get('completed')==0 for node in receipt['initial_status']),'Mock state was not fresh'
        command=aiperf_command(folder);receipt['command']=command;receipt['state']='running';save(folder/'receipt.json',receipt)
        env={key:value for key,value in os.environ.items() if not key.upper().startswith(('QDRANT__','LLAMA_ARG_'))}
        temp=folder/'temp';temp.mkdir()
        env.update(PYTHONUTF8='1',PYTHONIOENCODING='utf-8',NO_PROXY='127.0.0.1,localhost',no_proxy='127.0.0.1,localhost',
            TEMP=str(temp),TMP=str(temp),GOMAXPROCS='4',HF_HUB_OFFLINE='1',TOKENIZERS_PARALLELISM='false',
            TIKTOKEN_CACHE_DIR=str(OUT/'runtime/tiktoken-cache'),AIPERF_HTTP_CONNECTION_LIMIT='128',
            AIPERF_SERVICE_HEARTBEAT_MISSED_THRESHOLD='24',AIPERF_DATASET_MMAP_CACHE_ENABLED='false',AIPERF_DATASET_MMAP_BASE_PATH=str(folder/'mmap'))
        client_log=(folder/'aiperf-console.log').open('xb')
        client=subprocess.Popen(command,cwd=folder,env=env,stdin=subprocess.DEVNULL,stdout=client_log,
            stderr=subprocess.STDOUT,**h.owned.hidden_console())
        receipt['aiperf_pid']=client.pid;save(folder/'receipt.json',receipt)
        print(face+f': AIPerf C{CONCURRENCY}/{DURATION}s started',flush=True)
        deadline=time.monotonic()+300
        with (folder/'telemetry.jsonl').open('x',encoding='utf-8') as telemetry:
            while client.poll() is None:
                if time.monotonic()>deadline:raise TimeoutError('AIPerf outer execution deadline')
                telemetry.write(json.dumps(dict(unix=time.time(),nodes=cluster.status(),memory_available=psutil.virtual_memory().available))+'\n')
                telemetry.flush();time.sleep(1)
        receipt['aiperf_exit_code']=client.returncode
        export=read(folder/'aiperf/profile_export_aiperf.json');receipt['export_complete']=export.get('is_complete') is True
        receipt['final_status']=cluster.status();receipt['finished_unix']=time.time();receipt['state']='finished'
        receipt['cache_after_snapshot_phase']='pre_shutdown_http_poll'
        receipt['cache_after_captured_unix']=time.time()
        cache=gateway.stats();save(folder/'cache-after.json',cache)
        response=gateway.client.get(h.BASE+'/metrics');response.raise_for_status();(folder/'metrics-after.txt').write_text(response.text,encoding='utf-8')
        save(folder/'receipt.json',receipt)
        if client.returncode!=0 or not receipt['export_complete']:raise RuntimeError('AIPerf did not exit0 with complete export')
        if any(node.get('inflight') for node in receipt['final_status']):raise RuntimeError('origin requests still active after complete export')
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
        if receipt.get('state')=='finished':
            paths=[folder/'aiperf-closed.json',folder/'instance/closed.json',
                   *[folder/f'mock-{index}-closed.json' for index in range(1,5)]]
            closures={str(path.relative_to(folder)):read(path) for path in paths}
            receipt['process_closures']=closures
            receipt['all_arm_processes_closed_normally']=all(not row['forced'] and row['exit_code']==0 for row in closures.values())
            save(folder/'receipt.json',receipt)
            if not receipt['all_arm_processes_closed_normally']:
                receipt.update(state='failed_shutdown',error='a measured arm process failed normal shutdown')
                save(folder/'receipt.json',receipt)
                raise RuntimeError('measured arm shutdown failed; retain all completed native/raw records')


def decode(raw):
    text=[];done=finish=False;first=last=None;events=0;usage={};invalid=0;node=None;invalid_roles=0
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
                delta=choice.get('delta') or {}
                if 'role' in delta and delta['role']!='assistant':invalid_roles+=1
                finish|=choice.get('finish_reason') is not None
                content=(choice.get('delta') or {}).get('content')
                if isinstance(content,str):
                    text.append(content)
                    if content and isinstance(response.get('perf_ns'),int):
                        stamp=response['perf_ns'];first=stamp if first is None else first;last=stamp;events+=1
    began=raw.get('start_perf_ns');units=usage.get('completion_tokens')
    return dict(answer=''.join(text),done=done,finish=finish,invalid_sse_packets=invalid,invalid_delta_role_packets=invalid_roles,
        body_origin_node=node,output_units=units,content_events=events,
        content_ttft_ms=(first-began)/1e6 if first is not None and isinstance(began,int) else None,
        receive_tpot_ms=(last-first)/1e6/(units-1) if events>=2 and finite(units) and units>1 else None)


def peak(intervals,basis='half-open request intervals'):
    changes=Counter();invalid=0
    for start,end in intervals:
        if not isinstance(start,int) or not isinstance(end,int) or end<start:invalid+=1;continue
        changes[start]+=1;changes[end]-=1
    active=maximum=0
    over_limit=[];events=sorted(changes.items())
    for index,(at,change) in enumerate(events):
        active+=change;maximum=max(active,maximum)
        if active>CONCURRENCY and index+1<len(events) and events[index+1][0]>at:
            over_limit.append(dict(start_ns=at,end_ns=events[index+1][0],active=active))
    return dict(peak=maximum if changes else None,terminal_active=active,invalid_intervals=invalid,
        basis=basis,over_limit_segments=over_limit,over_limit_duration_ns=sum(row['end_ns']-row['start_ns'] for row in over_limit))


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


def backend_accounting(records,stages,initial,final):
    by_id={row['gateway_request_id']:row for row in records}
    classifications=Counter();statuses=Counter();completed=Counter()
    unknown=[];visible_mismatch=[];audit=[]
    for request_id,stage in stages.items():
        row=by_id.get(request_id);node=stage.get('backend_id');status=stage.get('status')
        if row is None:
            classification='unmapped';unknown.append(request_id)
        elif row['cache_status'] in ('HIT','MERGED'):
            classification='speculative_discarded'
        else:
            classification='visible_origin'
            if status!='completed' or node!=row['body_origin_node']:
                visible_mismatch.append(request_id)
        classifications[classification]+=1;statuses[f'{classification}/{status}']+=1
        if status=='completed':completed[node]+=1
        audit.append(dict(classification=classification,
             cache_status=row['cache_status'] if row else None,cache_layer=row['cache_layer'] if row else None,**stage))
    completed_delta={node:final[node].get('completed',0)-initial[node].get('completed',0) for node in initial.keys()&final.keys()}
    expected={node:completed.get(node,0) for node in initial}
    failed_delta={node:final[node].get('failed',0)-initial[node].get('failed',0) for node in initial.keys()&final.keys()}
    rejected_delta={node:final[node].get('rejected',0)-initial[node].get('rejected',0) for node in initial.keys()&final.keys()}
    checks=dict(all_mock_stages_mapped_to_profiled_requests=not unknown,
         every_visible_origin_stage_completed_on_visible_node=not visible_mismatch,
         backend_completed_counts_match_all_completed_stages=bool(initial) and completed_delta==expected,
         backend_rejected_zero=all(value==0 for value in rejected_delta.values()),
         stage_nodes_known=all(stage.get('backend_id') in initial for stage in stages.values()),
         stage_statuses_terminal=all(isinstance(stage.get('status'),str) and stage['status'] not in ('','started','running','pending') for stage in stages.values()))
    return dict(checks=checks,classification_counts=dict(classifications),status_counts=dict(statuses),
         completed_deltas=completed_delta,completed_stage_counts=expected,failed_deltas=failed_delta,
         rejected_deltas=rejected_delta,unmapped_stage_ids=unknown,visible_mismatch_ids=visible_mismatch,
         records=audit,basis='request_id links every backend terminal stage to a visible profiling request; speculative terminal failures are auxiliary work, not primary HTTP errors')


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
        correct_reuse=success and reused and label['cohort']=='REPEAT' and decoded['answer']==label['expected_answer']
        correct_cache_hit=correct_reuse and hit
        correct_hit=correct_cache_hit and layer=='L3'
        wrong_hit=reused and (label['cohort']=='NEW' or decoded['answer']!=label['expected_answer'])
        generated=not reused;stage=stage_index.get(headers.get('x-request-id'),{})
        units=stage.get('output_work_units');wall=stage.get('decode_wall_ms')
        server_tpot=wall/units if generated and stage.get('status')=='completed' and finite(wall) and finite(units) and units>0 else None
        payload=raw.get('payload') or {};prompt=''.join(message.get('content','') for message in payload.get('messages',[]) if message.get('role')=='user')
        raw_start,raw_end=raw_receive_interval(raw)
        item=dict(session_id=session,sequence=label['sequence'],cohort=label['cohort'],client_request_id=client,
            gateway_request_id=headers.get('x-request-id'),http_status=raw.get('status'),success=success,cancelled=cancelled,
            error=raw.get('error') or row.get('error'),invalid_delta_role_packets=decoded['invalid_delta_role_packets'],cache_status=status,cache_layer=layer,correct_l3_hit=correct_hit,
            correct_cache_hit=correct_cache_hit,correct_reuse=correct_reuse,wrong_reuse=wrong_hit,
            generated_origin=generated,gold_answer=label['expected_answer'],prompt_sha_matches=hashlib.sha256(prompt.encode()).hexdigest()==label['prompt_sha256'],
            http_start_ns=trace.get('request_headers_sent_ns'),http_end_ns=trace.get('response_receive_end_ns'),
            http_start_perf_ns=raw_start,http_end_perf_ns=raw_end,
            l3_ms=float(headers['x-semantic-query-ms']) if headers.get('x-semantic-query-ms') else None,
            native_ttft_ms=(row.get('metrics',{}).get('time_to_first_token') or {}).get('value'),
            e2e_ms=(row.get('metrics',{}).get('request_latency') or {}).get('value'),mock_decode_wall_per_work_unit_ms=server_tpot,
            mock_stage_found=bool(stage),mock_stage_status=stage.get('status'),mock_stage_backend=stage.get('backend_id'),
            speculative_origin_stage=bool(stage) and reused,**decoded)
        records.append(item)
    save(folder/'requests-audited.json',records)
    groups={}
    for name,predicate in [('ALL',lambda r:True),('NEW',lambda r:r['cohort']=='NEW'),('REPEAT',lambda r:r['cohort']=='REPEAT'),
        ('L3_correct_positive',lambda r:r['correct_l3_hit']),('cache_correct_positive',lambda r:r['correct_cache_hit']),
        ('origin_only',lambda r:r['generated_origin']),
        *((f'layer_{layer}',lambda r,layer=layer:r['cache_layer']==layer and r['cache_status']=='HIT') for layer in ('L1','L2','L3'))]:
        selected=[row for row in records if predicate(row)];complete=[row for row in selected if row['success']]
        groups[name]=dict(dispatched=len(selected),success=len(complete),errors=len(selected)-len(complete),
            paths=dict(Counter(str(row['cache_status'])+'/'+str(row['cache_layer']) for row in selected)),
            cache_hits=sum(row['cache_status']=='HIT' for row in selected),merged=sum(row['cache_status']=='MERGED' for row in selected),
            correct_cache_hits=sum(row['correct_cache_hit'] for row in selected),correct_reuses=sum(row['correct_reuse'] for row in selected),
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
    backend=backend_accounting(records,stage_index,initial,final)
    save(folder/'backend-work-audited.json',backend)
    checks=dict(all_mapped=True,unique_sessions=duplicates==0,unique_native_ids=native_duplicates==0,
        expected_aiperf_version=export.get('aiperf_version')=='0.13.0',
        native_records_match_raw=len(native)==len(records),all_payloads_match=all(row['prompt_sha_matches'] for row in records),
        contiguous_dispatched_workload_prefix=dispatched==list(range(len(records))),strict_5050_with_odd_tail=abs(cohorts['NEW']-cohorts['REPEAT'])<=1,
        all_requests_successful=all(row['success'] for row in records),no_wrong_reuse=not any(row['wrong_reuse'] for row in records),
        no_NEW_reuse=not any(row['cohort']=='NEW' and row['cache_status'] in ('HIT','MERGED') for row in records),
        valid_application_intervals=http['invalid_intervals']==0 and http['terminal_active']==0,
        actual_application_peak_at_most32=http['peak'] is not None and http['peak']<=CONCURRENCY,
        raw_count_matches_export=len(records)==export.get('request_count',{}).get('avg'),
        complete_count_matches_export=sum(row['success'] for row in records)==export.get('completed_request_count',{}).get('avg'),
        no_duplicate_mock_stage_ids=stage_duplicates==0,
        all_origin_stages_matched=all(row['mock_stage_found'] for row in records if row['generated_origin']),
        actual_Mock_parameters_match=mock_states_match(list(initial.values()),manifest) and mock_states_match(list(final.values()),manifest),
        fresh_Mock_state=bool(initial) and all(node.get('completed')==0 for node in initial.values()),
        final_Mock_inflight_zero=bool(final) and all(node.get('inflight')==0 for node in final.values()),
        visible_origin_nodes_known=None not in observed_origins)
    checks.update(backend['checks'])
    closures=[read(folder/'aiperf-closed.json'),read(folder/'instance/closed.json'),
              *[read(folder/f'mock-{index}-closed.json') for index in range(1,5)]]
    checks['all_arm_processes_closed_normally']=all(not row['forced'] and row['exit_code']==0 for row in closures)
    checks['no_semantic_shutdown_failure']=not any('semantic_shutdown_failed' in line for line in (folder/'instance/gateway.log').open(encoding='utf-8-sig'))
    if globals().get('REQUIRE_STRICT_STREAM_ROLE',False):
        checks['strict_mock_delta_role_contract']=all(r['invalid_delta_role_packets']==0 for r in records)
    if face=='gateway':
        l3_enabled=bool(manifest.get('configs',{}).get(face,{}).get('cache',{}).get('l3',{}).get('enabled'))
        if l3_enabled:
            drain,_,count=drain_from_log(folder/'instance/gateway.log')
            checks['same_arm_post_shutdown_ack_unique']=count==1
            checks['same_arm_post_shutdown_zero_pending_8s']=strict_stop(drain) is True
        checks['cache_hit_layers_known']=all(row['cache_layer'] in ('L1','L2','L3') for row in records if row['cache_status']=='HIT')
    else:checks['baseline_no_reuse']=not any(row['cache_status'] in ('HIT','MERGED') for row in records)
    summary=dict(face=face,aiperf_version=export.get('aiperf_version'),cohorts=dict(cohorts),groups=groups,
        layer_groups={layer:groups['layer_'+layer] for layer in ('L1','L2','L3')},
        correct_cache_hits=groups['ALL']['correct_cache_hits'],correct_l3_hits=groups['ALL']['correct_l3_hits'],
        positive_correct_cache_hit_rate=groups['REPEAT']['correct_cache_hits']/groups['REPEAT']['dispatched'] if groups['REPEAT']['dispatched'] else None,
        positive_correct_l3_hit_rate=groups['REPEAT']['correct_l3_hits']/groups['REPEAT']['dispatched'] if groups['REPEAT']['dispatched'] else None,
        http_concurrency=http,http_concurrency_trace_wall_diagnostic=trace_http,
        check_migrations={'valid_http_intervals':'valid_application_intervals',
            'actual_http_peak_at_most32':'actual_application_peak_at_most32; measures application request/output intervals, not wire/EOF activity'},
        checks=checks,all_checks_pass=all(checks.values()),cache_after=cache,
        backend_completed_deltas=backend['completed_deltas'],observed_origin_distribution=dict(observed_origins),
        backend_work={key:value for key,value in backend.items() if key!='records'},
        native={key:export.get(key) for key in ('request_throughput','request_count','completed_request_count','request_error_rate',
            'benchmark_duration','time_to_first_token','request_latency','output_token_throughput','inter_token_latency')},
        errors=export.get('error_summary'),
        boundaries=['Every HIT/MERGED answer is judged against supplied exact gold; Mock MISS output is not LLM correctness.',
            'TPOT is reported only for origin rows and labelled Mock output work unit. Cached replay is not generation.',
            'Server output unit counts differ by response source; mixed token throughput cannot establish real-model speed.'])
    save(folder/'analysis.json',summary)
    return summary
