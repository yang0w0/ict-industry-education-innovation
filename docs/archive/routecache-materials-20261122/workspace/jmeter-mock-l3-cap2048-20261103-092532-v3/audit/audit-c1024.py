import collections
import csv
import hashlib
import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]


def load(p):
    return json.loads(p.read_text(encoding='utf-8'))


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def counters(p):
    found = {}
    for line in p.read_text(encoding='utf-8').splitlines():
        if line.startswith('rest_responses_total'):
            key, value = line.rsplit(' ', 1)
            found[key] = int(value)
    return found


workload = load(ROOT / 'workload.json')
events = [json.loads(x) for x in (ROOT/'native-stack'/'lifecycle.jsonl').read_text(encoding='utf-8').splitlines()]
out = {'schema': 'independent-c1024-audit-v1', 'scope': 'offline evidence only; no HTTP or process control', 'formal_qualification': False, 'arms': {}, 'checks': {}}
all_rows = {}
for arm in ['baseline', 'l3']:
    case = 'c1024-' + arm
    p = ROOT/'batches'/case
    start, final, result, launch = [load(p/n) for n in ['sampler-start.json','sampler-final.json','result.json','launch.json']]
    rows = list(csv.DictReader((p/'requests.jtl').open(encoding='utf-8-sig', newline='')))
    all_rows[arm] = rows
    run_id = 'cap2048-' + case
    statuses = dict(collections.Counter(x['http_status'] or x['responseCode'] for x in rows))
    success = sum(x['success']=='true' for x in rows)
    identity = start['run_id'] == final['run_id'] == run_id and [x for x in launch['argv'] if x.startswith('-Jrun_id=')]==['-Jrun_id='+run_id]
    source_ok = True
    index_ok = True
    for x in rows:
        worker, seq = int(x['worker_index']), int(x['worker_seq'])
        pair = (seq-1)//2
        g = pair*1024+worker
        cohort = 'NEW' if seq%2 else 'REPEAT'
        i = (g-1)%7200 if cohort=='REPEAT' else g-1 if g<=7200 else -1
        rec = workload['repeat_prompts' if cohort=='REPEAT' else 'new_prompts'][i] if i>=0 else dict(prompt=f'请计算 {1000000+g} 与 {2000000+17*g} 的和，仅给出两数相加的结果。', intent_id='generated-new-'+str(g))
        body = dict(model=workload['model_label'], messages=[dict(role='user', content=rec['prompt'])], temperature=0, max_tokens=512, stream=True, stream_options=dict(include_usage=True))
        expected = hashlib.sha256(json.dumps(body, ensure_ascii=True, separators=(',',':')).encode()).hexdigest()
        source_ok &= x['body_sha256']==expected and x['intent_id']==rec['intent_id']
        index_ok &= x['request_id']==f'{run_id}-w{worker}-s{seq}' and int(x['global_input_index'])==g and x['request_class']==cohort and int(x['pool_index'])==i
    mock_prepared = [x for x in events if x.get('event')=='PROCESS_PREPARED' and x.get('name')=='mock' and pathlib.Path(x['cwd'])==p/'native']
    assert len(mock_prepared)==1
    argv=mock_prepared[0]['argv']
    cap=int(argv[argv.index('-max-inflight')+1])
    resources=[json.loads(x) for x in (p/'resources.jsonl').read_text(encoding='utf-8').splitlines()]
    running=[x['mock_running'] for x in resources if isinstance(x.get('mock_running'),(int,float))]
    account = len(rows)==final['started']==final['terminal']==result['started'] and success==final['successful']==result['success'] and len(rows)-success==final['failed']==result['failed'] and final['active']==0 and final['accounting_closed'] and final['full_dispatch_window']
    intervals = sorted([(float(x['start_elapsed_ms']),1) for x in rows]+[(float(x['terminal_elapsed_ms']),-1) for x in rows])
    active=peak=0
    for _,delta in intervals:
        active+=delta
        peak=max(peak,active)
    checks=dict(actual_intervals_bounded=active==0 and peak==result['actual_client_attempt_peak'] and peak<=1024, identity=identity, request_identity_index=index_ok, body_hash_matches_bound_workload=source_ok, workload_hash_binding=start['workload_sha256']==final['workload_sha256']==sha(ROOT/'workload.json'), complete_denominator=account, status_totals_match=statuses==result['http_statuses'], mock_capacity_2048=cap==2048)
    out['arms'][arm]=dict(checks=checks, counts=dict(started=len(rows),successful=success,failed=len(rows)-success,statuses=statuses,cohorts=dict(collections.Counter(x['request_class'] for x in rows))), actual_client_interval_peak=peak, final_interval_active=active, measured_mock_running_peak=max(running) if running else None, new_cache_hits=sum(x['request_class']=='NEW' and x['cache_status']=='HIT' for x in rows), evidence_sha256={n:sha(p/n) for n in ['sampler-start.json','sampler-final.json','launch.json','requests.jtl','result.json']})

p=ROOT/'batches'/'c1024-l3'
cfg=load(p/'native'/'gateway-config-redacted.json')
before=counters(p/'native-snapshots'/'before'/'qdrant-metrics.txt')
after=counters(p/'native-snapshots'/'after'/'qdrant-metrics.txt')
deltas={k:v-before.get(k,0) for k,v in after.items()}
final=load(p/'sampler-final.json')
start_sec=final['profile_start_epoch_ms']/1000
end_sec=start_sec+final['finalized_elapsed_ms']/1000
native_tasks={}
for name in ['embedding','reranker']:
    proc=[e for e in events if e.get('event')=='PROCESS_STARTED' and e.get('name')==name][0]
    tasks=[]
    for line in (ROOT/'native-stack'/'dependencies'/f'{name}.stderr.log').read_text(encoding='utf-8',errors='replace').splitlines():
        m=re.match(r'^(\d+)\.(\d+)\.(\d+)\.(\d+) .*launch_slot_.*processing task',line)
        if m:
            minute,sec,ms,us=map(int,m.groups())
            t=proc['create_time']+minute*60+sec+ms/1000+us/1000000
            if start_sec<=t<=end_sec:
                tasks.append(line)
    native_tasks[name]={'task_launches_in_c1024_l3_measurement_interval':len(tasks),'first':tasks[:1],'time_binding':'process create_time plus log monotonic relative prefix; approximate startup-origin offset'}
hits=[x for x in all_rows['l3'] if x['cache_status']=='HIT' and x['cache_tier']=='L3']
out['l3_evidence']=dict(capacities=dict(gateway=cfg['routing']['max_concurrency_per_instance'],short_queue=cfg['routing']['queue']['short_capacity'],long_queue=cfg['routing']['queue']['long_capacity'],max_wait_ms=cfg['routing']['queue']['max_wait_ms']),l3_hits=len(hits),new_l3_hits=sum(x['request_class']=='NEW' for x in hits),repeat_l3_hits=sum(x['request_class']=='REPEAT' for x in hits),qdrant_rest_counter_deltas=deltas,native_model_task_evidence=native_tasks,collection=load(p/'native-snapshots'/'after'/'collection.txt')['result']['points_count'])
out['checks']['both_backend_peaks_exceed_200']=all(a['measured_mock_running_peak'] is not None and a['measured_mock_running_peak']>200 for a in out['arms'].values())
out['checks']['new_never_cache_hit']=all(a['new_cache_hits']==0 for a in out['arms'].values())
out['checks']['gateway_capacity_and_wait']=out['l3_evidence']['capacities']==dict(gateway=2048,short_queue=2048,long_queue=2048,max_wait_ms=120000)
out['checks']['native_l3_exercised']=len(hits)>0 and all(x['task_launches_in_c1024_l3_measurement_interval']>0 for x in native_tasks.values()) and any('/points/query' in k and v>0 for k,v in deltas.items())
dmap={(x['worker_index'],x['worker_seq']):x for x in all_rows['baseline']}
omap={(x['worker_index'],x['worker_seq']):x for x in all_rows['l3']}
common=set(dmap)&set(omap)
out['paired_common_requests']=len(common)
out['checks']['paired_common_body_hashes']=all(dmap[k]['body_sha256']==omap[k]['body_sha256'] for k in common)
out['failure_diagnosis']={}
for arm in ['baseline','l3']:
    p=ROOT/'batches'/('c1024-'+arm)
    rows=all_rows[arm]
    failures=[x for x in rows if x['success']!='true']
    final=load(p/'sampler-final.json')
    start_ns=final['profile_start_epoch_ms']*1000000
    end_ns=start_ns+int(final['finalized_elapsed_ms']*1000000)
    closed=load(p/'native'/'closed.json')
    mock_exit=[x for x in closed['process_exits'] if x['name']=='mock'][0]
    pid=mock_exit['pid']
    pe=[x for x in events if x.get('pid')==pid]
    mid_stops=[x for x in pe if x['event']=='PROCESS_STOPPED' and start_ns<=x['unix_ns']<=end_ns]
    resources=[json.loads(x) for x in (p/'resources.jsonl').read_text(encoding='utf-8').splitlines()]
    process_seen=[any(q['pid']==pid for q in x['processes']) for x in resources]
    logs=(p/'native'/'mock.stderr.log').read_text(encoding='utf-8',errors='replace').splitlines()
    failure_ids={x['request_id'] for x in failures}
    log_ids=set()
    for line in logs:
        if '{' in line:
            try:
                event=json.loads(line[line.index('{'):])
                if event.get('request_id'): log_ids.add(event['request_id'])
            except json.JSONDecodeError: pass
    out['failure_diagnosis'][arm]=dict(failure_count=len(failures),failure_http_statuses=dict(collections.Counter(x['http_status'] or 'NO_HTTP_STATUS' for x in failures)),failure_sequences=dict(collections.Counter(x['worker_seq'] for x in failures)),error_codes=dict(collections.Counter(x['error_code'] for x in failures)),error_details=dict(collections.Counter(x['error_detail'] for x in failures)),start_elapsed_ms_range=[min(float(x['start_elapsed_ms']) for x in failures),max(float(x['start_elapsed_ms']) for x in failures)] if failures else None,terminal_elapsed_ms_range=[min(float(x['terminal_elapsed_ms']) for x in failures),max(float(x['terminal_elapsed_ms']) for x in failures)] if failures else None,mock_process_lifecycle=pe,mock_pid_seen_in_all_resource_samples=all(process_seen),mock_process_resource_sample_count=len(process_seen),mock_stopped_during_measurement_or_drain=bool(mid_stops),mock_stop_after_final=mock_exit['unix_ns']>end_ns,mock_forced_stop=mock_exit['forced'],mock_exit_code=mock_exit['exit_code'],failed_request_ids_recorded_in_mock_stage_log=sorted(failure_ids & log_ids),native_log_sha256=sha(p/'native'/'mock.stderr.log'),interpretation='Observed connection refusal concentrated in the initial seconds without HTTP response. Baseline failures are seq1; O failures include seq1 through seq13, as reported explicitly in failure_sequences. No recorded Mock exit/restart during measurement; configured application inflight rejection was not observed. Initial connection-burst/transport pressure is a hypothesis only; sealed evidence does not establish listener backlog exhaustion, OS socket limits, or the exact network failure point. No retries, packet tracing, service changes or system changes performed.')
for arm,detail in out['failure_diagnosis'].items():
    p=ROOT/'batches'/('c1024-'+arm)
    detail['failure_start_half_second_buckets']=dict(collections.Counter(str(int(float(x['start_elapsed_ms'])//500)*0.5)+'-'+str((int(float(x['start_elapsed_ms'])//500)+1)*0.5)+'s' for x in all_rows[arm] if x['success']!='true'))
    detail['client_connect_endpoint']=load(p/'sampler-start.json')['endpoint']
    final=load(p/'sampler-final.json')
    end_ns=final['profile_start_epoch_ms']*1000000+int(final['finalized_elapsed_ms']*1000000)
    closed=load(p/'native'/'closed.json')
    detail['all_owned_arm_server_lifecycle']=[dict(name=q['name'],pid=q['pid'],events=[e for e in events if e.get('pid')==q['pid']],closed_after_final=q['unix_ns']>end_ns,forced=q['forced'],exit_code=q['exit_code']) for q in closed['process_exits']]
    detail['interpretation'] += ' In the O arm, the client endpoint is the Gateway, so a JMeter connect error is not evidence of a Gateway-to-Mock connection failure.'
out['capacity_verdict']={arm:('ALL_SUCCESS' if a['counts']['failed']==0 else 'CAPACITY_FAILURE_WITH_COMPLETE_DENOMINATOR') for arm,a in out['arms'].items()}
out['capacity_scope']='End-to-end benchmark arm did not achieve all-request success. Connection failures do not prove Mock application inflight rejection, gateway queue timeout, or the exact failing transport component.'
out['verification_meaning']='verified confirms implemented offline consistency checks only; does not imply capacity success, formal qualification, or proven connection-refusal root cause'
out['verified']=all(out['checks'].values()) and all(all(a['checks'].values()) for a in out['arms'].values())
(ROOT/'audit'/'audit-c1024.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'verified':out['verified'],'checks':out['checks'],'arms':{k:v['counts'] for k,v in out['arms'].items()},'l3_evidence':out['l3_evidence']},ensure_ascii=False))
