"""Serial dispatcher; root controls which frozen stage is activated."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time


def read(path):
    return json.loads(Path(path).read_bytes())


def save(path, value):
    with Path(path).open('x', encoding='utf-8') as output:
        json.dump(value, output, ensure_ascii=False, indent=2)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--root',type=Path,required=True)
    parser.add_argument('--repo',type=Path,required=True)
    parser.add_argument('--stage',choices=['qualification','probe'],required=True)
    parser.add_argument('--series',type=int,default=2)
    args=parser.parse_args()
    root=args.root
    controller=args.repo/'tests/l3-acceptance/extreme_load.py'
    protocol=read(root/'protocol.json')
    stamp=str(time.time_ns())
    save(root/'main'/('dispatcher-'+stamp+'.json'),dict(stage=args.stage,
        protocol_sha256=hashlib.sha256((root/'protocol.json').read_bytes()).hexdigest(),
        dispatcher_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        heavy_operations='strictly serial',created_ns=time.time_ns()))
    cells=[]
    def launch(name,arm,rps,seconds,scenario='mixed',stop=None):
        command=[sys.executable,'-X','utf8','-u',str(controller),'--root',str(root),
            'cell','--name',name,'--arm',arm,'--rps',str(rps),'--seconds',str(seconds),
            '--scenario',scenario,'--stage',args.stage]
        if stop is not None:
            command+=['--stop-after',str(stop)]
        print(json.dumps(dict(event='start',name=name,arm=arm,rps=rps,seconds=seconds)),flush=True)
        with (root/'main'/(name+'-launch.log')).open('xb') as logfile:
            code=subprocess.call(command,cwd=args.repo,stdout=logfile,stderr=subprocess.STDOUT)
        path=root/'batches'/name/'independent-review.json'
        resource_path=root/'batches'/name/'not-activated-resource-receipt.json'
        review=read(path) if path.exists() else read(resource_path) if resource_path.exists() else {}
        cells.append(dict(name=name,arm=arm,rps=rps,seconds=seconds,scenario=scenario,exit_code=code,
            review=str(path if path.exists() else resource_path),experiment_valid=review.get('experiment_valid'),
            capacity_pass=review.get('capacity_pass'),resource_limited=review.get('resource_limited',False)))
        formal=review.get('phases',{}).get('formal',{})
        print(json.dumps(dict(event='close',**cells[-1],errors=review.get('errors'),
            formal_success=formal.get('complete_success'),formal_failures=formal.get('failures'),
            TTFT_P99=formal.get('TTFT_success_ms',{}).get('p99'),
            NEW_P99=formal.get('NEW_window_ms_per_Mock_workunit',{}).get('p99')),ensure_ascii=True),flush=True)
        save(root/'main'/('dispatch-checkpoint-'+name+'.json'),dict(stage=args.stage,cells=cells))
        if not review or not review.get('experiment_valid') and not review.get('resource_limited'):
            raise RuntimeError('frozen validity/control/source gate; stop related campaign: '+name)
        return review
    try:
        if args.stage=='qualification':
            for arm,name in [('D','qa-d'+str(2+args.series)),('G','qa-g'+str(1+args.series)),('O','qa-o'+str(args.series))]:
                result=launch(name,arm,2,4)
                if result.get('complete_success')!=76:
                    raise RuntimeError('small-load complete success missing')
            result=launch('qa-reject'+str(args.series),'G',192,8,'miss')
            categories=result['phases']['formal']['failure_categories']
            if categories.get('rejected_503',0)+categories.get('rejected_429',0)==0:
                raise RuntimeError('registered actual overload rejection not observed')
            result=launch('qa-stop'+str(args.series),'G',192,8,'miss',2)
            formal=result['phases']['formal']
            if formal['control']['granted_after_stop']!=0 or formal['control']['not_dispatched']==0:
                raise RuntimeError('stop grant/undispatched accounting unqualified')
            save(root/'main/qualification-result.json',dict(passed=True,
                schema='extreme_qualification_v1',cells=cells,
                protocol_sha256=hashlib.sha256((root/'protocol.json').read_bytes()).hexdigest(),
                old_failed_and_contaminated_cells_excluded=['qa-d1','qa-d2','qa-g1','qa-o1']))
        else:
            history={arm:[] for arm in 'DGO'}
            failures={arm:0 for arm in 'DGO'}
            stopped={}
            for rate in protocol['capacity']['steps']+protocol['capacity']['extension_once_if_256_stable']:
                for arm in 'DGO':
                    if arm in stopped:
                        continue
                    if rate>256 and not any(r['rps']==256 and r['capacity_pass'] for r in history[arm]):
                        stopped[arm]='extension_not_admitted'
                        continue
                    result=launch('b-'+arm.lower()+'-'+str(rate),arm,rate,60)
                    history[arm].append(result)
                    if result.get('resource_limited'):
                        stopped[arm]='observer_resource_budget'
                    elif not result['phases']['formal']['arrival_precision_pass']:
                        stopped[arm]='generator_limited'
                    else:
                        failures[arm]=0 if result['capacity_pass'] else failures[arm]+1
                        if failures[arm]>=2:
                            stopped[arm]='two_capacity_failures'
                if len(stopped)==3:
                    break
            # At most three even midpoint probes per arm, bounded by observed cells.
            for arm in 'DGO':
                if stopped.get(arm)!='two_capacity_failures':
                    continue
                for iteration in range(3):
                    stable=[r['rps'] for r in history[arm] if r.get('capacity_pass')]
                    failed=[r['rps'] for r in history[arm] if not r.get('capacity_pass')]
                    if not stable or not failed:
                        break
                    low=max(stable)
                    above=[rate for rate in failed if rate>low]
                    if not above or min(above)-low<=2:
                        break
                    rate=((low+min(above))//4)*2
                    if rate<=low or any(r['rps']==rate for r in history[arm]):
                        break
                    result=launch('br-'+arm.lower()+'-'+str(rate),arm,rate,60)
                    history[arm].append(result)
                    if result.get('resource_limited') or not result['phases']['formal']['arrival_precision_pass']:
                        break
            bounds={}
            for arm,items in history.items():
                stable=sorted(r['rps'] for r in items if r.get('capacity_pass'))
                failed=sorted(r['rps'] for r in items if r.get('experiment_valid') and
                    not r.get('capacity_pass') and r['phases']['formal']['arrival_precision_pass'])
                bounds[arm]=dict(short_stable_max=max(stable) if stable else None,
                    first_failed=min(failed) if failed else None,stable=stable,failed=failed,
                    stop_reason=stopped.get(arm),confirmed_600s_capacity=None)
            save(root/'main/probe-result.json',dict(schema='extreme_probe_result_v1',cells=cells,bounds=bounds,
                interpretation='60s screening only; not confirmed stable capacity or formal performance'))
    except BaseException as exc:
        save(root/'main'/('dispatcher-failure-'+stamp+'.json'),dict(stage=args.stage,cells=cells,
            error=dict(type=type(exc).__name__,reason=str(exc)),all_original_failures_retained=True))
        raise


if __name__=='__main__':
    main()
