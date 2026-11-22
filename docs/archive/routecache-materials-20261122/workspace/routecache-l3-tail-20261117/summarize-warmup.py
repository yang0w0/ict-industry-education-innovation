"""Audit a frozen C32 startup-warmup pair without dropping startup samples."""
import argparse
import json
import math
from pathlib import Path
import runpy
import statistics

def summarize(root):
    root=Path(root)
    read=lambda p:json.loads(p.read_text(encoding='utf-8'))
    result=read(root/'results.json');ended=read(root/'runtime-ended.json');manifest=read(root/'manifest.json')
    assert result['complete'] and ended['complete'] and ended['global_lease_released']
    runpy.run_path(str(root/'campaign.py'))['verify'](manifest)
    assert read(root/'configs/C32A.json')==read(root/'configs/C32B.json')
    def stats(values):
        values=sorted(values);n=len(values)
        return dict(n=n,mean=statistics.mean(values),p50=values[math.ceil(.5*n)-1],
                    p95=values[math.ceil(.95*n)-1],p99=values[math.ceil(.99*n)-1],max=values[-1])
    arms=[]
    for a in result['timed']:
        p=root/'runs'/a['name'];rows=read(p/'requests-audited.json')
        assert a['measurement_integrity'] and a['status']=='PASS'
        assert all(r['truth_correct'] and r['success'] for r in rows)
        assert all('exit_code' in c and not c.get('cleanup_error') for c in read(p/'closures.json'))
        args=read(p/'reranker-runtime-observed.json')['args']
        assert [int(args[args.index(flag)+1]) for flag in ['-t','-tb','-np']]==[16,16,16]
        cache=read(p/'cache-after.json')['body']['semantic_l3']
        hits=[r for r in rows if r['cached']]
        assert all(r['cache_layer']=='L3' for r in hits)
        began=min(r['start_ns'] for r in rows)
        warm=read(p/'reranker-startup-warmup.json') if (p/'reranker-startup-warmup.json').exists() else None
        if a['candidate']:assert warm and warm['ready'] and warm['requests']==85 and warm['cache_writes']==0
        else:assert warm is None
        arms.append(dict(name=a['name'],candidate=a['candidate'],requests=a['requests'],errors=a['errors'],
            hit_ttft_ms=stats([r['raw_ttft_ms'] for r in hits]),all_ttft_ms=a['raw_wire_ttft_ms'],
            all_tpot_ms=a['all']['tpot_ms'],rps=a['native_request_rps'],reuse=a['reuse_quality'],
            repeat_hit_rate=a['reuse_quality']['repeat_correct_hits']/a['cohort_counts']['REPEAT'],
            semantic_failures=cache['failures'],semantic_timeouts=cache['timeouts'],
            warmup_seconds=warm['elapsed_seconds'] if warm else 0,
            slowest_hits=[dict(sequence=r['sequence'],start_seconds=(r['start_ns']-began)/1e9,ttft_ms=r['raw_ttft_ms'])
                          for r in sorted(hits,key=lambda r:r['raw_ttft_ms'],reverse=True)[:10]]))
    controls=[]
    for a in result['controls']:
        p=root/'runs'/a['name'];rows=read(p/'controls-results.json')
        assert all('exit_code' in c and not c.get('cleanup_error') for c in read(p/'closures.json'))
        controls.append(dict(name=a['name'],cases=len(rows),correct=sum(r['correct'] for r in rows),
            wrong_reuse=sum(r.get('cached',False) and not r['correct'] for r in rows),
            positive_hits=sum(r.get('cached',False) for r in rows if r['kind']=='positive')))
    b=next(a for a in arms if not a['candidate']);c=next(a for a in arms if a['candidate'])
    report=dict(arms=arms,controls=controls,source_binary_and_gateway_config_unchanged=True,
        hit_p99_reduction_pct=(1-c['hit_ttft_ms']['p99']/b['hit_ttft_ms']['p99'])*100,
        hit_mean_reduction_pct=(1-c['hit_ttft_ms']['mean']/b['hit_ttft_ms']['mean'])*100,
        all_ttft_p99_reduction_pct=(1-c['all_ttft_ms']['p99']/b['all_ttft_ms']['p99'])*100,
        all_tpot_mean_reduction_pct=(1-c['all_tpot_ms']['mean']/b['all_tpot_ms']['mean'])*100,
        rps_change_pct=(c['rps']/b['rps']-1)*100,
        scope='Each C32/60 seconds, same gateway and real local L3, independent truth Mock generation; no server deployment')
    (root/'comparison.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False))
    return report

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('root')
    summarize(parser.parse_args().root)
