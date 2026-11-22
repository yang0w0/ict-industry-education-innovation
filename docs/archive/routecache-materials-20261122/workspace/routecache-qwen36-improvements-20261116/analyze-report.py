"""Recompute attribution from immutable evidence, excluding seed requests."""
import argparse
import collections
import hashlib
import json
import math
from pathlib import Path
import statistics
import zipfile


def percentile(values, p=.99):
    values = sorted(values)
    if not values:
        return None
    pos = (len(values)-1)*p
    lo = int(pos)
    return values[lo]+(values[min(lo+1,len(values)-1)]-values[lo])*(pos-lo)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('evidence', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    report = {'evidence_sha256': hashlib.sha256(args.evidence.read_bytes()).hexdigest(),
              'scope': 'single historical windows; no causal paired-performance claim', 'windows': []}
    with zipfile.ZipFile(args.evidence) as z:
        for concurrency in [32,64,128,256,512,1024]:
            tag = f'C{concurrency}-G'
            rows = [json.loads(s) for s in z.read(tag+'/requests-audited.jsonl').decode().splitlines()]
            baseline = [json.loads(s) for s in z.read(f'C{concurrency}-D/requests-audited.jsonl').decode().splitlines()]
            ids = {r['request_id'] for r in rows}
            logs = {}
            for line in z.read(tag+'/gateway.log').decode().splitlines():
                try:
                    entry = json.loads(line)
                except ValueError:
                    continue
                if entry.get('msg') == 'request' and entry.get('request_id') in ids:
                    logs[entry['request_id']] = entry
            assert len(logs) == len(rows)
            seeds = {r['intent_id']: r for r in json.loads(z.read(tag+'/cache-seeds.json'))}
            hits = [r for r in rows if r['cache_status'] == 'HIT']
            generated = [r for r in rows if r['cache_status'] != 'HIT']
            tail = sorted(rows,key=lambda r:r['ttft_ms'],reverse=True)[:math.ceil(len(rows)*.01)]
            stages = {}
            for phase in ['embedding','vector','rerank']:
                stages[phase] = {}
                for key in ['caller_ns','gate_wait_ns','work_ns']:
                    values = [logs[r['request_id']].get('semantic_observation',{}).get(phase,{}).get(key) for r in hits]
                    values = [v/1e6 for v in values if v is not None]
                    stages[phase][key] = {'n':len(values),'mean_ms':statistics.fmean(values) if values else None,'p99_ms':percentile(values)}
            dmap = {r['payload_sha256']:r for r in baseline}
            common = [r for r in rows if r['payload_sha256'] in dmap]
            seed_match = sum(r['answer_sha256'] == hashlib.sha256(seeds[r['intent_id']]['answer'].encode()).hexdigest() for r in hits)
            report['windows'].append({
                'concurrency':concurrency,'gateway_requests':len(rows),'baseline_requests':len(baseline),
                'wrong_seeds':sum(r['oracle_ok'] is False for r in seeds.values()),'seed_count':len(seeds),
                'hit_count':len(hits),'wrong_cache_hits':sum(r['oracle_ok'] is False for r in hits),
                'cache_hit_exact_seed_answer_matches':seed_match,
                'new_cache_hits':sum(r['kind']=='new' for r in hits),
                'hit_ttft_p99_ms':percentile([r['ttft_ms'] for r in hits]),
                'generation_ttft_p99_ms':percentile([r['ttft_ms'] for r in generated]),
                'tail_requests':len(tail),'tail_cache_hits':sum(r['cache_status']=='HIT' for r in tail),
                'semantic_admission_rejections':sum(r['kind']=='semantic' and logs[r['request_id']].get('semantic_reason')=='stage2_admission_rejected' for r in rows),
                'new_admission_rejections':sum(r['kind']=='new' and logs[r['request_id']].get('semantic_reason')=='stage2_admission_rejected' for r in rows),
                'baseline_generation_tpot_mean_ms':statistics.fmean(r['delivery_tpot_ms'] for r in baseline),
                'gateway_generation_tpot_mean_ms':statistics.fmean(r['delivery_tpot_ms'] for r in generated),
                'common_payload_count':len(common),
                'common_payload_quality':dict(collections.Counter(
                    ('D_correct' if dmap[r['payload_sha256']]['oracle_ok'] else 'D_wrong')+'_'+
                    ('G_correct' if r['oracle_ok'] else 'G_wrong') for r in common)),
                'hit_stages':stages,
            })
    report['wrong_cache_hits_total'] = sum(w['wrong_cache_hits'] for w in report['windows'])
    args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k!='windows'}))
    for row in report['windows']:
        print(json.dumps({k:v for k,v in row.items() if k!='hit_stages'}))


if __name__ == '__main__':
    main()
