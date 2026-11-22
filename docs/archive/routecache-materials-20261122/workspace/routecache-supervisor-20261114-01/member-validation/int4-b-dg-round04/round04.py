"""One authorized D/G/G/D batch using byte-identical validated native controller."""
import copy,hashlib,json,os,shutil,socket,sys,time,traceback
from pathlib import Path
import base as c
import audit as a
T=Path(__file__).resolve().parent;M=T.parent;TEAM=M.parent;OLD=M/'int4-gpuweight-trial03'
def save(n,x):a.save(n,x)
def inputs():
    return ([json.loads(l) for l in (c.AS/'inputs/inputs.jsonl').read_text('utf-8').splitlines()],[json.loads(l) for l in (c.AS/'inputs/labels.jsonl').read_text('utf-8').splitlines()])
def prepare():
    decision=c.read(TEAM/'int4-b-dg-round04-decision.json');assert decision['order']==['D1','G1','G2','D2'] and decision['wall_cap_seconds']==900
    for rel,d in decision['bindings'].items():assert c.sha(TEAM/rel)==d,rel
    prior=c.read(OLD/'intake.json')
    for p,d in prior['pins'].items():assert c.sha(p)==d,p
    b=TEAM/'member-routing/int4-gpuweight-v1/B-candidate-medium-gpu0.json';assert c.sha(b)==decision['B_sha256']=='d18596d659e68bd9b18796fca57f0989fd8b177393f2dc8872297f2678c86c9e'
    if not (T/'B.json').exists():shutil.copy2(b,T/'B.json')
    assert c.sha(T/'B.json')==decision['B_sha256'];cfg=c.read(T/'B.json')
    assert cfg['routing']['output_pools']['weights']['medium']['gpu']==0 and cfg['routing']['ttft_normalize_ms']==3000 and cfg['routing']['log_decisions'] is False
    assert cfg['cache']['read_only'] is False and cfg['cache']['l3']['sync_budget_ms']==1000 and cfg['cache']['l3']['query_memo']==dict(enabled=False)
    scripts={n:c.sha(T/n) for n in ('base.py','helper.py','owned_native.py','console_control_v5.py','mock_judge.py','sample_resources.py')}
    for n,d in scripts.items():assert c.sha(OLD/n)==d,n
    original=c.read(c.NATIVE/'profiles/qwen38-27b-2xa100-int4.json');profile=c.read(T/'profile/qwen38-27b-2xa100-int4.json');expected=copy.deepcopy(original)
    for i,x in enumerate(expected['replicas']):x['listen']=f'127.0.0.1:{c.PORTS[i]}'
    assert profile==expected and c.sha(T/'profile/qwen38-27b-2xa100-int4.json')==prior['runtime_profile_sha256']
    xx,yy=inputs();assert len(xx)==len(yy)==65536;digest=hashlib.sha256()
    for x in xx:
        p=x['payload'];assert p['model']=='test-retrieval-opt' and p['max_tokens']==128 and 'mock_input_units' not in p
        direct=c.model_payload(p,'D');assert c.diff(p,direct)==[dict(pointer='/model',before='test-retrieval-opt',after=c.MODEL)]
        digest.update(c.canon({k:v for k,v in p.items() if k!='model'})+b'\n')
    assert digest.hexdigest()==prior['nonmodel_ordered_payload_sha256']
    free=[]
    for port in c.PORTS:
        with socket.socket() as s:s.bind(('127.0.0.1',port));free.append(port)
    assert shutil.disk_usage(T).free>5_000_000_000,'not enough space for two fresh ordinary G banks plus evidence'
    intake=dict(status='PREPARED_NO_NEW_NATIVE_LOAD_YET',decision_sha256=c.sha(TEAM/'int4-b-dg-round04-decision.json'),bindings=decision['bindings'],pins=prior['pins'],B_sha256=c.sha(T/'B.json'),controller_support_sha256=scripts,controller_reused_byte_identically=True,runtime_profile_sha256=c.sha(T/'profile/qwen38-27b-2xa100-int4.json'),profile_rebinding=c.diff(original,profile),nonmodel_ordered_payload_sha256=digest.hexdigest(),D_model_only_change=c.diff(xx[0]['payload'],c.model_payload(xx[0]['payload'],'D')),runtime_config_rebinding=[],ports_free=free,free_bytes=shutil.disk_usage(T).free,ordinary_bank_copies=2,no_extra_dedup=True,order=decision['order'],C=32,dispatch_seconds=60,grace_seconds=120,prime_n_excluded_per_arm=4,keep_all_startup_requests=True,real_GPU='NOT_RUN',formal_pairs=0,estimated=True,frozen_loggingOFF_readonlyFalse_MemoOFF=True,quality_failure_stops=True,pure_target_miss_does_not_stop_second_direction=True,wall_seconds=900,script_sha256={n:c.sha(T/n) for n in ('round04.py','audit.py')})
    save('intake.json',intake);return cfg,xx,yy
def check_config():
    argv=[str(c.AS/'bin/gateway.exe'),'-config',str(T/'B.json'),'-check-config']
    with (T/'B-check-config.log').open('xb') as f:
        job=c.Owned(argv,T,dict(os.environ,GOMAXPROCS='2'),f)
        try:code=job.wait(15)
        finally:closure=job.close()
    save('B-check-config.json',dict(argv=argv,exit_code=code,closure=closure));assert code==0 and not closure['forced'] and closure['job_after']['active_processes']==0
def seal(result):
    result['diagnoses']=[a.diagnosis(p) for p in result['pairs']]
    result['totals']=dict(business_requests=sum(s['n'] for s in result['arms']),correct_GT_replays=sum(s['replay_n'] for s in result['arms']),origin_completed=sum(s['origin_TPOT_ms']['n'] for s in result['arms']),primes_excluded=4*len(result['arms']),quality_errors=sum(s['errors']+s['wrong_reuse']+s['NEW_reuse'] for s in result['arms']))
    if result['pairs']:
        worst=max(result['pairs'],key=lambda p:p['P99_gap_percentage_points']);result['next_largest_gap']=dict(metric='all-request native TTFT P99' if worst['P99_gap_percentage_points']>=worst['TPOT_gap_percentage_points'] else 'all-request equally weighted mean TPOT',pair=dict(D=worst['D'],G=worst['G']),P99_gap_percentage_points=worst['P99_gap_percentage_points'],TPOT_gap_percentage_points=worst['TPOT_gap_percentage_points'],P99_excess_above_target_ms=worst['P99_excess_above_target_ms'],observed_tail_categories_by_pair=[dict(pair=d['pair'],counts=d['observed_categories'],over_line=d['over_line'],crossing_arithmetic=d['crossing_arithmetic']) for d in result['diagnoses']],next_action='Review largest measured over-line path using saved request/stage joins; no new factor or native trial authorized by this result')
    free=[]
    for port in c.PORTS:
        try:
            with socket.socket() as s:s.bind(('127.0.0.1',port));free.append(port)
        except OSError:pass
    save('window-return.json',dict(all_ports_free=free==c.PORTS,ports_free=free,completed_arms=[s['arm'] for s in result['arms']],not_run_arms=[n for n in ('D1','G1','G2','D2') if n not in [s['arm'] for s in result['arms']]],native_elapsed_seconds=result['elapsed_seconds'],within_900s=result['within_900s'],no_retry=True,closures=[dict(arm=s['arm'],path=str(T/s['arm']/'audit.json')) for s in result['arms']]))
    result['intake_evidence']=dict(path=str(T/'intake.json'),sha256=c.sha(T/'intake.json'));save('round04-result.json',result)
    files={str(p.relative_to(T)):c.sha(p) for p in T.rglob('*') if p.is_file() and p.name!='artifact-manifest.json' and not any(k in p.parts for k in ('qdrant','__pycache__'))}
    save('artifact-manifest.json',dict(sha256=files,bank_hashes='G bank-binding full initial map plus bank-after added/changed/deleted hashes; bank bytes excluded here'))
    print(json.dumps(dict(status=result['status'],pairs=result['pairs'],totals=result['totals'],elapsed=result['elapsed_seconds'],error=result.get('error'))),flush=True)
def run():
    result=dict(status='FAILED_RETAINED',arms=[],pairs=[],formal_pairs=0,real_GPU='NOT_RUN',calibration='estimated',exact_final_store_count='UNKNOWN',limitations=['Synthetic timing cells, no weights or physical GPU execution','GT checks cache replay only; origin synthetic x is not semantic quality','Four logical endpoints/two simulated shared budgets; original two-physical-process formal contract NOT_RUN','Point-count deltas are reported independently of preclose stores; exact final store counters UNKNOWN'])
    started=time.monotonic();c.END=started+900
    try:
        assert not (T/'progress.json').exists(),'single use; no retries'
        cfg,xx,yy=prepare();check_config()
        for name in ('D1','G1','G2','D2'):
            root=T/name;root.mkdir();shutil.copytree(T/'profile',root/'profile')
            for script in ('sample_resources.py','mock_judge.py'):shutil.copy2(T/script,root/script)
            c.R=root;print(name+' START',flush=True);r=c.arm(name[0],cfg,xx,yy);r.update(arm=name,variant=name[0]);save(name+'/summary.json',r)
            r=a.arm(name,xx,yy);result['arms'].append(r)
            if name=='G1':result['pairs'].append(a.pair(result['arms'][0],result['arms'][1]))
            if name=='D2':result['pairs'].append(a.pair(result['arms'][3],result['arms'][2]))
            save('progress.json',result);print(name+' CLOSED_AUDITED '+json.dumps(dict(n=r['n'],p99=r['TTFT_ms']['p99'])),flush=True)
        result['status']='COMPLETE_ENGINEERING_TARGETS_PASS' if all(p['passed'] for p in result['pairs']) else 'COMPLETE_ENGINEERING_TARGET_OR_GUARDRAIL_GAP'
    except BaseException:result['error']=traceback.format_exc();print(result['error'],flush=True)
    finally:
        result['elapsed_seconds']=time.monotonic()-started;result['within_900s']=result['elapsed_seconds']<=900
        if not result['within_900s']:result['status']='FAILED_WALL_BUDGET'
        seal(result)
    return int(bool(result.get('error')))
def recompute():
    result=c.read(T/'round04-result.json');xx,yy=inputs();reported=result['arms'];arms=[a.arm(r['arm'],xx,yy) for r in reported]
    for before,after in zip(reported,arms):assert before==after
    pairs=[]
    if len(arms)>=2:pairs.append(a.pair(arms[0],arms[1]))
    if len(arms)==4:pairs.append(a.pair(arms[3],arms[2]))
    assert pairs==result['pairs'];result['offline_recompute']='PASS_FULL_RAW';seal(result)
if __name__=='__main__':
    if sys.argv[1:]==['prepare']:prepare();print('PREPARED; no new native services started')
    elif sys.argv[1:]==['run']:raise SystemExit(run())
    else:assert sys.argv[1:]==['recompute'];recompute()
