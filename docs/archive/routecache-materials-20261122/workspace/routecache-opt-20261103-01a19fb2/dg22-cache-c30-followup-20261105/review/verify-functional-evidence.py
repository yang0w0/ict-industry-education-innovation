"""Independent raw functional evidence verification, without network/services.

Recomputes SSE content, complete values, seven scope hashes, selected point,
replay bytes and temporal validity. Never trusts source_correct as its proof.
All report bytes share the bootstrap's recounted four-MiB metadata allowance.
"""
from pathlib import Path
from collections import Counter
import argparse
import base64
import csv
import gzip
import hashlib
import importlib.util
import io
import json
import math
import sys

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
TASK=HERE.parent
BASE=TASK.parent
SCOPES=('tenant_scope','model_scope','revision_scope','knowledge_scope','prompt_scope','constraint_scope','extra_scope')


def sha(raw):return hashlib.sha256(raw).hexdigest()
def canonical(value,sort=True):
    def numeric(v):
        if isinstance(v,float) and v.is_integer():return int(v)
        if isinstance(v,dict):return {k:numeric(x) for k,x in v.items()}
        if isinstance(v,list):return [numeric(x) for x in v]
        return v
    s=json.dumps(numeric(value),ensure_ascii=False,sort_keys=sort,separators=(',',':'),allow_nan=False)
    return s.replace('&','\\u0026').replace('<','\\u003c').replace('>','\\u003e').replace('\u2028','\\u2028').replace('\u2029','\\u2029').encode('utf-8')
def digest_text(value):return sha(value.encode('utf-8'))[:32]
def read(path):return json.loads(Path(path).read_text('utf-8'))
def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m


def records(path,max_count,limit=2*1024**2):
    """Read full gzip members through EOF/CRC; retain exact JSON-line digest."""
    result=[]
    with gzip.open(path,'rb') as stream:
        while raw:=stream.readline(limit+2):
            if len(raw)>limit+1 or not raw.endswith(b'\n'):raise ValueError('oversized/incomplete JSONL record')
            body=raw[:-1]
            obj=json.loads(body)
            if not isinstance(obj,dict):raise ValueError('JSONL record must be object')
            result.append((obj,sha(body)))
            if len(result)>max_count:raise ValueError('record population exceeds frozen bound')
    return result


def decode_sse(text):
    if len(text.encode('utf-8'))>64*1024:raise ValueError('Mock SSE exceeds frozen64KiB bound')
    done=finishes=0;content=[];identity=model=created=usage=None;finish=None
    for line in text.splitlines():
        if line.startswith('event:') and 'error' in line.lower():raise ValueError('SSE error event')
        if not line.startswith('data:'):continue
        if done:raise ValueError('SSE data after DONE')
        value=line[5:].strip()
        if value=='[DONE]':done+=1;continue
        item=json.loads(value)
        if item.get('error') is not None:raise ValueError('SSE error payload')
        identity=item.get('id',identity);model=item.get('model',model);created=item.get('created',created)
        if item.get('usage') is not None:usage=item['usage']
        for c in item.get('choices',[]):
            if c.get('finish_reason') is not None:finishes+=1;finish=c['finish_reason']
            text=(c.get('delta') or {}).get('content')
            if text is not None:
                if not isinstance(text,str):raise ValueError('nontext SSE content')
                content.append(text)
    if done!=1 or finishes!=1 or finish!='stop' or not ''.join(content) or not isinstance(usage,dict):raise ValueError('incomplete SSE')
    a,b,c=(usage.get(k) for k in ('prompt_tokens','completion_tokens','total_tokens'))
    if any(type(x) is not int for x in (a,b,c)) or a<=0 or b<=0 or c!=a+b:raise ValueError('invalid SSE usage')
    if not identity or not model:raise ValueError('missing actual response identity')
    value={'id':identity,'object':'chat.completion','created':created,'model':model,
           'choices':[{'index':0,'message':{'role':'assistant','content':''.join(content)},'finish_reason':finish}],'usage':usage}
    return value


def generation_params(body):
    # Public GenerationParams field order and nil semantics; this harness uses
    # no tools/stops/long-tail generation parameters. Unexpected ones fail shut.
    allowed={'model','messages','stream','temperature','max_tokens'}
    if set(body)-allowed:raise ValueError('unexpected generation fields require explicit scope decoder')
    return {'Temperature':body.get('temperature'),'TopP':None,'MaxTokens':body.get('max_tokens'),
            'Stop':None,'PresencePenalty':None,'FrequencyPenalty':None,'Seed':None,
            'Tools':None,'ResponseFormat':None,'N':None,'Extra':None}


def expected_scopes(body,tenant,revision,extra,knowledge):
    messages=body.get('messages')
    if not isinstance(messages,list) or len(messages)!=1 or messages[0].get('role')!='user':
        raise ValueError('HIT applicability requires the frozen single-user/no-history shape')
    p=generation_params(body)
    return {'tenant_scope':digest_text(tenant),'model_scope':digest_text(body['model']),
            'revision_scope':digest_text(revision),'knowledge_scope':digest_text(knowledge),
            'prompt_scope':digest_text(''),'constraint_scope':sha(canonical(p,sort=False))[:32],
            'extra_scope':sha(canonical(extra))[:32]}


def validate_mock_record(row):
    if row.get('actual_Do_calls')!=1 or row.get('http_status')!=200:raise ValueError('Mock request did not complete successfully')
    if row['complete_unix_ns']<=row['start_unix_ns']:raise ValueError('reversed actual source completion clock')
    raw=row['response_sse'].encode('utf-8')
    if sha(raw)!=row['sse_sha256']:raise ValueError('raw Mock SSE hash mismatch')
    value=decode_sse(row['response_sse'])
    return value


def mock_reference(record,mocks):
    index=record.get('mock_log_record_index')
    if type(index) is not int or not 1<=index<=len(mocks):raise ValueError('missing/out-of-range raw Mock record reference')
    raw,digest=mocks[index-1]
    if digest!=record.get('mock_log_record_sha256'):raise ValueError('raw Mock JSON-line hash mismatch')
    return raw,validate_mock_record(raw)


def source_rows(go,protocol,mocks):
    visible=read(go/'prime-visible-snapshot.json')
    points=visible['qdrant']['result']['points']
    sources=visible['source_requests']
    if len(points)!=4 or len(sources)!=4:raise ValueError('four actual source points required')
    by_question={p['payload']['question']:p for p in points}
    if set(by_question)!=set(protocol['prime_questions']):raise ValueError('source question population changed')
    result={}
    for s in sources:
        body=json.loads(s['raw_client_body']);q=body['messages'][0]['content']
        if q!=s['question'] or q not in by_question:raise ValueError('prime raw question mismatch')
        raw_mock,value=mock_reference(s,mocks)
        forwarded=json.loads(raw_mock['request_body']);expected=dict(body);expected['model']=protocol['backend_model']
        if forwarded!=expected:raise ValueError('actual Mock request differs beyond original backend-model rewrite')
        if raw_mock['complete_unix_ns']>=visible['observed_unix_ns']:raise ValueError('source response follows recorded pre-query visibility')
        point=by_question[q];payload=point['payload'];raw=base64.b64decode(payload['value'],validate=True)
        if json.loads(raw)!=value:raise ValueError('persisted source value differs from independent raw SSE reconstruction')
        if sha(raw)!=s['complete_value_sha256']:raise ValueError('source full value hash mismatch')
        content=value['choices'][0]['message']['content']
        if sha(content.encode('utf-8'))!=s['content_sha256']:raise ValueError('source content digest mismatch')
        scopes=expected_scopes(body,protocol['tenant'],protocol['model_revision'],protocol['extra'],protocol['semantic_options']['KnowledgeRevision'])
        if {k:payload.get(k) for k in SCOPES}!=scopes:raise ValueError('source seven-scope mismatch')
        vector=point.get('vector')
        if not isinstance(vector,list) or len(vector)!=512 or any(type(v) not in (int,float) or not math.isfinite(v) for v in vector):raise ValueError('actual source vector missing/invalid')
        if not payload['stored_at']*10**9<=visible['observed_unix_ns']<payload['expires_at']*10**9:raise ValueError('source TTL invalid at visibility snapshot')
        if payload.get('slots')!=s['parsed_slots']:raise ValueError('recorded prime slots differ from actual persisted profile')
        result[str(point['id'])]={'question':q,'value_sha256':sha(raw),'content_sha256':s['content_sha256'],
            'scopes':scopes,'stored_at_ns':payload['stored_at']*10**9,'expires_at_ns':payload['expires_at']*10**9,
            'visible_at_ns':visible['observed_unix_ns'],'embedding_model_question':s['embedding_model_question'],
            'parsed_slots':s['parsed_slots'],'vector_sha256':sha(canonical(vector)),'actual_stored_vector':vector,
            'raw_client_body':body,'raw_value':raw,'point_id':str(point['id'])}
    return result


def verify_variant(variant_dir,protocol_path):
    variant_dir=Path(variant_dir);go=variant_dir/'go';protocol=read(protocol_path)
    if sum(p.stat().st_size for p in go.rglob('*') if p.is_file())>24*1024**2:raise ValueError('Go encoded files exceed24MiB')
    summary=read(go/'summary.json')
    if summary.get('complete') is not True or summary.get('first_failure')!='':raise ValueError('functional action incomplete')
    mocks=records(go/'mock-http.jsonl.gz',569)
    if len(mocks)!=summary['actual_Mock_Do_calls']:raise ValueError('actual Mock record denominator mismatch')
    for row,_ in mocks:validate_mock_record(row)
    sources=source_rows(go,protocol,mocks)
    word=load('_offline_finite_wording',BASE/'dg22-cache-c30-20261105/audit/audit_missing.py')
    grammar=word.grammar_read()
    expected=protocol['opportunities']+protocol['hard_negatives']
    rows=records(go/'requests.jsonl.gz',565)
    if len(rows)!=565 or len(expected)!=565:raise ValueError('544/21 complete population missing')
    used_refs=[];results=[]
    for i,((row,_),case) in enumerate(zip(rows,expected,strict=True)):
        phase='opportunity' if i<544 else 'hard_negative'
        if row['phase']!=phase or row['query']!=case['query'] or row['input_id']!=case['input_id']:raise ValueError('functional request order or population changed')
        if row.get('query_answer_stored') is not False:raise ValueError('formal query answer stored')
        body=json.loads(row['raw_client_body'])
        if body['messages'][-1]['content']!=case['query']:raise ValueError('actual query body text differs')
        if json.loads(row['normalized_messages'])!=body['messages']:raise ValueError('normalization altered request messages')
        item={'phase':phase,'index':i,'input_id':case['input_id'],'query_sha256':sha(case['query'].encode('utf-8')),
              'HIT':row['semantic_hit'],'actual_Do':row['actual_Mock_Do_calls'],'verdict':'ORIGIN'}
        if row['semantic_hit']:
            if phase=='hard_negative' or row['actual_Mock_Do_calls']!=0:raise ValueError('hard-negative HIT or HIT backend Do')
            stages=row['trace'];selected=next(s for s in stages if s.get('stage')=='source_selected')
            sid=str(selected['actual_point_id'])
            if sid not in sources:raise ValueError('selected source is not a pre-query actual point')
            source=sources[sid]
            if source['question']!=case['source_question']:raise ValueError('selected question conflicts with audited source')
            q=word.decompose(case['query'],grammar)
            family=next((k for k,v in word.PRIME_TEXT.items() if v==source['question']),None)
            if q is None or q['family']!=family:raise ValueError('full raw query/source semantic fields not independently equivalent')
            scopes=expected_scopes(body,protocol['tenant'],protocol['model_revision'],row['extra'],protocol['semantic_options']['KnowledgeRevision'])
            if source['scopes']!=scopes or selected['query_scopes']!=scopes or selected['selected_scopes']!=scopes or row['query_scopes']!=scopes:raise ValueError('HIT seven-scope mismatch')
            replay=base64.b64decode(row['replayed_value_base64'],validate=True)
            if replay!=source['raw_value'] or sha(replay)!=row['replayed_value_sha256'] or sha(replay)!=selected['value_sha256']:raise ValueError('actual replay differs from selected persisted source')
            if not source['visible_at_ns']<row['lookup_started_unix_ns']<=row['lookup_finished_unix_ns']<source['expires_at_ns']:raise ValueError('source visibility/TTL missing at actual lookup')
            scoring=next(s for s in stages if s.get('stage')=='scoring')
            if (scoring.get('accepted') is not True or str(scoring['top1_id'])!=sid
                or scoring['threshold']!=protocol['semantic_options']['Score']['Threshold']
                or scoring['margin_threshold']!=protocol['semantic_options']['Score']['Margin']
                or scoring['top1_fused']<scoring['threshold'] or scoring['margin']<scoring['margin_threshold']):raise ValueError('actual score/margin gate not proved')
            item.update(verdict='VERIFIED_SAFE_REPLAY',source_point_id=sid,source_question=source['question'],value_sha256=sha(replay),fact_answer_truth='UNKNOWN')
        else:
            if row['actual_Mock_Do_calls']!=1:raise ValueError('MISS lacks its actual Mock Do')
            raw_mock,value=mock_reference(row,mocks)
            expected_forward=dict(body);expected_forward['model']=protocol['backend_model']
            if json.loads(raw_mock['request_body'])!=expected_forward:raise ValueError('MISS raw forwarded body changed')
            used_refs.append(row['mock_log_record_index'])
            item.update(mock_record_index=row['mock_log_record_index'],mock_record_sha256=row['mock_log_record_sha256'])
        results.append(item)
    visible=read(go/'prime-visible-snapshot.json')
    used_refs += [s['mock_log_record_index'] for s in visible['source_requests']]
    if len(used_refs)!=len(set(used_refs)) or set(used_refs)!=set(range(1,len(mocks)+1)):raise ValueError('unused/duplicate/unaccounted actual Mock calls')
    # Read raw real dependency capture through CRC/hash checks, not just Trace.
    rpc=records(go/'dependency-http.jsonl.gz',9216)
    for row,_ in rpc:
        if len(row.get('request_body','').encode('utf-8'))>256*1024 or len(row.get('response_body','').encode('utf-8'))>256*1024:raise ValueError('dependency body exceeds bound')
        if 'request_sha256' in row and sha(row.get('request_body','').encode('utf-8'))!=row['request_sha256']:raise ValueError('dependency request digest mismatch')
        if 'response_sha256' in row and sha(row.get('response_body','').encode('utf-8'))!=row['response_sha256']:raise ValueError('dependency response digest mismatch')
    source_summary=[{k:v for k,v in s.items() if k!='raw_value'} for s in sources.values()]
    return {'schema':'independent_raw_functional_provenance_v1','passed':True,'variant':variant_dir.name,
            'requests':565,'opportunities':544,'hard_negatives':21,'actual_Mock_Do':len(mocks),'actual_dependency_HTTP_records':len(rpc),
            'classifications':dict(Counter(v['verdict'] for v in results)), 'sources':source_summary,
            'new_business_requests':0,'fact_answer_truth':'UNKNOWN: synthetic Mock output',
            'scope':'controlled C1 functionality only; no native/C30 performance or historical closed-loop recovery claim'},results


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--variant-dir',type=Path,required=True)
    parser.add_argument('--protocol',type=Path,required=True);parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    live=args.variant_dir.resolve().parent;output=args.output.resolve()
    if not output.is_relative_to(live/'analysis') or output.exists():raise ValueError('Use a fresh owned LIVE/analysis subdirectory')
    summary,rows=verify_variant(args.variant_dir,args.protocol)
    budget_module=load('_shared_functional_analysis_budget',TASK/'functional/output_budget.py')
    with budget_module.restore_metadata_budget(live/'output-budget.json') as quota:
        output.mkdir(parents=True)
        quota.write_new_bytes(output/'VERIFICATION.json',(json.dumps(summary,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode('utf-8'))
        fields=list(dict.fromkeys(k for row in rows for k in row));csv_out=io.StringIO(newline='')
        writer=csv.DictWriter(csv_out,fieldnames=fields);writer.writeheader();writer.writerows(rows)
        quota.write_new_bytes(output/'requests.csv',csv_out.getvalue().encode('utf-8-sig'))
    print(json.dumps({'passed':True,'variant':summary['variant'],'requests':565,'output':str(output),'new_business_requests':0}))


if __name__=='__main__':main()
