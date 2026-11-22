"""Audit explicit SSE errors too, beyond valid JSON/DONE and native success."""
import collections
import argparse
import csv
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
def inspect(raw):
    c=collections.Counter(); reasons=collections.Counter(); done=0
    if raw.get('error'):
        c['request_error']=1
        if 'timeout' in str(raw['error']).lower() or 'timed out' in str(raw['error']).lower():c['timeout']=1
    if raw.get('status')!=200:c['HTTP_error']=1
    for event in raw.get('responses',[]):
        for packet in event.get('packets',[]):
            value=packet.get('value')
            if value=='[DONE]':
                done+=1
                continue
            if done:c['data_after_DONE']+=1
            try:body=json.loads(value)
            except (ValueError,TypeError):c['invalid_JSON']+=1;continue
            if not isinstance(body,dict):c['non_object_JSON']+=1;continue
            if body.get('error') is not None or body.get('type')=='error':c['error_envelope']+=1
            choices=body.get('choices',[])
            if not isinstance(choices,list):c['invalid_choices']+=1;continue
            for choice in choices:
                if not isinstance(choice,dict):c['invalid_choice']+=1;continue
                if choice.get('error') is not None:c['choice_error']+=1
                reason=choice.get('finish_reason')
                if reason is not None:
                    reasons[str(reason)]+=1
                    if reason not in ('stop','length','tool_calls','function_call','content_filter'):c['error_or_unknown_finish_reason']+=1
    if done!=1:c['DONE_count_not_one']=1
    if not reasons:c['missing_finish_reason']=1
    return c,reasons

assert inspect(dict(status=200,responses=[dict(packets=[dict(value='{"error":{"message":"upstream failed"}}'),dict(value='[DONE]')])]))[0]['error_envelope']==1
assert inspect(dict(status=200,responses=[dict(packets=[dict(value='[DONE]'),dict(value='[DONE]')])]))[0]['DONE_count_not_one']==1
assert not inspect(dict(status=200,responses=[dict(packets=[dict(value='{"choices":[{"finish_reason":"stop"}]}'),dict(value='[DONE]')])]))[0]

ap=argparse.ArgumentParser();ap.add_argument('--history-only',action='store_true');args=ap.parse_args()
history=ROOT.parent/'l3-retrieval-opt-20261111-01/aiperf-full-c32-2round-20261113-03'
if args.history_only:
    summary=json.loads((ROOT/'analysis/historical/summary.json').read_text('utf-8-sig'))
    table=[dict(batch=history.name,arm=rnd,face=face,n=str(summary[rnd][face]['n'])) for rnd in ('r1','r2') for face in ('baseline','gateway')]
else:table=list(csv.DictReader((ROOT/'analysis/ARMS.csv').open(encoding='utf-8-sig')))
result=[];total=collections.Counter();all_reasons=collections.Counter()
for arm in table:
    folder=history/arm['arm'] if args.history_only else ROOT/'runs'/arm['batch']/arm['arm']
    path=folder/arm['face']/'aiperf/profile_export_raw.jsonl'
    h=hashlib.sha256();ids=set();counts=collections.Counter();reasons=collections.Counter();bad=[]
    start=path.stat()
    with path.open('rb') as f:
        for line in f:
            h.update(line);raw=json.loads(line)
            rid=raw['metadata']['x_request_id']
            assert rid not in ids,(path,rid)
            ids.add(rid)
            c,rs=inspect(raw);counts.update(c);reasons.update(rs)
            if c:bad.append(dict(client_id=rid,counts=dict(c)))
    end=path.stat()
    assert (start.st_mtime_ns,start.st_size)==(end.st_mtime_ns,end.st_size)
    assert len(ids)==int(float(arm['n']))
    total.update(counts);all_reasons.update(reasons)
    result.append(dict(batch=arm['batch'],arm=arm['arm'],face=arm['face'],n=len(ids),
        counts=dict(counts),finish_reasons=dict(reasons),bad_requests=bad,
        source=str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path),source_sha256=h.hexdigest()))
output=dict(status='PASS' if not total else 'FAIL',scope=f'{len(result)} completed native arms; heterogeneous policies are not pooled for performance',
    n=sum(x['n'] for x in result),counts=dict(total),finish_reasons=dict(all_reasons),arms=result,
    counterexample_checks='explicit JSON error, duplicate DONE, valid stop+DONE',
    limits='Transport/raw envelope/terminal audit only; no claim Mock MISS answers satisfy LLM GT or remote cancellation acknowledgements.')
out=ROOT/('analysis/historical/wire-error-audit.json' if args.history_only else 'analysis/wire-error-audit.json')
out.write_text(json.dumps(output,indent=2),encoding='utf-8')
print(json.dumps({k:v for k,v in output.items() if k!='arms'}))
assert not total, 'Retain exact bad request IDs and original records'
