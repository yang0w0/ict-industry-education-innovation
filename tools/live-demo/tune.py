"""Offline CPU L3 parameter sweep followed by fixed three-way validation."""
import argparse
import csv
import hashlib
import itertools
import json
from pathlib import Path
from types import SimpleNamespace
from server import Demo, REPO, epoch, statistics, save


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binaries-dir',type=Path,required=True)
    parser.add_argument('--l3-tools',type=Path,default=REPO.parent/'tools/l3')
    parser.add_argument('--rounds',type=int,default=3)
    parser.add_argument('--seconds',type=int,default=15)
    parser.add_argument('--threads',type=int,nargs='+',default=[6,8,12])
    parser.add_argument('--rps',type=int,nargs='+',choices=[200,1000],default=[200,1000])
    parser.add_argument('--concurrency',type=int,nargs='+',choices=[1,2,4],default=[1,2,4])
    args=parser.parse_args()
    args.binaries_dir=(args.binaries_dir if args.binaries_dir.is_absolute() else REPO/args.binaries_dir).resolve()
    runtime=SimpleNamespace(port=23880,rps=200,seconds=args.seconds,workload='both',nodes=16,warm_count=320,
        profile_settle=30,model_threads=8,go=None,config=REPO/'config/config.5000-exact.yaml',l3_tools=args.l3_tools,
        binaries_dir=args.binaries_dir,no_auto_run=True,exit_after_run=False,l3_concurrency=2,query_budget_ms=100)
    demo=Demo(runtime)
    print('OUTPUT '+str(demo.root),flush=True)
    candidates=[]
    try:
        demo.prepare()
        if demo.state['status']=='failed':raise RuntimeError(demo.state.get('error'))
        for index,(rps,threads,concurrency,budget) in enumerate(itertools.product(args.rps,args.threads,args.concurrency,[50,75,100]),1):
            runtime.model_threads,runtime.l3_concurrency,runtime.query_budget_ms=threads,concurrency,budget
            demo.start_models(f'tune-model-{index}')
            demo.start_gateways(f'tune_{index}')
            folder=demo.root/f'tune-{index:02d}';folder.mkdir()
            settings={'rps':rps,'seconds':10,'workload':'semantic'}
            counters=demo.traces(folder,settings)
            case=folder/'l3';case.mkdir()
            warm=demo.replay('l3',folder/'warm.jsonl',case,True)
            if any(r['failed'] for r in warm):raise RuntimeError('tuning warm failed')
            demo.wait_profiles(folder)
            rows=demo.replay('l3',folder/'trace.jsonl',case)
            metrics=statistics(rows,now=max(epoch(r['finished_at']) for r in rows),elapsed=10)
            debug=demo.debug('l3')['semantic_l3']
            record={'rps':rps,'threads':threads,'concurrency':concurrency,'budget':budget,'metrics':metrics,'debug':debug,
                'binaries':{k:hashlib.sha256(v.read_bytes()).hexdigest() for k,v in demo.binaries.items()}}
            candidates.append(record);save(folder/'tuning.json',record);save(demo.root/'tuning.json',candidates)
            print(f'TUNE {index} rps={rps} threads={threads} concurrency={concurrency} budget={budget} TTFT={metrics["ttft_mean"]:.2f}/{metrics["ttft_p99"]:.2f} L3={metrics["layers"]["L3"]} errors={metrics["errors"]}',flush=True)
        eligible=[c for c in candidates if c['metrics']['errors']==0 and c['metrics']['new_cache_hits']==0 and c['metrics']['output_invalid']==0]
        if not eligible:raise RuntimeError('no valid tuning candidate')
        # A latency objective, with P99 as tie-breaker; no change to accuracy gates.
        profiles={str(rps):{k:best[k] for k in ['threads','concurrency','budget']} for rps in args.rps
            for best in [min([c for c in eligible if c['rps']==rps],key=lambda c:(c['metrics']['ttft_mean'],c['metrics']['ttft_p99']))]}
        best=profiles[str(args.rps[0])]
        runtime.model_threads,runtime.l3_concurrency,runtime.query_budget_ms=best['threads'],best['concurrency'],best['budget']
        runtime.warm_count=1600
        runtime.tuning_profiles=profiles
        save(demo.root/'selected.json',{**best,'by_rps':profiles,'selection':'per-RPS semantic mean TTFT, P99 tie-breaker; exploratory 10 seconds, warm 320'})
        print('SELECTED '+json.dumps(profiles),flush=True)
        validation=[]
        for repeat in range(1,args.rounds+1):
            for rps,mode in itertools.product([200,1000],['exact','semantic']):
                settings={'rps':rps,'seconds':args.seconds,'workload':mode}
                with demo.lock:demo.state['settings']=settings
                if not demo.campaign(settings):raise RuntimeError(demo.state.get('error','campaign failed'))
                result=demo.state['results'][mode]
                if not result['valid']:raise RuntimeError('invalid validation result')
                validation.append({'repeat':repeat,**result});save(demo.root/'validation.json',validation)
                print(f'VALIDATION repeat={repeat} rps={rps} mode={mode} round={result["round"]} valid={result["valid"]}',flush=True)
        save(demo.root/'complete.json',{'selected':json.loads((demo.root/'selected.json').read_text()),'cases':len(validation),'all_valid':True})
    finally:demo.cleanup()


if __name__=='__main__':main()
