import hashlib,json,math,statistics
from pathlib import Path
root=Path(__file__).resolve().parent
frozen=json.loads((root/'frozen-workload.json').read_text(encoding='utf-8'))
def stats(rows):
    if not rows:return None
    values=sorted(r['elapsed_ms'] for r in rows)
    return {'count':len(rows),'mean_ms':statistics.mean(values),'p50_ms':values[math.ceil(len(values)*.50)-1],'p99_ms':values[math.ceil(len(values)*.99)-1]}
results=[]
raw_by_label={}
for label in ['v1-legacy','v2-priority','v3-service']:
    paths=sorted(root.glob('*-'+label))
    if len(paths)!=1:raise RuntimeError(f'expected one sealed run for {label}: {paths}')
    folder=paths[0]
    receipt=json.loads((folder/'receipt.json').read_text(encoding='utf-8'))
    summary=json.loads((folder/'summary.json').read_text(encoding='utf-8'))
    raw=(folder/'requests.jsonl').read_bytes()
    rows=[json.loads(line) for line in raw.splitlines()]
    assert receipt['exit_code']==0 and summary['passed'] and receipt['frozen_workload']==frozen
    assert [r['id'] for r in rows]==list(range(1,len(rows)+1))
    assert all(not r.get('error') and 0<=r['start_ns']<60_000_000_000 and r['finish_ns']>r['start_ns'] for r in rows)
    assert all(r['embedding']['rpc_done'] and r['embedding']['rpc_started'] for r in rows)
    assert all(r['rerank']['rpc_done'] and r['rerank']['rpc_started'] for r in rows if r['id']%2)
    assert sum(r['finish_ns']<=60_000_000_000 for r in rows)==summary['successful_in_window']
    active=peak=0
    for _,delta in sorted((n,d) for r in rows for n,d in [(r['start_ns'],1),(r['finish_ns'],-1)]):
        active+=delta;peak=max(peak,active)
    assert active==0 and peak==64
    grouped={name:stats([r for r in rows if r['id']%2==kind]) for name,kind in [('embedding_only',0),('embedding_rerank',1)]}
    raw_by_label[label]=rows
    results.append({'label':label,'folder':folder.name,'summary':summary,'groups':grouped,'requests_sha256':hashlib.sha256(raw).hexdigest(),'observed_peak_concurrency':peak})
paired_count=min(map(len,raw_by_label.values()))
paired={label:stats(rows[:paired_count]) for label,rows in raw_by_label.items()}
baseline=results[1]['summary']; candidate=results[2]['summary']
comparison={'workload':frozen,'runs':results,'paired_common_input_ids':paired_count,'paired_workflow_latency':paired,
            'v3_vs_v2':{'p99_reduction_pct':100*(1-candidate['p99_workflow_ms']/baseline['p99_workflow_ms']),
                        'completed_qps_change_pct':100*(candidate['completed_qps_in_window']/baseline['completed_qps_in_window']-1)},
            'limits':'one 60-second window per version, fixed serial order, simulated model services, module-only; no gateway TTFT/TPOT or real-model quality/performance claim'}
(root/'comparison.json').write_text(json.dumps(comparison,indent=2),encoding='utf-8')
for r in results:
    s=r['summary']
    print(json.dumps({'label':r['label'],'qps':s['completed_qps_in_window'],'p99_ms':s['p99_workflow_ms'],'groups':r['groups']},ensure_ascii=True))
print(json.dumps(comparison['v3_vs_v2']))
