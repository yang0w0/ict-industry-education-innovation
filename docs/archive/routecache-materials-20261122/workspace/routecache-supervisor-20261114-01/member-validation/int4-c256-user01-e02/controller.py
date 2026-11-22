"""One explicit user C256 D/G/G/D batch, unchanged90002+B and simulator."""
import copy,hashlib,json,os,shutil,socket,sys,time,traceback
from pathlib import Path
import base as c
import audit as a
import capacity
import readiness
T=Path(__file__).resolve().parent;M=T.parent;TEAM=M.parent;OLD=M/'int4-b-dg-round04'
RUNTIME=TEAM/'r-c256-e02'
def save(n,x):a.save(n,x)
def inputs():return ([json.loads(l) for l in (c.AS/'inputs/inputs.jsonl').read_text('utf-8').splitlines()],[json.loads(l) for l in (c.AS/'inputs/labels.jsonl').read_text('utf-8').splitlines()])
def prepare():
    request=c.read(TEAM/'c256-E02-user-ticket.json');assert request['request_id']=='c256-user-01a1d907-E02' and request['client_C']==256 and request['order']==['D1','G1','G2','D2']
    assert request['state']=='AUTHORIZED_NEW_E_ONLY_CONTINUATION' and request['wall_cap_seconds_after_preflight']==900 and request['dispatch_seconds']==60 and request['grace_seconds']==120
    assert request['runtime_root']==str(RUNTIME) and request['artifact_root']==str(T) and c.read(RUNTIME/'OWNER.json')['request_id']==request['request_id']
    prior=c.read(OLD/'intake.json')
    for p,d in prior['pins'].items():assert c.sha(p)==d,p
    assert c.sha(T/'B.json')==prior['B_sha256']=='d18596d659e68bd9b18796fca57f0989fd8b177393f2dc8872297f2678c86c9e'
    cfg=c.read(T/'B.json');assert cfg['cache']['read_only'] is False and cfg['cache']['l3']['query_memo']==dict(enabled=False) and cfg['cache']['l3']['sync_budget_ms']==1000 and cfg['routing']['log_decisions'] is False
    assert not cfg.get('metrics',{}).get('latency_phases',{}).get('enabled',False)
    profile=c.read(c.NATIVE/'profiles/qwen38-27b-2xa100-int4.json');p=copy.deepcopy(profile)
    for i,r in enumerate(p['replicas']):r['listen']=f'127.0.0.1:{c.PORTS[i]}'
    assert p==c.read(T/'profile/qwen38-27b-2xa100-int4.json') and c.sha(T/'profile/qwen38-27b-2xa100-int4.json')==prior['runtime_profile_sha256']
    assert [r['max_sequences'] for r in p['replicas']]==[32]*4,'Mock capacity must not change'
    xx,yy=inputs();assert len(xx)==len(yy)==65536;dig=hashlib.sha256()
    for x in xx:
        q=x['payload'];assert q['max_tokens']==128 and 'mock_input_units' not in q
        assert c.diff(q,c.model_payload(q,'D'))==[dict(pointer='/model',before='test-retrieval-opt',after=c.MODEL)]
        dig.update(c.canon({k:v for k,v in q.items() if k!='model'})+b'\n')
    assert dig.hexdigest()==prior['nonmodel_ordered_payload_sha256']
    free=[]
    for port in c.PORTS:
        with socket.socket() as s:s.bind(('127.0.0.1',port));free.append(port)
    assert shutil.disk_usage(RUNTIME).free>=3457567802+512*2**20 and shutil.disk_usage(T).free>512*2**20
    for name in ('D1','G1','G2','D2'):assert not (T/name).exists() and not (RUNTIME/name).exists()
    save('intake.json',dict(request_id=request['request_id'],request_sha256=c.sha(TEAM/'c256-E02-user-ticket.json'),pins=prior['pins'],B_sha256=c.sha(T/'B.json'),runtime_profile_sha256=c.sha(T/'profile/qwen38-27b-2xa100-int4.json'),nonmodel_ordered_payload_sha256=dig.hexdigest(),controller_delta=c.read(T/'adapter-delta.json'),script_sha256={n:c.sha(T/n) for n in ('base.py','helper.py','controller.py','audit.py','capacity.py')},ports_free=free,C=256,dispatch_seconds=60,grace_seconds=120,primes_excluded=4,order=request['order'],runtime_root=str(RUNTIME),immutable_original_source_bank=str(c.h.OLD/'banks/initial'),fresh_ordinary_no_hardlink_G_banks=2,Mock_per_replica_max_sequences=[32]*4,body_units=128,loggingOFF=True,MemoOFF=True,writeON=True,real_GPU='NOT_RUN',formal_pairs=0,C32_contract_unchanged=True,historical_C32_reference=dict(path=str(OLD/'round04-result.json'),sha256=c.sha(OLD/'round04-result.json'),comparison='cross-batch reference only; storage/observer/runtime conditions differ')))
    return cfg,xx,yy
original_setup=c.setup;original_close=c.close;active_monitors={}
def setup_monitored(name,cfg,cache):
    phase=original_setup(name,cfg,cache);active_monitors[str(phase['a'])]=capacity.Monitor(phase['a']);return phase
def close_monitored(phase,state):
    monitor=active_monitors.pop(str(phase['a']),None)
    if monitor is not None:monitor.close()
    return original_close(phase,state)
def seal(result):
    result['capacities']={}
    for name in result['attempted_arms']:
        root=T/name/name[0]
        if root.exists():result['capacities'][name]=capacity.analyze(root)
    result['diagnoses']=[a.diagnosis(p) for p in result['pairs']]
    result['totals']=dict(business_requests=sum(s['n'] for s in result['arms']),correct_GT_replays=sum(s['replay_n'] for s in result['arms']),completed_audited_arms=[s['arm'] for s in result['arms']],all_attempted_arms=result['attempted_arms'],raw_failed_requests_never_removed=True)
    free=[]
    for port in c.PORTS:
        try:
            with socket.socket() as s:s.bind(('127.0.0.1',port));free.append(port)
        except OSError:pass
    save('window-return.json',dict(request_id=result['request_id'],all_ports_free=free==c.PORTS,ports_free=free,elapsed_seconds=result['elapsed_seconds'],within_900s=result['within_900s'],attempted=result['attempted_arms'],not_run=[n for n in ('D1','G1','G2','D2') if n not in result['attempted_arms']],monitors_joined=not active_monitors,no_retry=True))
    save('c256-result.json',result)
    manifest={str(p.relative_to(T)):c.sha(p) for p in T.rglob('*') if p.is_file() and p.name!='artifact-manifest.json' and '__pycache__' not in p.parts}
    save('artifact-manifest.json',dict(sha256=manifest,bank_on_C='Each bank initial full SHA map+nlink1 receipt and post-close changes hashes in E arm artifacts'))
    request=c.read(TEAM/'c256-E02-user-ticket.json');request.update(execution_state='CLOSED_'+result['status'],result=str(T/'c256-result.json'),result_sha256=c.sha(T/'c256-result.json'),all_ports_free=free==c.PORTS);(TEAM/'c256-E02-user-ticket.json').write_text(json.dumps(request,ensure_ascii=False,indent=2),encoding='utf-8')
    main=c.read(TEAM/'c256-user-request.json');main['continuation']=dict(request_id=result['request_id'],ticket='c256-E02-user-ticket.json',execution_state='CLOSED_'+result['status'],result=str(T/'c256-result.json'),result_sha256=c.sha(T/'c256-result.json'),all_ports_free=free==c.PORTS);(TEAM/'c256-user-request.json').write_text(json.dumps(main,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(dict(status=result['status'],pairs=result['pairs'],capacities={n:dict(client_peak=v['client_peak_inflight'],samples=v['backend_status_samples_in_client_window']) for n,v in result['capacities'].items()},elapsed=result['elapsed_seconds'],error=result.get('error'))),flush=True)
def run():
    result=dict(request_id='c256-user-01a1d907-E02',status='FAILED_RETAINED',arms=[],attempted_arms=[],pairs=[],C=256,real_GPU='NOT_RUN',formal_pairs=0,exact_final_store_count='UNKNOWN',limitations=['Same fixed simulated2GPU/four endpoints, no physical GPU/model weights','C256 engineering only; formalC32 contract unchanged; historicalC32 cross-batch only','New approved common E-only runtime; no ACL/junction/security change','1Hz sequential capacity observer, overhead unqualified; not true GPU capacity validation'])
    started=time.monotonic();c.END=started+900
    try:
        assert not (T/'c256-result.json').exists(),'single user batch only'
        cfg,xx,yy=prepare();result['preflight']=readiness.run(T,RUNTIME)
        started=time.monotonic();c.END=started+900
        c.setup=setup_monitored;c.close=close_monitored
        with (T/'check-config.log').open('xb') as f:
            argv=[str(c.AS/'bin/gateway.exe'),'-config',str(T/'B.json'),'-check-config'];job=c.Owned(argv,T,dict(os.environ,GOMAXPROCS='2'),f)
            try:code=job.wait(15)
            finally:closed=job.close()
        save('check-config.json',dict(argv=argv,exit_code=code,closure=closed));assert code==0 and not closed['forced'] and closed['job_after']['active_processes']==0
        request=c.read(TEAM/'c256-E02-user-ticket.json');request['execution_state']='RUNNING_SINGLE_C256_E02_BATCH';(TEAM/'c256-E02-user-ticket.json').write_text(json.dumps(request,ensure_ascii=False,indent=2),encoding='utf-8')
        for name in ('D1','G1','G2','D2'):
            result['attempted_arms'].append(name);root=T/name;root.mkdir();shutil.copytree(T/'profile',root/'profile')
            for script in ('sample_resources.py','mock_judge.py'):shutil.copy2(T/script,root/script)
            c.R=root;c.RUNTIME_ROOT=RUNTIME/name;print(name+' C256 START',flush=True)
            report=c.arm(name[0],cfg,xx,yy);report.update(arm=name,variant=name[0]);save(name+'/summary.json',report);checked=a.arm(name,xx,yy);result['arms'].append(checked)
            cap=capacity.analyze(root/name[0]);assert cap['backend_status_errors']==0,'capacity/status resource failure'
            if name=='G1':result['pairs'].append(a.pair(result['arms'][0],result['arms'][1]))
            if name=='D2':result['pairs'].append(a.pair(result['arms'][3],result['arms'][2]))
            save('progress.json',result)
            ticket=c.read(TEAM/'c256-E02-user-ticket.json');ticket['last_completed_arm']=name;ticket['progress_path']=str(T/'progress.json');(TEAM/'c256-E02-user-ticket.json').write_text(json.dumps(ticket,ensure_ascii=False,indent=2),encoding='utf-8')
            print(name+' CLOSED_AUDITED '+json.dumps(dict(n=checked['n'],client_peak=cap['client_peak_inflight'],p99=checked['TTFT_ms']['p99'])),flush=True)
        result['status']='COMPLETE_C256_40_30_AND_GUARDRAILS_PASS' if all(p['passed'] for p in result['pairs']) else 'COMPLETE_C256_TARGET_OR_GUARDRAIL_GAP'
    except BaseException:result['error']=traceback.format_exc();print(result['error'],flush=True)
    finally:
        result['elapsed_seconds']=time.monotonic()-started;result['within_900s']=result['elapsed_seconds']<=900;seal(result)
    return int(bool(result.get('error')))
def recompute():
    result=c.read(T/'c256-result.json');xx,yy=inputs()
    for s in result['arms']:assert a.arm(s['arm'],xx,yy)==s
    result['offline_recompute']='PASS_FULL_RAW_OF_COMPLETED_ARMS_AND_ALL_ATTEMPTED_CLIENT_INTERVALS';seal(result)
if __name__=='__main__':
    if sys.argv[1:]==['prepare']:prepare();print('prepared without native load')
    elif sys.argv[1:]==['run']:raise SystemExit(run())
    else:assert sys.argv[1:]==['recompute'];recompute()
