"""Offline necessary repeat opportunities from real historical HTTP timelines."""
import hashlib
import json
from pathlib import Path

r=Path(__file__).resolve().parent
read=lambda p:json.loads(p.read_text(encoding='utf-8-sig'))
sha=lambda raw:hashlib.sha256(raw).hexdigest()
targets=[('guard-publication-wait-01','01-G0'),('guard-publication-wait-02','01-guard'),('guard-publication-wait-02','02-retention-guard'),('guard-publication-wait-03','01-retention-wait-guard')]
cached={};reports=[]
for batch,name in targets:
    root=r/'service'/batch;arm=root/name
    if batch not in cached:
        raw=(root/'inputs.jsonl').read_bytes();inputs=[]
        for line in raw.splitlines():
            row=json.loads(line);payload=dict(row['payload']);payload.pop('stream',None)
            identity=sha(json.dumps(payload,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode('utf-8'))
            inputs.append((row['session_id'],identity))
        cached[batch]=(inputs,sha(raw))
    inputs,input_sha=cached[batch]
    path=arm/'gateway/requests-audited.json';raw=path.read_bytes();rows=json.loads(raw)
    rows=sorted(rows,key=lambda row:(row['http_start_perf_ns'],row['sequence']))
    earlier_end={};seen=set();repeated=0;bounds={100:0,500:0};overlap=0;gaps=[]
    for row in rows:
        seq=row['sequence'];sid,identity=inputs[seq]
        assert sid==row['session_id'],'Audited sequence does not identify actual submitted input'
        start,end=row['http_start_perf_ns'],row['http_end_perf_ns'];assert end>=start
        if identity in seen:
            repeated+=1;gap=(start-earlier_end[identity])/1e6;gaps.append(gap)
            if gap<0:overlap+=1
            for ttl in bounds:bounds[ttl]+=gap<=ttl
        seen.add(identity);earlier_end[identity]=max(earlier_end.get(identity,0),end)
    protocol=read(root/'protocol.json');manifest=read(arm/'manifest.json')
    reports.append(dict(batch=batch,arm=name,partition=protocol['partition'],requests=len(rows),unique_payload_identities=len(seen),
        repeated_in_business_stream=repeated,prior_HTTP_completion_within_100ms_or_overlapping=bounds[100],
        prior_HTTP_completion_within_500ms_or_overlapping=bounds[500],overlapping_same_identity=overlap,
        min_revisit_after_prior_end_ms=min(gaps) if gaps else None,max_observed_sequence=max(x['sequence'] for x in rows),
        input_file_sha256=input_sha,audited_requests_sha256=sha(raw),gateway_sha256=manifest['gateway_sha256']))
out=r/'analysis/memo-historical-revisit-v12-01';out.mkdir(exist_ok=False)
result=dict(status='HISTORICAL_OBSERVED_HTTP_IDENTITY_TIMELINES_NOT_CURRENT_V12_MEMO_RESULTS',arms=reports,
    identity='Canonical entire submitted payload except constant stream; model/messages/generation fields retained. Fixed scope/revision assumed within each archived arm. Not fabricated Go fingerprint bytes.',
    bound='Any prior decision completed no later than its HTTP end. Prior end earlier than now-TTL rules out a still-live decision from that business request. Overlap/proximity only gives a loose necessary-opportunity upper bound; no actual memo hit/RPC/CPU claim.',
    limits=['Historical dispatch/source only. Never infer current v12 throughput, memo hit rate or optimum.',
        'Startup/preheat lookups are outside these business request files and remain UNKNOWN.',
        'L1/L2, policy eligibility, actual decision-completion time, singleflight and publication invalidation can further reduce opportunity.',
        'No service, Go, private blind questions/GT or original dataset modification.'])
(out/'SUMMARY.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
(out/'runner.py').write_bytes(Path(__file__).read_bytes())
print(json.dumps(reports,ensure_ascii=True))
