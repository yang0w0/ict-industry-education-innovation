"""Repeat the panel campaign against preserved inputs; never overwrite the source run."""
import argparse
import hashlib
import json
import errno
import os
from pathlib import Path
import shutil
from types import SimpleNamespace
from server import Demo, REPO, SHOWCASE, bind_server, save


def performance_goal(variants):
    baseline=variants['baseline']['metrics'];current=variants['l3']['metrics']
    ttft_reduction=100*(1-current['ttft_p99']/baseline['ttft_p99'])
    result={'ttft_p99_reduction_pct':ttft_reduction,
            'tpot_mean_ratio':current['tpot_mean']/baseline['tpot_mean'],
            'tpot_p99_ratio':current['tpot_p99']/baseline['tpot_p99']}
    result['passed']=ttft_reduction>=30 and result['tpot_mean_ratio']<=1 and result['tpot_p99_ratio']<=1
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,required=True)
    parser.add_argument('--binaries-dir',type=Path,required=True)
    parser.add_argument('--port',type=int,default=33880)
    parser.add_argument('--config',type=Path,default=REPO/'config/config.5000-exact.yaml')
    parser.add_argument('--rounds',type=int,choices=range(1,4),default=1)
    parser.add_argument('--model-device',choices=['auto','cpu','cuda'],default='auto')
    parser.add_argument('--require-performance',action='store_true',help='require each round to lower TTFT P99 by at least 30 percent without increasing NEW TPOT mean or P99')
    options=parser.parse_args()
    source=(REPO/options.source).resolve()
    previous=json.loads((source/'plan.json').read_text(encoding='utf-8'))
    settings={key:SHOWCASE[key] for key in ['rps','seconds','workload']}
    if previous['settings']!=settings:raise ValueError('Frozen settings differ from requested campaign')
    with (source/'trace.jsonl').open('rb') as stream:
        digest=hashlib.file_digest(stream,'sha256').hexdigest()
    if digest!=previous['trace_sha256']:raise ValueError('Frozen input hash mismatch')
    args=SimpleNamespace(**settings,port=options.port,nodes=16,warm_count=1600,profile_settle=30,
        model_threads=12,model_device=options.model_device,l3_concurrency=SHOWCASE.get('l3_concurrency',2),query_budget_ms=SHOWCASE['query_budget_ms'],
        vector_search_concurrency=SHOWCASE['vector_search_concurrency'],
        replay_concurrency=SHOWCASE['replay_concurrency'],routing_concurrency=SHOWCASE['routing_concurrency'],
        go_procs=SHOWCASE.get('go_procs',0),
        connection_warm=SHOWCASE.get('connection_warm',512),
        log_level=SHOWCASE.get('log_level','warn'),
        http2=SHOWCASE.get('http2',False),
        qdrant_search_threads=SHOWCASE['qdrant_search_threads'],index_refresh_ms=SHOWCASE['index_refresh_ms'],
        local_budget_ms=SHOWCASE.get('local_budget_ms'),
        binaries_dir=(REPO/options.binaries_dir).resolve(),go=None,l3_tools=REPO.parent/'tools/l3',
        config=(REPO/options.config).resolve(),no_auto_run=True,exit_after_run=True,tuning_profiles={})
    with bind_server(args):pass
    demo=Demo(args)
    print('Verification output: '+str(demo.root),flush=True)

    def reuse(folder,current):
        if current!=settings:raise ValueError('Campaign changed frozen settings')
        linked=[]
        for name in ['trace.jsonl','warm.jsonl','calibrate.jsonl']:
            try:
                os.link(source/name,folder/name)
                linked.append(name)
            except OSError as error:
                if error.errno not in [errno.EXDEV,errno.EPERM,errno.EACCES,errno.ENOTSUP]:raise
                shutil.copyfile(source/name,folder/name)
        save(folder/'input-source.json',{'source':str(source),'trace_sha256':digest,'reused_frozen_input':True,'hard_linked_inputs':linked})
        return previous['cohorts'].copy()

    demo.traces=reuse
    demo.calibration=lambda folder:folder/'calibrate.jsonl'
    try:
        demo.prepare()
        if not demo.state['ready']:raise RuntimeError(demo.state['phase'])
        for index in range(options.rounds):
            if not demo.campaign(settings,final=index==options.rounds-1):raise RuntimeError(demo.state['error'])
            if not demo.state['valid']:raise RuntimeError('Campaign integrity checks failed')
            goal=performance_goal(demo.snapshot()['variants'])
            save(demo.root/f'round-{index+1:02d}'/'performance-goal.json',goal)
            print(json.dumps({'round':index+1,'performance_goal':goal}),flush=True)
            if options.require_performance and not goal['passed']:raise RuntimeError('Requested performance goal failed')
        state=demo.snapshot()
        print(json.dumps({'valid':state['valid'],'sides':{k:v['metrics'] for k,v in state['variants'].items()}},ensure_ascii=False),flush=True)
        if not state['valid']:raise RuntimeError('Campaign integrity checks failed')
    finally:
        demo.cleanup()
        print(json.dumps({'owned_count':len(demo.procs),'remaining':sum(p.poll() is None for p in demo.procs)}),flush=True)


if __name__=='__main__':main()
