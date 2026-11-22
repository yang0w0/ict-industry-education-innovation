"""Single900s granted candidate5case then C32ABBA; stop first directional miss."""
import copy,datetime,hashlib,json,os,shutil,socket,sys,time,traceback
from pathlib import Path
import base as c
import audit as a
import functional_gate as f
E=Path(__file__).resolve().parent;M=E.parent;TEAM=M.parent;RUNTIME=TEAM/'r06-query-facts-native'
def save(n,x):a.save(n,x)
def inputs():return ([json.loads(l) for l in (c.AS/'inputs/inputs.jsonl').read_text('utf-8').splitlines()],[json.loads(l) for l in (c.AS/'inputs/labels.jsonl').read_text('utf-8').splitlines()])
def prepare():
    ticket=c.read(TEAM/'round06-query-facts-native-ticket.json');assert ticket['state']=='FUNCTIONAL_THEN_ABBA_GRANTED' and ticket['wall_cap_seconds']==900 and Path(ticket['artifact_root'])==E
    build=c.read(M/'round06-query-facts/build-validation.json');assert build['status']=='PASS_M8_AND_AFFECTED_CHECKS_ONLY_NO_RUNTIME' and build['owner_source_pins_unchanged'] and build['build_copy_pins_unchanged'] and build['no_remaining_owned_jobs']
    for label in ('control','candidate'):
        assert c.sha(Path(ticket[label+'_binary']))==ticket[label+'_sha256']==c.sha(E/'bin'/('gateway-'+label+'.exe'))
    assert ticket['candidate_sha256']==build['binary']['sha256'] and ticket['control_sha256']=='d1dcd301e18d520dabff32e9e247b55ef6f1e96be8eeba144763db39ce4f47a6'
    bintake=c.read(M/'round06-query-facts/build-intake.json');assert bintake['patch_sha256']==ticket['patch_sha256'] and bintake['production_sha256']==ticket['production_sha256']
    owner=TEAM/'member-cache/round06-query-facts-v1';assert c.sha(owner/'query-facts.patch')==ticket['patch_sha256']
    for path,d in bintake['full_candidate_source_pins'].items():assert c.sha(owner/'source'/path)==d and c.sha(Path(bintake['build_copy'])/path)==d,path
    prior=c.read(M/'int4-b-dg-round04/intake.json')
    for p,d in prior['pins'].items():assert c.sha(Path(p))==d,p
    baseline=c.read(M/'int4-b-dg-round04/B.json');assert c.sha(M/'int4-b-dg-round04/B.json')=='d18596d659e68bd9b18796fca57f0989fd8b177393f2dc8872297f2678c86c9e'
    score=c.read(E/'B.json');expected=copy.deepcopy(baseline);expected.setdefault('metrics',{}).setdefault('latency_phases',{})['enabled']=False;assert score==expected
    function=c.read(E/'functional-config.json');expected=copy.deepcopy(score);expected['metrics']['latency_phases']['enabled']=True;assert function==expected
    assert score['routing']['log_decisions'] is False and score['routing']['ttft_normalize_ms']==3000 and score['cache']['read_only'] is False and score['cache']['l3']['sync_budget_ms']==1000 and score['cache']['l3']['query_memo']==dict(enabled=False)
    profile=c.read(c.NATIVE/'profiles/qwen38-27b-2xa100-int4.json');expected=copy.deepcopy(profile)
    for i,p in enumerate(expected['replicas']):p['listen']=f'127.0.0.1:{c.PORTS[i]}'
    assert c.read(E/'profile/qwen38-27b-2xa100-int4.json')==expected and c.sha(E/'profile/qwen38-27b-2xa100-int4.json')==prior['runtime_profile_sha256']
    xx,yy=inputs();assert len(xx)==len(yy)==65536;digest=hashlib.sha256()
    for x in xx:
        p=x['payload'];assert p['max_tokens']==128 and 'mock_input_units' not in p and p['model']=='test-retrieval-opt';digest.update(c.canon({k:v for k,v in p.items() if k!='model'})+b'\n')
    assert digest.hexdigest()==prior['nonmodel_ordered_payload_sha256'];assert yy[7]['cohort']==yy[1]['cohort']=='REPEAT'
    assert c.read(RUNTIME/'OWNER.json')['artifact']==str(E)
    for phase in ('functional','A1','B1','B2','A2'):assert not (E/phase).exists() and not (RUNTIME/phase).exists(),'no phase retries/reuse'
    free=[]
    for p in c.PORTS:
        with socket.socket() as s:s.bind(('127.0.0.1',p));free.append(p)
    assert shutil.disk_usage(RUNTIME).free>=5*1728783901+512*2**20
    save('native-intake.json',dict(ticket_sha256=c.sha(TEAM/'round06-query-facts-native-ticket.json'),build_receipt=dict(path=str(M/'round06-query-facts/build-validation.json'),sha256=c.sha(M/'round06-query-facts/build-validation.json')),patch_sha256=ticket['patch_sha256'],production_sha256=ticket['production_sha256'],binary_SHA={label:c.sha(E/'bin'/('gateway-'+label+'.exe')) for label in ('control','candidate')},source_pins=dict(path=str(M/'round06-query-facts/build-intake.json'),sha256=c.sha(M/'round06-query-facts/build-intake.json')),frozen_prior_pins=prior['pins'],config_score_sha256=c.sha(E/'B.json'),functional_config_sha256=c.sha(E/'functional-config.json'),score_diff_from_originalB=c.diff(baseline,score),functional_only_diff=c.diff(score,function),runtime_profile_sha256=c.sha(E/'profile/qwen38-27b-2xa100-int4.json'),nonmodel_ordered_payload_sha256=digest.hexdigest(),ports_free=free,free_E_bytes=shutil.disk_usage(E).free,runtime_root=str(RUNTIME),phase_mapping={n:dict(artifact=str(E/n),runtime=str(RUNTIME/n)) for n in ('functional','A1/G','B1/G','B2/G','A2/G')},ordinary_bank_copies=5,bank_gate='Original INITIAL only, full1327SHA map and all st_nlink1 before native Qdrant',client_C=32,dispatch_seconds=60,grace_seconds=120,prime_n_excluded_per_score_arm=4,all_started_business_prefix_included=True,score_loggingOFF=True,score_latency_phasesOFF=True,DiagnosticOFF=True,MemoOFF=True,writeON=True,body_ready='UNKNOWN',real_GPU='NOT_RUN',formal_pairs=0,ABBA_screen_only_not40_30=True,controller_sha256={n:c.sha(E/n) for n in ('controller.py','base.py','helper.py','audit.py','functional_gate.py','functional_audit.py')}))
    return score,function,xx,yy
def pair(control,candidate):
    measures=dict(P99_improvement=1-candidate['TTFT_ms']['p99']/control['TTFT_ms']['p99'],all_request_TPOT_ratio=candidate['all_request_TPOT_ms']['mean']/control['all_request_TPOT_ms']['mean'],origin_TPOT_ratio=candidate['origin_TPOT_ms']['mean']/control['origin_TPOT_ms']['mean'],origin_ITL_ratio=candidate['origin_ITL_ms']['mean']/control['origin_ITL_ms']['mean'],RPS_ratio=candidate['RPS']/control['RPS'])
    gates=dict(P99_gt_p02=measures['P99_improvement']>.02,all_request_TPOT_le_1p02=measures['all_request_TPOT_ratio']<=1.02,origin_TPOT_le_1p02=measures['origin_TPOT_ratio']<=1.02,origin_ITL_le_1p02=measures['origin_ITL_ratio']<=1.02,RPS_ge_p98=measures['RPS_ratio']>=.98,quality=control['quality']==candidate['quality']=='PASS' and all(x['errors']==x['wrong_reuse']==x['NEW_reuse']==0 for x in (control,candidate)))
    return dict(control=control['arm'],candidate=candidate['arm'],n=dict(control=control['n'],candidate=candidate['n']),metrics=measures,gates=gates,passed=all(gates.values()))
def check_config(label,binary,config):
    argv=[str(binary),'-config',str(config),'-check-config'];temp=RUNTIME/'check-temp';temp.mkdir(exist_ok=True)
    with (E/(label+'-check.log')).open('xb') as log:
        job=c.Owned(argv,E,dict(os.environ,GOMAXPROCS='2',TEMP=str(temp),TMP=str(temp)),log)
        try:code=job.wait(15)
        finally:closed=job.close()
    save(label+'-check.json',dict(argv=argv,exit_code=code,closure=closed));assert code==0 and not closed['forced'] and closed['job_after']['active_processes']==0
def state(out):
    save('progress.json',out);save('STATUS.json',dict(state=out['status'],attempted=out['attempted_phases'],completed_arms=[a['arm'] for a in out['arms']],result=str(E/'native-result.json'),sole_native_executor=True))
def seal(out):
    out['totals']=dict(scored_business_n=sum(x['n'] for x in out['arms']),strict_GT_replays=sum(x['replay_n'] for x in out['arms']),HTTP_SSE_identity_completion_errors=sum(x['errors'] for x in out['arms']),wrong_reuse=sum(x['wrong_reuse'] for x in out['arms']),NEW_reuse=sum(x['NEW_reuse'] for x in out['arms']),primes_excluded=4*len(out['arms']))
    free=[]
    for p in c.PORTS:
        try:
            with socket.socket() as s:s.bind(('127.0.0.1',p));free.append(p)
        except OSError:pass
    save('window-return.json',dict(state=out['status'],all_ports_free=free==c.PORTS,ports_free=free,elapsed_seconds=out['elapsed_seconds'],within_900s=out['within_900s'],attempted_phases=out['attempted_phases'],not_run_score_arms=[n for n in ('A1','B1','B2','A2') if n not in [x['arm'] for x in out['arms']]],no_retry=True,no_follow_on_DG_GD=True))
    save('native-result.json',out);save('result.json',out);state(out)
    manifest={str(p.relative_to(E)):c.sha(p) for p in E.rglob('*') if p.is_file() and p.name!='artifact-manifest.json' and '__pycache__' not in p.parts};save('artifact-manifest.json',dict(sha256=manifest,banks='E-only original ordinary INITIAL clones; initial full and post-close added/changed/deleted hashes in each phase'))
    print(json.dumps(dict(status=out['status'],arms=[x['arm'] for x in out['arms']],directions=out['directions'],seconds=out['elapsed_seconds'],error=out.get('error'))),flush=True)
def run():
    started=time.monotonic();c.END=started+900;out=dict(status='RUNNING_TICKET',functional=None,arms=[],directions=[],attempted_phases=[],phase_clocks=[],formal_pairs=0,real_GPU='NOT_RUN',exact_final_store_count='UNKNOWN',scope='C32ABBA query-facts single-factor screen only; no40/30DG score',clock_origin=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),perf_ns=time.perf_counter_ns()))
    try:
        assert not (E/'native-result.json').exists(),'single use no retries'
        score,function,xx,yy=prepare();c.R=E;c.RUNTIME_ROOT=RUNTIME;c.DISPATCH_SECONDS=60
        control=E/'bin/gateway-control.exe';candidate=E/'bin/gateway-candidate.exe'
        check_config('A-score',control,E/'B.json');check_config('B-score',candidate,E/'B.json');check_config('B-functional',candidate,E/'functional-config.json')
        out['attempted_phases'].append('functional');c.GATEWAY_BINARY=candidate;state(out);print('candidate functional5 START',flush=True)
        out['functional']=f.functional(function,xx,yy,7);print('candidate functional5 CLOSED_PASS',flush=True);state(out)
        for name in ('A1','B1','B2','A2'):
            out['attempted_phases'].append(name);root=E/name;root.mkdir();shutil.copytree(E/'profile',root/'profile')
            for script in ('sample_resources.py','mock_judge.py'):shutil.copy2(E/script,root/script)
            c.R=root;c.RUNTIME_ROOT=RUNTIME/name;c.GATEWAY_BINARY=control if name[0]=='A' else candidate
            clock=dict(phase=name,start_perf_ns=time.perf_counter_ns(),start_utc=datetime.datetime.now(datetime.timezone.utc).isoformat());out['phase_clocks'].append(clock);state(out);print(name+' C32 START',flush=True)
            summary=c.arm('G',score,xx,yy);clock['closed_perf_ns']=time.perf_counter_ns();summary.update(arm=name,variant=name[0]);save(name+'/summary.json',summary);out['arms'].append(a.arm(name,xx,yy));print(name+' CLOSED_AUDITED '+json.dumps(dict(n=summary['n'],p99=summary['TTFT_ms']['p99'])),flush=True)
            if name=='B1':
                out['directions'].append(pair(out['arms'][0],out['arms'][1]))
                if not out['directions'][-1]['passed']:out['status']='REJECTED_FIRST_PAIR_STOP';state(out);break
            if name=='A2':
                out['directions'].append(pair(out['arms'][3],out['arms'][2]));out['status']='PASS_BOTH_DIRECTIONS_ENGINEERING_SCREEN_ONLY' if all(p['passed'] for p in out['directions']) else 'REJECTED_REVERSE_DIRECTION'
            state(out)
    except BaseException:out['status']='FAILED_RETAINED';out['error']=traceback.format_exc();print(out['error'],flush=True)
    finally:
        out['elapsed_seconds']=time.monotonic()-started;out['within_900s']=out['elapsed_seconds']<=900;seal(out)
    return int(bool(out.get('error')))
if __name__=='__main__':
    if sys.argv[1:]==['prepare']:prepare();print('prepared; no services started')
    else:assert sys.argv[1:]==['run'];raise SystemExit(run())
