"""One direct standalone estimated-M13 smoke; exactly6 POST attempts."""
import hashlib,http.client,json,os,shutil,socket,subprocess,sys,time,traceback
from pathlib import Path
from owned_native import Owned
import wire_capture
R=Path(__file__).resolve().parent;TEAM=R.parent.parent
def read(p):return json.loads(Path(p).read_text('utf-8-sig'))
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def save(name,o):
    p=R/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(o,ensure_ascii=False,indent=2),encoding='utf-8')
window=read(R/'window-start.json');END=window['deadline_monotonic'];ports=[50301,50302,50303,50304]
native=read(R/'native-result.json');cases=[];probes=[];owned=None;log=None;error=None;closure=None;profile=None
def budget():
    if time.monotonic()>END-45:raise TimeoutError('window cleanup reserve')
def get(port,path):
    budget();c=http.client.HTTPConnection('127.0.0.1',port,timeout=2)
    try:
        began=time.perf_counter_ns();c.request('GET',path);r=c.getresponse();raw=r.read(1048577);assert len(raw)<=1048576
        row=dict(port=port,path=path,http_status=r.status,body=raw.decode('utf-8'),start_perf_ns=began,end_perf_ns=time.perf_counter_ns());probes.append(row)
        assert r.status==200,row
        return row['body'] if path=='/metrics' else json.loads(raw)
    finally:c.close()
def snapshots(label):
    out=[get(p,'/admin/status') for p in ports];save('snapshots/'+label+'.json',out)
    for i,s in enumerate(out):
        rep=profile['replicas'][i]
        assert s['replica_id']==s['node_id']==rep['id'] and s['gpu_id']==rep['gpu_id'] and s['model']==profile['model']['id'] and s['calibration_status']=='estimated'
        assert s['inflight']==s['running']+s['waiting']
        assert s['cache_used_bytes']==s['kv_used_bytes']+s['recurrent_used_bytes']
        assert s['kv_used_bytes']==s['context_units']*rep['kv_bytes_per_token']
        assert s['recurrent_used_bytes']==s['running']*rep['recurrent_bytes_per_sequence']
        assert 0<=s['cache_used_bytes']<=s['cache_budget_bytes']==rep['cache_bytes']
        assert s['dropped_stage_logs']==0
    return out
def idle(s):return all(s[k]==0 for k in ('running','waiting','inflight','cache_used_bytes','kv_used_bytes','recurrent_used_bytes','context_units','pending_output_units'))
def capture(i,cancel=False):
    budget();rid=f'int4-cancel-mock-{i+1}' if cancel else f'int4-functional-mock-{i+1}'
    output=R/'raw'/(rid+'.json');request=R/'requests'/('cancel.json' if cancel else 'positive.json')
    argv=[str(R/'wire_capture.py'),'--url',f'http://127.0.0.1:{ports[i]}/v1/chat/completions','--request',str(request),'--id',rid,'--output',str(output)]
    argv+=['--cancel-after-first-content'] if cancel else ['--expected-output-units','8']
    old=sys.argv;sys.argv=argv
    def active():
        status=snapshots('cancel-active');assert status[i]['running']>0 and status[i]['cache_used_bytes']>0,'active cancel not exercised'
    try:code=wire_capture.main(active if cancel else None)
    finally:sys.argv=old
    raw=read(output);h={k.lower():v for k,v in raw['headers'].items()}
    row=dict(case=rid,argv=argv,exit_code=code,raw=str(output),raw_sha256=sha(output),expected_intentional_cancel=cancel);cases.append(row);save('case-progress.json',cases)
    assert code==0,raw
    assert h['x-request-id']==rid and h['x-mock-node']==f'mock-{i+1}' and h['x-mock-calibration-status']=='estimated'
    contents=[];roles=finish=done=usage_events=0
    for packet in raw['packets']:
        line=packet['line']
        if not line.startswith('data:'):continue
        value=line[5:].strip()
        if value=='[DONE]':done+=1;continue
        b=json.loads(value);assert b['model']==profile['model']['id'] and b['id']==f'chatcmpl-mock-mock-{i+1}-{rid}'
        assert b['mock_simulation']==dict(calibration_status='estimated',output_unit='mock_output_work_unit',input_basis='explicit mock_input_units; not tokenizer tokens')
        if 'usage' in b:usage_events+=1
        for choice in b['choices']:
            delta=choice.get('delta') or {}
            if 'role' in delta:assert delta['role']=='assistant';roles+=1
            if 'content' in delta:contents.append(delta['content']);assert delta['content']=='x'
            if choice.get('finish_reason') is not None:assert choice['finish_reason']=='stop';finish+=1
    assert roles==1 and raw['response_model']==profile['model']['id'] and raw['TTFT_ms']>0
    if cancel:assert len(contents)==1 and finish==done==usage_events==0
    else:
        assert len(contents)==8 and raw['answer']=='x'*8 and finish==done==usage_events==1
        assert raw['usage']==dict(prompt_tokens=256,completion_tokens=8,total_tokens=264)
        assert raw['first_content_perf_ns']>raw['headers_perf_ns']
    row['strict_wire_checks_pass']=True;save('case-progress.json',cases)
try:
    assert native['status']=='BUILD_PACKAGE_TEST_CHECK_PLAN_PASS' and native['source_sha_match']
    assert native['plan']['serve_ready'] is True and native['plan']['missing']==[] and native['check']['serve_ready'] is True
    assert END-time.monotonic()>60,'no room for bounded direct smoke'
    review_path=TEAM/'member-cache/realism-int4-review.json';oracle_path=TEAM/'member-cache/realism-int4-wire-oracles.json'
    review=read(review_path);oracles=read(oracle_path)
    assert oracles['state']=='READY_FOR_STANDALONE_ESTIMATED_HTTP_SMOKE_STATIC_ORACLES'
    assert oracles['profile_binding']['sha256']==native['profile_sha256']
    assert sha(R/'bin/shared-gpu.exe')==native['binary_sha256']
    assert not (R/'runtime-profile').exists(),'one smoke only'
    shutil.copytree(R/'profiles',R/'runtime-profile');profile=read(R/'runtime-profile/qwen38-27b-2xa100-int4.json');original=read(R/'profiles/qwen38-27b-2xa100-int4.json')
    changes=[]
    for i,p in enumerate(ports):
        with socket.socket() as s:s.bind(('127.0.0.1',p))
        before=profile['replicas'][i]['listen'];profile['replicas'][i]['listen']=f'127.0.0.1:{p}'
        changes.append(dict(pointer=f'/replicas/{i}/listen',before=before,after=profile['replicas'][i]['listen']))
    check=json.loads(json.dumps(profile))
    for i,r in enumerate(original['replicas']):check['replicas'][i]['listen']=r['listen']
    assert check==original
    runtime=R/'runtime-profile/qwen38-27b-2xa100-int4.json';save(runtime,profile)
    for e in profile['evidence']:assert sha(runtime.parent/e['path'])==e['sha256']
    env={k:v for k,v in os.environ.items() if not k.upper().startswith(('MAAS_GATEWAY_','QDRANT__','LLAMA_ARG_'))}
    env.update(GOMAXPROCS='2',TEMP=str(R/'runtime/temp'),TMP=str(R/'runtime/temp'))
    commands=dict(check_runtime=[str(R/'bin/shared-gpu.exe'),'-profile',str(runtime),'-mode','check','-allow-estimated'],serve=[str(R/'bin/shared-gpu.exe'),'-profile',str(runtime),'-mode','serve','-allow-estimated'])
    save('smoke-plan.json',dict(scope='standalone simulator functional only',original_profile_sha256=sha(R/'profiles/qwen38-27b-2xa100-int4.json'),runtime_profile_sha256=sha(runtime),changes=changes,
        binary_sha256=sha(R/'bin/shared-gpu.exe'),review_sha256=sha(review_path),oracles_sha256=sha(oracle_path),commands=commands,
        total_POST_attempts=6,complete_positive=4,intentional_cancel=1,expected_wrong_model_400=1,engine_submissions=5,
        note='Latest instruction requires wrong-model rejection; sixattempt smoke therefore replaces preparation-only optional recovery request with negative model request; no extra load',
        cache_reuse_correctness='NOT_APPLICABLE_NO_GATEWAY_OR_CACHE',no_P99_throughput_or_realGPU_claim=True))
    with (R/'logs/runtime-check.log').open('xb') as f:
        chk=Owned(commands['check_runtime'],R,env,f)
        try:code=chk.wait(15)
        finally:chkclose=chk.close()
    save('runtime-check.json',dict(argv=commands['check_runtime'],exit_code=code,closure=chkclose))
    assert code==0 and not chkclose['forced'] and read(R/'logs/runtime-check.log')['serve_ready'] is True
    log=(R/'logs/shared-gpu-service.log').open('xb');owned=Owned(commands['serve'],R,env,log,console=True)
    save('service-process.json',dict(argv=commands['serve'],pid=owned.p.pid,creation_filetime=owned.creation_filetime,limits=owned.limits,environment_sha256=hashlib.sha256(json.dumps(env,sort_keys=True).encode()).hexdigest()))
    deadline=min(time.monotonic()+15,END-45)
    while True:
        assert owned.p.poll() is None,'service exited early'
        try:
            for i,p in enumerate(ports):
                value=get(p,'/health');assert value==dict(status='ok',replica_id=f'mock-{i+1}',calibration_status='estimated',simulated=True)
            break
        except OSError:
            if time.monotonic()>deadline:raise
            time.sleep(.05)
    initial=snapshots('initial');assert all(idle(s) for s in initial) and all(s['completed']==s['cancelled']==s['failed']==0 for s in initial)
    for i,p in enumerate(ports):
        metrics=get(p,'/metrics');assert 'model_name='+json.dumps(profile['model']['id']) in metrics and 'mock_calibration_info{status="estimated"} 1' in metrics
        assert 'mock_shared_gpu_busy_ratio{gpu_id='+json.dumps(profile['replicas'][i]['gpu_id'])+'}' in metrics
    for i in range(4):capture(i)
    after_positive=snapshots('post-positive');assert all(idle(s) and s['completed']==1 and s['failed']==s['cancelled']==0 for s in after_positive)
    budget();c=http.client.HTTPConnection('127.0.0.1',ports[0],timeout=3)
    wrong={**read(R/'requests/positive.json'),'model':'invalid-owned-model'}
    try:
        c.request('POST','/v1/chat/completions',json.dumps(wrong),{'Content-Type':'application/json','X-Request-ID':'int4-wrong-model'});response=c.getresponse();body=response.read().decode();status=response.status
    finally:c.close()
    save('raw/wrong-model.json',dict(request=wrong,http_status=status,body=body));cases.append(dict(case='wrong-model',http_status=status,expected_negative=True))
    b=json.loads(body);assert status==400 and b['error']['type']=='mock_error' and b['mock_simulation']['calibration_status']=='estimated' and '[DONE]' not in body
    before_cancel=snapshots('pre-cancel');assert [(s['completed'],s['failed'],s['cancelled']) for s in before_cancel]==[(s['completed'],s['failed'],s['cancelled']) for s in after_positive]
    capture(0,True)
    deadline=min(time.monotonic()+10,END-40);observed=[]
    while True:
        current=snapshots('cancel-release-latest');observed.append(current)
        if all(idle(s) for s in current) and current[0]['cancelled']==1:break
        if time.monotonic()>deadline:raise TimeoutError('cancel/resource release not proven')
        time.sleep(.05)
    save('cancel-release-observations.json',observed)
    final=snapshots('final');assert all(idle(s) and s['completed']==1 and s['failed']==0 for s in final)
    assert [s['cancelled'] for s in final]==[1,0,0,0]
    for p in ports:get(p,'/metrics')
except BaseException:error=traceback.format_exc()
finally:
    if owned is not None:
        try:
            from console_control_v5 import interrupt_owned_console
            signal=interrupt_owned_console(owned.p.pid) if owned.p.poll() is None else None
            owned.wait(min(30,max(1,END-time.monotonic())));closure=owned.close();closure['console_signal_helper_exit']=signal
            if closure['forced'] or closure['exit_code']!=0 or closure['job_after']['active_processes']!=0:raise RuntimeError(('shutdown',closure))
        except BaseException:
            error=(error or '')+traceback.format_exc()
            if owned.job is not None:
                try:closure=owned.close()
                except BaseException:error+=traceback.format_exc()
    if log is not None:log.close()
    free=[]
    for p in ports:
        try:
            with socket.socket() as s:s.bind(('127.0.0.1',p));free.append(p)
        except OSError:pass
    save('probes.json',probes);save('service-closure.json',closure)
    if free!=ports:error=(error or '')+'ports not released'
    stages=[]
    if (R/'logs/shared-gpu-service.log').exists():
        for i,line in enumerate((R/'logs/shared-gpu-service.log').read_text('utf-8',errors='replace').splitlines(),1):
            pos=line.find('{')
            if pos<0:continue
            try:row=json.loads(line[pos:])
            except ValueError:continue
            if row.get('event')=='mock_request_stages':row['log_line']=i;stages.append(row)
    if not error:
        expected={f'int4-functional-mock-{i+1}' for i in range(4)}|{'int4-cancel-mock-1'}
        if len(stages)!=5 or {s['request_id'] for s in stages}!=expected:error='stage identity completeness mismatch'
        for s in stages:
            i=int(s['backend_id'].split('-')[-1])-1
            if s.get('gpu_id')!=profile['replicas'][i]['gpu_id'] or s.get('calibration_status')!='estimated':error='stage GPU/calibration mismatch'
            if s['request_id'].startswith('int4-functional') and (s['status']!='completed' or s['output_work_units']!=8):error='successful stage units/status mismatch'
            if s['request_id'].startswith('int4-cancel') and (s['status']!='cancelled_or_incomplete' or not 0<s['output_work_units']<128):error='cancel stage not exercised'
    result=dict(status='PASS_STANDALONE_ESTIMATED_FUNCTIONAL_ONLY' if not error else 'FAILED_RETAINED',error=error,native_stage=native,
        smoke_cases=cases,stage_events=stages,ports_free=free,all_ports_free=free==ports,service_closure=closure,elapsed_window_seconds=time.monotonic()-window['start_monotonic'],
        denominators=dict(total_HTTP_POST_attempts=len(cases),expected_complete_streams=4,expected_wrong_model_400=1,intentional_cancel=1,engine_submissions_expected=5),
        calibration='estimated',real_model_weights_executed=False,real_GPU_used=False,hardware_user_confirmed=False,
        cache_reuse_correctness='NOT_APPLICABLE_NO_GATEWAY_OR_CACHE',old_bank_GT_DG_used=False,old_probe03='NOT_RUN',
        limitations=['Representative Qwen3.8 version and2xA10080GB/twoTP1replicas perGPU remain explicit assumptions; onlyINT4 user-confirmed',
            'Functionality/units/resource accounting proven only for the estimated simulator; not real Qwen/A100 latency/throughput/capacity or calibrated performance',
            'Package tests include synthetic-test-only clocks; separate real socket smoke uses frozen estimated cells',
            'No gateway/semantic-cache integration, performance comparison, profile retuning, weights download or paid resource'])
    save('result.json',result)
    print(json.dumps(dict(status=result['status'],error=error,cases=len(cases),stage_events=len(stages),ports_free=result['all_ports_free'],elapsed_seconds=result['elapsed_window_seconds']),ensure_ascii=False))
if error:raise SystemExit(1)
