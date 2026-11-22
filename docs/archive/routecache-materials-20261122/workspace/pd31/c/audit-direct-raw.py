"""Read-only independent audit of real direct-Mock gzip/raw/CSV/control evidence."""
import argparse
import base64
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
import time


def digest(raw):return hashlib.sha256(raw).hexdigest()
def require(value,reason):
    if not value:raise ValueError(reason)
def canon(value):return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def describe(values):
    ordered=sorted(values)
    return dict(n=len(values),p50=ordered[math.ceil(.5*len(values))-1] if values else None,
                p99=ordered[math.ceil(.99*len(values))-1] if values else None,method='nearest_rank')


def decode_stream(raw):
    text=raw.decode('utf-8').replace('\r\n','\n').replace('\r','\n')
    require(text.endswith('\n\n'),'unterminated SSE')
    identity={};parts=[];usage=None;done=False;finish=None;created=[];empty_roles=0;null_content=0
    for frame in text.split('\n\n'):
        data=[line[5:].removeprefix(' ') for line in frame.splitlines() if line.startswith('data:')]
        if not data:continue
        require(not done,'post-DONE data')
        data='\n'.join(data)
        if data=='[DONE]':done=True;continue
        event=json.loads(data)
        for key in ['id','model']:
            value=event.get(key)
            if value:
                require(key not in identity or identity[key]==value,'stream identity changed')
                identity[key]=value
        if 'created' in event:
            require(type(event['created']) is int,'created type')
            created.append(event['created'])
        for choice in event.get('choices',[]):
            require(choice['index']==0,'multiple choice')
            delta=choice['delta'];role=delta.get('role')
            require(role in (None,'','assistant'),'unexpected nonempty role')
            empty_roles+=role==''
            content=delta.get('content')
            if content is None:null_content+=1
            else:
                require(isinstance(content,str),'nontext body')
                require(not finish or not content,'content after finish')
                parts.append(content)
            if choice.get('finish_reason'):finish=choice['finish_reason']
        if event.get('usage') is not None:
            require(finish,'usage before finish');usage=event['usage']
    require(done and finish and usage is not None and ''.join(parts),'incomplete stream')
    require(all(type(usage.get(k)) is int and usage[k]>=0 for k in ['prompt_tokens','completion_tokens','total_tokens']),'usage types')
    require(usage['prompt_tokens']+usage['completion_tokens']==usage['total_tokens'],'usage conservation')
    return dict(id=identity['id'],model=identity['model'],content=''.join(parts),usage=usage,
                finish_reason=finish,created_observations=created,last_nonzero_created=next((v for v in reversed(created) if v),0),
                empty_role_frames=empty_roles,null_content_frames=null_content)


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--batch',type=Path,required=True);ap.add_argument('--out',type=Path,required=True)
    a=ap.parse_args();root=a.batch;plan=json.loads((root/'frozen-plan.json').read_bytes())
    trace=[json.loads(x) for x in (root/'trace.jsonl').read_bytes().splitlines()];bytrace={x['i']:x for x in trace}
    result=dict(batch=plan['run_id'],original_summary=json.loads((root/'summary.json').read_bytes()),
                independent_raw=True,formal_goal_admission=False,phases={},not_dispatched=[],raw_file_hashes={})
    seen=set()
    for phase in ['warmup','formal']:
        folder=root/phase
        if not (folder/'requests.csv').exists():continue
        rows=list(csv.DictReader((folder/'requests.csv').open(encoding='utf-8-sig',newline='')));byid={int(r['trace_index']):r for r in rows}
        rawfile=folder/'responses.jsonl.gz';indexfile=Path(str(rawfile)+'.index.jsonl');summaryfile=Path(str(rawfile)+'.summary.json')
        summary=json.loads(summaryfile.read_bytes());index=[json.loads(x) for x in indexfile.read_bytes().splitlines()]
        indices={(x['run_id'],x['trace_index'],x['sequence']):x for x in index}
        require(summary['valid'] and summary['error']=='' and all(summary[k] for k in ['closed','gzip_closed','raw_file_closed','index_file_closed']),'raw close failed')
        require(summary['compressed_sha256']==digest(rawfile.read_bytes()) and summary['index_sha256']==digest(indexfile.read_bytes()),'raw/index closed SHA')
        records=[json.loads(x) for x in gzip.open(rawfile,'rb')];require(len(records)==len(indices)==len(rows),'raw/index/CSV count')
        proof=[];ttft=[];tpot=[];lag=[];units=[]
        for record in records:
            key=(record['run_id'],record['trace_index'],record['sequence']);require(key in indices,'raw index reference')
            ix=indices[key];row=byid[record['trace_index']];source=bytrace[record['trace_index']]
            require(record['trace_index'] not in seen,'duplicate request');seen.add(record['trace_index'])
            request=base64.b64decode(record['request_body_base64'],validate=True);entity=base64.b64decode(record['response_entity_base64'],validate=True)
            require(digest(request)==record['request_body_sha256'] and digest(entity)==record['response_entity_sha256'],'entity/request hash')
            require(len(entity)==record['response_entity_bytes']==record['captured_bytes'] and not record['capture_limit_exceeded'] and not record['capture_error'] and not record['response_close_error'],'capture completeness')
            body=json.loads(request);require(body['max_tokens']==512 and body['stream'] is True and body['temperature']==0 and body['messages'][-1]['content']==source['prompt'],'request shape')
            require(record['target_url']==plan['targets'][0]+'/v1/chat/completions','real direct target')
            require(not any(k.lower() in ['x-cache-status','x-cache-layer'] for k in record['response_headers_redacted']),'direct cache header unexpected')
            decoded=decode_stream(entity);u=decoded['usage']['completion_tokens'];require(u==int(row['completion_tokens'])==ix['completion_tokens'],'raw usage mismatch')
            require(ix['terminal_class']==row['terminal_class']=='success' and ix['response_complete'] and ix['output_units_valid'],'success completeness')
            first,last=int(row['first_content_elapsed_ns']),int(row['last_content_elapsed_ns']);require(first==ix['first_content_elapsed_ns'] and last==ix['last_content_elapsed_ns'] and 0<=first<=last,'content ns order')
            ttft.append(first/1e6);units.append(u);lag.append(int(row['dispatch_lag_ns'])/1e6)
            if source['kind']=='novel':tpot.append((last-first)/1e6/(u-1))
            proof.append(dict(global_i=record['trace_index'],raw_status=row['cache_status'],raw_sha256=digest(entity),
                content_identity_usage_sha256=digest(canon({k:decoded[k] for k in ['id','model','content','usage','finish_reason']})),
                created_observations=decoded['created_observations'],M11_last_nonzero_created=decoded['last_nonzero_created'],
                empty_role_frames=decoded['empty_role_frames'],null_content_frames=decoded['null_content_frames'],work_units=u))
        control=json.loads((folder/'requests_control.json').read_bytes());runner=json.loads((folder/'runner-result.json').read_bytes())
        require(control['state']=='FINALIZED' and control['accounting_complete'] and control['outputs_flushed'] and control['granted_after_stop']==0 and runner['child_returncode']==0 and not runner['forced'],'client close')
        result['phases'][phase]=dict(actual=len(rows),first_content_ttft_ms=describe(ttft),NEW_client_generation_window_ms_per_workunit=describe(tpot),
              actual_output_units=sorted(units),dispatch_lateness_ms=describe(lag),raw_proof=sorted(proof,key=lambda x:x['global_i']),
              client_pid=runner['client_pid'],client_exit=runner['child_returncode'])
        for p in folder.iterdir():
            if p.is_file():result['raw_file_hashes'][str(p.relative_to(root))]=digest(p.read_bytes())
    result['not_dispatched']=[r['i'] for r in trace if r['i'] not in seen]
    result['observed_requests']=len(seen);result['raw_audit_passed']=True;result['observed_unix_ns']=time.time_ns()
    result['meaning']='Raw SSE preserves empty role/null nonbody frames and per-frame created. Source-M11 last-nonzero and cache replay fresh-created policies remain distinct; no native cache source is inferred for this direct-only batch.'
    result['audit_source_sha256']=digest(Path(__file__).read_bytes())
    with a.out.open('x',encoding='utf-8') as output:json.dump(result,output,ensure_ascii=False,sort_keys=True,separators=(',',':'))
    print(json.dumps({'batch':plan['run_id'],'raw_audit_passed':True,'observed_requests':len(seen),'not_dispatched':len(result['not_dispatched'])}))


if __name__=='__main__':main()
