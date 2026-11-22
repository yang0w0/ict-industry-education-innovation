"""Bounded predeclared CPU-thread comparison, with all score outputs preserved."""
import argparse
import json
import statistics
import harness as h

parser=argparse.ArgumentParser();parser.add_argument('--t4',required=True);parser.add_argument('--t8',required=True)
args=parser.parse_args();folders={4:h.OUT/args.t4,8:h.OUT/args.t8};summaries={};scores={};files={}
for threads,folder in folders.items():
    summary=json.loads((folder/'summary.json').read_text(encoding='utf-8'));assert summary['threads']==threads and summary['all_requests_valid']
    summaries[threads]=summary;scores[threads]={}
    for concurrency in (1,16):
        for repeat in (1,2):
            path=folder/f'c{concurrency}-r{repeat}.json';value=json.loads(path.read_text(encoding='utf-8'));files[str(path)]=h.sha(path)
            assert value['requests']==50 and value['peak']<=concurrency
            for row in value['records']:
                assert row['valid'] and row['http_status']==200
                scores[threads][concurrency,repeat,row['record_id']]=row['scores']
    files[str(folder/'summary.json')]=h.sha(folder/'summary.json')
assert scores[4].keys()==scores[8].keys()
drift=max(abs(scores[4][key][index]-scores[8][key][index]) for key in scores[4] for index in ('0','1'))
def aggregate(threads,concurrency,field,stat=None):
    values=[row[field][stat] if stat else row[field] for row in summaries[threads]['phases'] if row['concurrency']==concurrency]
    return statistics.median(values)
throughput={t:aggregate(t,16,'rps') for t in folders};latency={t:aggregate(t,1,'latency_ms','p95') for t in folders}
qualifies=drift<=.0001 and throughput[8]>=throughput[4]*1.05 and latency[8]<=latency[4]*1.05
selected=8 if qualifies else 4
out=h.OUT/'epoch-v5/provider-selection.json';assert not out.exists()
h.save(out,dict(rerank_threads=selected,embedding_threads=4,all_gpu_layers=0,score_max_absolute_drift=drift,
    throughput_c16_median=throughput,latency_c1_p95_median_ms=latency,eight_thread_gate_passed=qualifies,
    rule='8 only if score drift<=1e-4, C16 median RPS>=4thread*1.05, C1 median P95<=4thread*1.05; otherwise keep4',
    evidence_sha256=files,scope='Exposed50pairs/2rounds, CPU-only helper models; not universal optimality or A100/Qwen inference.'))
print(json.dumps(dict(selected_threads=selected,throughput=throughput,latency=latency,score_drift=drift)))
