"""Single900s granted candidate5case then C32ABBA; stop first directional miss."""
import copy,datetime,hashlib,json,os,shutil,socket,sys,time,traceback
from pathlib import Path
import base as c
import audit as a
import functional_gate as f
E=Path(__file__).resolve().parent;M=E.parent;TEAM=M.parent;RUNTIME=TEAM/'r08-projection-reuse-native'
def save(n,x):a.save(n,x)
def inputs():return ([json.loads(l) for l in (c.AS/'inputs/inputs.jsonl').read_text('utf-8').splitlines()],[json.loads(l) for l in (c.AS/'inputs/labels.jsonl').read_text('utf-8').splitlines()])
def prepare():
    from intake import prepare as bound_intake
    return bound_intake(E,RUNTIME)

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
    save('window-return.json',dict(state=out['status'],all_ports_free=free==c.PORTS,ports_free=free,elapsed_seconds=out['elapsed_seconds'],within_ticket_wall=out['within_ticket_wall'],attempted_phases=out['attempted_phases'],not_run_score_arms=[n for n in ('A1','B1','B2','A2') if n not in [x['arm'] for x in out['arms']]],no_retry=True,no_follow_on_DG_GD=True))
    save('native-result.json',out);save('result.json',out);state(out)
    manifest={str(p.relative_to(E)):c.sha(p) for p in E.rglob('*') if p.is_file() and p.name!='artifact-manifest.json' and '__pycache__' not in p.parts};save('artifact-manifest.json',dict(sha256=manifest,banks='E-only original ordinary INITIAL clones; initial full and post-close added/changed/deleted hashes in each phase'))
    print(json.dumps(dict(status=out['status'],arms=[x['arm'] for x in out['arms']],directions=out['directions'],seconds=out['elapsed_seconds'],error=out.get('error'))),flush=True)
def run():
    started=time.monotonic();wall=c.read(E/'bindings.json')['native_wall_seconds'];assert type(wall) is int and wall>0;c.END=started+wall;out=dict(status='RUNNING_TICKET',functional=None,arms=[],directions=[],attempted_phases=[],phase_clocks=[],formal_pairs=0,real_GPU='NOT_RUN',exact_final_store_count='UNKNOWN',scope='C32ABBA projection-reuse single-factor screen only; no40/30DG score',clock_origin=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),perf_ns=time.perf_counter_ns()))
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
        out['elapsed_seconds']=time.monotonic()-started;out['within_ticket_wall']=out['elapsed_seconds']<=wall;seal(out)
    return int(bool(out.get('error')))
if __name__=='__main__':
    raise SystemExit('Use ticket-gated controller.py only')
