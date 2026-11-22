"""Attach existing completed-Mock stage events by exact Gateway response request ID."""
import argparse
import csv
import gzip
import hashlib
import json
from pathlib import Path

BASE=Path(__file__).resolve().parent


def attach(C):
    root=BASE/'matrix-001';target=root/f'c{C:03d}-pair-independent-review-v1.json'
    result=json.loads(target.read_text('utf-8'))
    path=root/f'batches/c{C:03d}-gateway/native/mock.stderr.log.gz'
    digest=hashlib.sha256(path.read_bytes()).hexdigest()
    with (root/f'report-c{C:03d}/O-requests.csv').open(encoding='utf-8-sig',newline='') as stream:
        cohort=list(csv.DictReader(stream))
    requests={row['response_request_id']:row for row in cohort};assert len(requests)==len(cohort)
    events={};unmatched=0
    with gzip.open(path,'rt',encoding='utf-8') as stream:
        for line in stream:
            offset=line.find('{')
            if offset<0:continue
            event=json.loads(line[offset:])
            if event.get('event')!='mock_request_stages':continue
            request_id=event.get('request_id')
            if request_id not in requests:unmatched+=1;continue
            if request_id in events:raise ValueError('Duplicate Mock stage event for actual request')
            events[request_id]=event
    for tail in result['O_slowest_TTFT_top5']:
        tail['same_request_backend_mock_stages']=events.get(tail['response_request_id'])
    result['existing_backend_stage_evidence']={
        'path':str(path),'sha256':digest,'exact_actual_request_events':len(events),
        'unmatched_events_not_counted_as_scored_requests':unmatched,
        'actual_request_population':len(requests),'MISS_population':sum(r['path']=='MISS' for r in cohort),
        'scope':'Mock-reported per-request relative queue/prefill/first-content/decode/generation events joined by exact response X-Request-Id. Completion events do not provide precise backend arrival/inflight/queue occupancy trajectories.',
        'precise_backend_arrival_rate':None,'actual_backend_inflight_trajectory':None,
        'tail_observed':sum(tail['same_request_backend_mock_stages'] is not None for tail in result['O_slowest_TTFT_top5']),
    }
    assert hashlib.sha256(path.read_bytes()).hexdigest()==digest
    result['source_sha256'][str(path)]=digest
    result['same_request_mock_attachment_source_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    target.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'C':C,'review_sha256':hashlib.sha256(target.read_bytes()).hexdigest(),'mock_events':len(events),
        'tail5':[{'id':t['response_request_id'],'queue_wall_ms':(t['same_request_backend_mock_stages'] or {}).get('queue_wall_ms'),
            'prefill_wall_ms':(t['same_request_backend_mock_stages'] or {}).get('prefill_wall_ms'),
            'decode_wall_ms':(t['same_request_backend_mock_stages'] or {}).get('decode_wall_ms')} for t in result['O_slowest_TTFT_top5']]}))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('concurrency',type=int);attach(parser.parse_args().concurrency)
