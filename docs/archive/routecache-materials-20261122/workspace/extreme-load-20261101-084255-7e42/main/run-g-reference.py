"""G-only reference search. Never reads an O metric or selects on improvement."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time


def read(path):
    return json.loads(Path(path).read_bytes())


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path,value):
    with Path(path).open('x',encoding='utf-8') as output:
        json.dump(value,output,ensure_ascii=False,indent=2)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--root',type=Path,required=True)
    parser.add_argument('--repo',type=Path,required=True)
    args=parser.parse_args()
    root=args.root
    policy=read(root/'main/reference-protocol.json')
    if policy['driver_sha256']!=digest(Path(__file__)):
        raise ValueError('reference dispatcher source changed')
    windows=root/'main/reference-windows'
    windows.mkdir(exist_ok=False)
    history=[]
    formal=[]
    def launch(name,rate,seconds,seed,stage):
        save(windows/(name+'.json'),dict(reference_protocol_sha256=digest(root/'main/reference-protocol.json'),
            name=name,arm='G',scenario='mixed',rps=rate,seconds=seconds,seed=seed,stage=stage,
            formal_planned=rate*seconds,business_planned=rate*seconds+68,created_ns=time.time_ns()))
        command=[sys.executable,'-X','utf8','-u',str(args.repo/'tests/l3-acceptance/extreme_load.py'),
            '--root',str(root),'cell','--name',name,'--arm','G','--rps',str(rate),
            '--seconds',str(seconds),'--seed',str(seed),'--stage',stage]
        print(json.dumps(dict(event='reference_start',name=name,rps=rate,seconds=seconds,seed=seed)),flush=True)
        with (root/'main'/(name+'-launch.log')).open('xb') as logfile:
            code=subprocess.call(command,cwd=args.repo,stdout=logfile,stderr=subprocess.STDOUT)
        batch=root/'batches'/name
        review_path=batch/'independent-review.json'
        if not review_path.exists():
            denied=batch/'not-activated-resource-receipt.json'
            review=read(denied) if denied.exists() else dict(experiment_valid=False,reason='controller error before independent close')
        else:
            review=read(review_path)
        fields=dict(name=name,arm='G',rps=rate,seconds=seconds,seed=seed,stage=stage,exit_code=code,
            experiment_valid=review.get('experiment_valid'),capacity_pass=review.get('capacity_pass'),
            resource_limited=review.get('resource_limited',False),review=str(review_path))
        target=formal if seconds==600 else history
        target.append(fields)
        detail=review.get('phases',{}).get('formal',{})
        print(json.dumps(dict(event='reference_close',**fields,errors=review.get('errors'),
            success=detail.get('complete_success'),failures=detail.get('failure_categories'),
            TTFT_P99=detail.get('TTFT_success_ms',{}).get('p99'),
            NEW_P99=detail.get('NEW_window_ms_per_Mock_workunit',{}).get('p99')),ensure_ascii=True),flush=True)
        save(root/'main'/('reference-checkpoint-'+name+'.json'),dict(probes=history,formal=formal))
        if code!=0 or review.get('experiment_valid') is not True:
            raise RuntimeError('reference resource/source/control validity stop: '+name)
        if not detail.get('arrival_precision_pass'):
            raise RuntimeError('reference generator-limited; no server-capacity inference')
        return review
    try:
        failures=0
        for rate in policy['steps']:
            review=launch('ref-g-'+str(rate),rate,60,policy['probe_seed'],'probe')
            failures=0 if review['capacity_pass'] else failures+1
            if failures>=2:
                break
        for index in range(policy['refinement_max']):
            stable=[r['rps'] for r in history if r['capacity_pass']]
            failed=[r['rps'] for r in history if not r['capacity_pass']]
            if not stable:
                break
            low=max(stable)
            high=min((r for r in failed if r>low),default=None)
            if high is None or high-low<=2:
                break
            rate=((low+high)//4)*2
            if rate<=low or any(r['rps']==rate for r in history):
                break
            launch('refine-g-'+str(rate),rate,60,policy['probe_seed'],'probe')
        stable=sorted({row['rps'] for row in history if row['capacity_pass']},reverse=True)
        if not stable:
            raise RuntimeError('no G short stable point; no G reference or extreme-low boundary defined')
        save(root/'main/reference-search-result.json',dict(probes=history,short_stable=stable,
            first_unstable=min((r['rps'] for r in history if not r['capacity_pass']),default=None),
            selected_candidates=stable[:2],confirmed_capacity=None))
        confirmed=None
        for candidate_index,rate in enumerate(stable[:2]):
            candidate_pass=True
            for index,seed in enumerate(policy['formal_seeds'],1):
                review=launch('reference-g-'+str(rate)+'-r'+str(index),rate,600,seed,'boundary')
                if not review['capacity_pass']:
                    candidate_pass=False
                    break
            if candidate_pass:
                confirmed=rate
                break
        result=dict(schema='extreme_G_reference_result_v1',complete=confirmed is not None,
            G_reference_RPS=confirmed,
            extreme_low_strictly_below_RPS=confirmed/10 if confirmed else None,
            exact_cutoff_rational=dict(numerator=confirmed,denominator=10) if confirmed else None,
            first_observed_unstable_RPS=min((r['rps'] for r in history+formal
                if not r['capacity_pass'] and (confirmed is None or r['rps']>confirmed)),default=None),
            search_resolution_RPS=2,
            probes=history,formal=formal,production_strategy=policy['production_strategy'],
            original_failures_retained=True,O_metrics_used_for_selection=False,
            full_range_target_complete=False,
            interpretation='Confirmed finite-window G reference and search interval only; no universal maximum claim')
        save(root/'main/G-reference-result.json',result)
        print(json.dumps(dict(event='reference_result',G_reference_RPS=confirmed,
            extreme_low_strictly_below_RPS=result['extreme_low_strictly_below_RPS'])),flush=True)
    except BaseException as exc:
        save(root/'main/reference-failure-'+str(time.time_ns())+'.json',dict(probes=history,formal=formal,
            error=dict(type=type(exc).__name__,reason=str(exc)),G_reference_RPS=None,
            extreme_low_boundary=None,full_range_target_complete=False))
        raise


if __name__=='__main__':
    main()
