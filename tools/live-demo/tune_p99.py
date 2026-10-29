"""Frozen-workload tail exploration; selections never deploy automatically."""
import argparse
import copy
import hashlib
import itertools
import json
import sys
from pathlib import Path
from statistics import median
from types import SimpleNamespace
sys.path.insert(0, str(Path(__file__).resolve().parent))
from server import Demo, REPO, epoch, statistics, save, request


class TailDemo(Demo):
    def start_gateways(self, label):
        original = self.cfg
        self.cfg = copy.deepcopy(original)
        if getattr(self.args, 'tail_routing', False):
            self.cfg['routing']['weights'].update(gpu=.02, concurrency=.075,
                ewma_ttft=.25, queue=.005, tpot=.65)
            self.cfg['routing']['ttft_normalize_ms'] = 50
        try:
            super().start_gateways(label)
        finally:
            self.cfg = original


def reference_metrics(path):
    groups = {}
    for case in json.loads(path.read_text(encoding='utf-8')):
        key = (case['settings']['rps'], case['settings']['workload'])
        groups.setdefault(key, []).append(case['variants']['l3']['metrics'])
    return {key: {field: median(row[field] for row in rows)
        for field in ['ttft_mean', 'ttft_p99', 'tpot_mean', 'tpot_p99', 'throughput']}
        for key, rows in groups.items()}


def meets_preservation(metrics, reference):
    # Exact frozen medians are the initial gate; no tolerance silently weakens it.
    return (metrics['errors'] == 0 and metrics['new_cache_hits'] == 0
        and metrics['output_invalid'] == 0
        and all(metrics[k] <= reference[k] for k in ['ttft_mean','ttft_p99','tpot_mean','tpot_p99'])
        and metrics['throughput'] >= reference['throughput'])


def replay_tail_case(demo, folder, case):
    # Reset clears KV entries as well as counters; it must precede warmup.
    for port in demo.ports['l3']:
        request(f'http://127.0.0.1:{port}/admin/reset',method='POST')
    warm=demo.replay('l3',folder/'warm.jsonl',case,True)
    if any(row['failed'] for row in warm):raise RuntimeError('warm failed')
    demo.wait_profiles(folder)
    return demo.replay('l3',folder/'trace.jsonl',case)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binaries-dir', type=Path, required=True)
    parser.add_argument('--reference', type=Path, required=True)
    parser.add_argument('--rps', nargs='+', type=int, default=[200,1000])
    args = parser.parse_args()
    runtime = SimpleNamespace(port=23880,rps=200,seconds=15,workload='both',nodes=16,
        warm_count=1600,profile_settle=30,model_threads=12,go=None,
        config=REPO/'config/config.5000-exact.yaml',l3_tools=REPO.parent/'tools/l3',
        binaries_dir=args.binaries_dir.resolve(),no_auto_run=True,exit_after_run=False,
        l3_concurrency=1,query_budget_ms=75,tail_routing=False)
    reference = reference_metrics(args.reference)
    candidates = [(12,1,75,False),(12,2,50,True),(8,2,50,True),(12,2,25,True)]
    demo = TailDemo(runtime)
    print('OUTPUT '+str(demo.root),flush=True)
    records=[]
    try:
        demo.prepare()
        if demo.state['status']=='failed':raise RuntimeError(demo.state.get('error'))
        for index,(rps,profile) in enumerate(itertools.product(args.rps,candidates),1):
            threads,concurrency,budget,tail=profile
            if not tail and rps==1000:budget=50
            runtime.model_threads,runtime.l3_concurrency,runtime.query_budget_ms,runtime.tail_routing=threads,concurrency,budget,tail
            demo.start_models('tail-model-'+str(index));demo.start_gateways('tail_'+str(index))
            folder=demo.root/('tail-'+str(index));folder.mkdir()
            settings={'rps':rps,'seconds':15,'workload':'semantic'}
            demo.traces(folder,settings);case=folder/'l3';case.mkdir()
            rows=replay_tail_case(demo,folder,case)
            metrics=statistics(rows,now=max(epoch(row['finished_at']) for row in rows),elapsed=15)
            record={'rps':rps,'threads':threads,'concurrency':concurrency,'budget':budget,
                'tail_routing':tail,'metrics':metrics,'reference':reference[(rps,'semantic')],
                'preserves':meets_preservation(metrics,reference[(rps,'semantic')]),
                'trace_sha256':hashlib.sha256((folder/'trace.jsonl').read_bytes()).hexdigest(),
                'binaries':{key:hashlib.sha256(path.read_bytes()).hexdigest() for key,path in demo.binaries.items()}}
            records.append(record);save(folder/'tail-result.json',record);save(demo.root/'tail-candidates.json',records)
            print(json.dumps({k:record[k] for k in ['rps','threads','concurrency','budget','preserves']}),
                'TTFT',round(metrics['ttft_mean'],3),round(metrics['ttft_p99'],3),
                'TPOT',round(metrics['tpot_mean'],3),round(metrics['tpot_p99'],3),
                'L3',metrics['layers']['L3'],flush=True)
        selected={}
        for rps in args.rps:
            eligible=[row for row in records if row['rps']==rps and row['preserves']]
            if eligible:selected[str(rps)]=min(eligible,key=lambda row:(row['metrics']['ttft_p99'],row['metrics']['ttft_mean']))
        save(demo.root/'tail-selected.json',selected)
        print('COMPLETE '+str(demo.root),flush=True)
    finally:demo.cleanup()


if __name__=='__main__':main()
