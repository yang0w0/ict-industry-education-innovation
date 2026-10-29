"""Paired load sensitivity study; preserve backend curves and NEW-only TPOT."""
import argparse
import copy
import csv
import hashlib
import json
from pathlib import Path
from statistics import median
import time
from types import SimpleNamespace
import yaml

from server import Demo, REPO, bind_server, epoch, redact, request, save, statistics


METRICS=('ttft_mean','ttft_p99','tpot_mean','tpot_p99')


def restart_vector_store(demo,label):
    previous=list(demo.collections)
    for process,owner in zip(demo.procs,demo.owner):
        if owner['label'].startswith('qdrant'):demo.stop_process(process)
    config=yaml.safe_load((demo.root/'qdrant.yaml').read_text(encoding='utf-8'))
    for key,prefix in [('storage_path','qs'),('snapshots_path','qn'),('temp_path','qt')]:
        config['storage'][key]=str(demo.root/(prefix+'-'+label))
    path=demo.root/('qdrant-'+label+'.yaml')
    path.write_text(yaml.safe_dump(config),encoding='utf-8')
    process=demo.spawn([demo.qbin,'--config-path',path],'qdrant-'+label)
    demo.qdrant=process
    demo.ready(f'http://127.0.0.1:{demo.qport}/readyz',process,30)
    demo.collections=[]
    return {'label':label,'new_pid':process.pid,'previous_collections':previous,'historical_storage_retained':True}


def mismatches(case):
    anchors={}
    with (case/'warm.csv').open(encoding='utf-8-sig',newline='') as source:
        for row in csv.DictReader(source):anchors.setdefault(row['intent_id'],set()).add(row['answer_fingerprint'])
    with (case/'load.csv').open(encoding='utf-8-sig',newline='') as source:
        return sum(row['answer_fingerprint'] not in anchors.get(row['intent_id'],set())
            for row in csv.DictReader(source) if row['cache_status']=='HIT' and row['cache_layer']=='L3')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rps',nargs='+',type=int,default=[1000,3000])
    parser.add_argument('--rounds',type=int,default=3)
    parser.add_argument('--seconds',type=int,default=15)
    parser.add_argument('--port',type=int,default=26880)
    parser.add_argument('--gateway',type=Path)
    parser.add_argument('--binaries-dir',type=Path)
    parser.add_argument('--vector-search-concurrency',type=int,default=2)
    parser.add_argument('--replay-concurrency',type=int,default=4096)
    parser.add_argument('--fresh-vector-store',action='store_true',help='Diagnostic control: isolate vector-store state between rounds')
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    if not (1<=args.rounds<=5 and 10<=args.seconds<=60 and 1024<=args.port<=65000 and 1<=args.vector_search_concurrency<=64 and
            512<=args.replay_concurrency<=16384 and
            args.rps and all(200<=rps<=6000 and rps*args.seconds%2==0 for rps in args.rps)):parser.error('Invalid study parameters; total requests must be even')
    for key in ['out','gateway','binaries_dir']:
        value=getattr(args,key)
        if value:setattr(args,key,(REPO/value).resolve())
    args.out.mkdir(parents=True,exist_ok=False)
    runtime=SimpleNamespace(port=args.port,rps=args.rps[0],seconds=args.seconds,workload='semantic',nodes=16,
        warm_count=1600,profile_settle=30,model_threads=12,go=None,config=REPO/'config/config.5000-exact.yaml',
        l3_tools=REPO.parent/'tools/l3',binaries_dir=args.binaries_dir,no_auto_run=True,exit_after_run=False,
        l3_concurrency=2,query_budget_ms=75,replay_concurrency=args.replay_concurrency)
    # Select an isolated block; this study does not expose a browser panel.
    with bind_server(runtime):pass
    demo=Demo(runtime)
    results=[]
    vector_resets=[]
    save(args.out/'location.json',{'root':str(demo.root),'port':runtime.port})
    try:
        demo.prepare()
        if not demo.state['ready']:raise RuntimeError(demo.state['phase'])
        if args.gateway:demo.binaries['gateway']=args.gateway
        demo.cfg['cache']['l3']['vector_store']['search_concurrency']=args.vector_search_concurrency
        demo.cfg['routing']['prediction_guard']=dict(enabled=True,mode='enforce',window_samples=128,
            min_samples=8,uncertainty_ms=25,weighted_cost_max_delta=.12,
            weighted_tpot_max_ratio=0,weighted_inflight_max=0)
        binary_hashes={key:hashlib.sha256(path.read_bytes()).hexdigest() for key,path in demo.binaries.items()}
        for rps in args.rps:
            source=demo.root/f'target-{rps}'
            source.mkdir()
            cohorts=demo.traces(source,dict(rps=rps,seconds=args.seconds,workload='semantic'))
            calib=demo.calibration(source)
            trace_hash=hashlib.sha256((source/'trace.jsonl').read_bytes()).hexdigest()
            for round_index in range(1,args.rounds+1):
                for process in demo.gateways.values():demo.stop_process(process)
                if args.fresh_vector_store:
                    vector_resets.append(restart_vector_store(demo,f'{rps}-{round_index}'))
                    save(args.out/'vector-store-resets.json',vector_resets)
                demo.start_gateways(f'target{rps}r{round_index}')
                order=['baseline','l3'] if round_index%2 else ['l3','baseline']
                pair={}
                for variant in order:
                    print(f'START {rps} round {round_index} {variant}',flush=True)
                    case=source/f'round-{round_index}-{variant}'
                    case.mkdir()
                    for port in demo.ports[variant]:request(f'http://127.0.0.1:{port}/admin/reset',method='POST')
                    warm=demo.replay(variant,source/'warm.jsonl',case,True)
                    if any(row['failed'] for row in warm):raise RuntimeError('Warmup failed')
                    if variant=='l3':
                        demo.wait_profiles(source)
                        save(case/'warm-index-proof.json',json.loads((source/'warm-index-proof.json').read_text(encoding='utf-8')))
                    calib_folder=case/'calibration'
                    calib_folder.mkdir()
                    if any(row['failed'] for row in demo.replay(variant,calib,calib_folder,True)):
                        raise RuntimeError('Calibration failed')
                    time.sleep(6)
                    rows=demo.replay(variant,source/'trace.jsonl',case)
                    stats=statistics(rows,now=max(epoch(row['finished_at']) for row in rows),elapsed=args.seconds)
                    wrong=mismatches(case) if variant=='l3' else 0
                    expected=rps*args.seconds
                    valid=(stats['measured']==stats['ttft_samples']==expected and stats['tpot_samples']==expected//2 and
                        stats['errors']==stats['new_cache_hits']==stats['output_invalid']==wrong==0 and
                        stats['dispatch_lag_p99']<=10 and
                        (stats['semantic_repeat_hits']==stats['semantic_repeat_requests']==expected//2
                         if variant=='l3' else stats['hit_pct']==0))
                    record=dict(rps=rps,round=round_index,variant=variant,valid=valid,metrics=stats,
                        answer_mismatches=wrong,cohorts=cohorts,trace_sha256=trace_hash,binary_sha256=binary_hashes,
                        routing=copy.deepcopy(demo.cfg['routing']),vector_search_concurrency=args.vector_search_concurrency,
                        replay_concurrency=args.replay_concurrency,
                        fresh_vector_store=args.fresh_vector_store,
                        vector_retirements=copy.deepcopy(demo.vector_retirements),
                        diagnostics=redact(demo.debug(variant)),
                        nodes=[request(f'http://127.0.0.1:{port}/admin/status') for port in demo.ports[variant]])
                    save(case/'result.json',record)
                    results.append(record)
                    pair[variant]=record
                    save(args.out/'results.json',results)
                    print(json.dumps({'rps':rps,'round':round_index,'variant':variant,'valid':valid,
                        **{key:stats[key] for key in METRICS}},ensure_ascii=False),flush=True)
                baseline,optimized=pair['baseline']['metrics'],pair['l3']['metrics']
                reduction={key:100*(1-optimized[key]/baseline[key])
                    if baseline[key] is not None and baseline[key]>0 and optimized[key] is not None else None for key in METRICS}
                valid=all(row['valid'] for row in pair.values())
                summary=dict(rps=rps,round=round_index,valid=valid,reduction_pct=reduction,
                    means_target_met=valid and all(reduction[key]>=50 for key in ['ttft_mean','tpot_mean']),
                    p99_target_met=valid and all(reduction[key]>=50 for key in ['ttft_p99','tpot_p99']))
                print(json.dumps(summary,ensure_ascii=False),flush=True)
                summaries=[json.loads(path.read_text(encoding='utf-8')) for path in sorted(args.out.glob('pair-*.json'))]
                save(args.out/f'pair-{rps}-{round_index}.json',summary)
                save(args.out/'summary.json',summaries+[summary])
        summaries=json.loads((args.out/'summary.json').read_text(encoding='utf-8'))
        aggregate=[]
        for rps in args.rps:
            pairs=[pair for pair in summaries if pair['rps']==rps]
            records=[record for record in results if record['rps']==rps]
            optimized=[record['metrics'] for record in records if record['variant']=='l3']
            valid=all(pair['valid'] for pair in pairs)
            aggregate.append(dict(rps=rps,rounds=len(pairs),seconds=args.seconds,replicated=len(pairs)>=3,
                fresh_vector_store=args.fresh_vector_store,
                vector_retirements=copy.deepcopy(demo.vector_retirements),valid=valid,
                median_paired_reduction_pct={key:median(pair['reduction_pct'][key] for pair in pairs) for key in METRICS} if valid else None,
                means_target_met_all_rounds=all(pair['means_target_met'] for pair in pairs),
                p99_target_met_all_rounds=all(pair['p99_target_met'] for pair in pairs),
                semantic_repeat_requests=sum(stats['semantic_repeat_requests'] for stats in optimized),
                semantic_repeat_hits=sum(stats['semantic_repeat_hits'] for stats in optimized),
                errors=sum(record['metrics']['errors'] for record in records),
                new_cache_hits=sum(stats['new_cache_hits'] for stats in optimized)))
        save(args.out/'aggregate.json',aggregate)
    except Exception as error:
        save(args.out/'failure.json',{'error':str(error)})
        raise
    finally:
        demo.cleanup()
        save(args.out/'cleanup.json',{'owned_count':len(demo.procs),'remaining':sum(p.poll() is None for p in demo.procs)})


if __name__=='__main__':main()
