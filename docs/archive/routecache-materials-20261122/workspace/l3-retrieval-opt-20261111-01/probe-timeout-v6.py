"""One predeclared C1 diagnostics probe: exactly three repeats, no retries."""
import argparse
import copy
import datetime as dt
import hashlib
import json
from pathlib import Path
import time
import traceback

OUT=Path(__file__).resolve().parent
TARGET='d6c5c5e5-176c-5b34-85a4-dcb847538337'


def read(path):return json.loads(path.read_text(encoding='utf-8-sig'))
def sha(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
def canonical(value):return json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':'))
def digest(value):return hashlib.sha256(canonical(value).encode()).hexdigest()
def save(path,value):
    with path.open('x',encoding='utf-8') as stream:json.dump(value,stream,ensure_ascii=False,indent=2,allow_nan=False)
def require(value,message):
    if not value:raise RuntimeError(message)


def log_segments(logs,offsets,folder,tail=False):
    folder.mkdir(parents=True,exist_ok=False);result={}
    for source in logs:
        size=source.stat().st_size;prior=offsets.get(str(source),0)
        start=max(0,size-16384) if tail else prior if size>=prior else 0
        with source.open('rb') as stream:stream.seek(start);data=stream.read(size-start)
        with (folder/source.name).open('xb') as output:output.write(data)
        result[source.name]=dict(source=str(source),start=start,end=size,bytes=len(data),rotated=size<prior)
        offsets[str(source)]=size
    save(folder/'segments.json',result)
    return result


def numeric_delta(before,after):
    result={}
    for key in set(before)|set(after):
        left=before.get(key);right=after.get(key)
        if isinstance(left,dict) and isinstance(right,dict):
            value=numeric_delta(left,right)
            if value:result[key]=value
        elif type(left) in (int,float) and type(right) in (int,float) and right!=left:result[key]=right-left
    return result


def decode_response(body):
    text=[];done=False
    for line in body.splitlines():
        if not line.startswith('data:'):continue
        packet=line[5:].strip()
        if packet=='[DONE]':done=True;continue
        try:value=json.loads(packet)
        except ValueError:continue
        for choice in value.get('choices',[]):
            content=(choice.get('delta') or {}).get('content')
            if isinstance(content,str):text.append(content)
    return dict(answer=''.join(text),done=done)


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--run',action='store_true');args=parser.parse_args()
    if not args.run:
        print(json.dumps(dict(state='PREPARED_ONLY',business_requests=0,planned_repeats=3,Go_commands=0)));return
    frozen_path=OUT/'epoch-v6/SOURCE-FROZEN.json';frozen=read(frozen_path);binary=OUT/'bin/candidate-v6-gateway.exe'
    config_path=OUT/'epoch-v6/v6-cal-warmoff-quality/config.json';cfg=read(config_path)
    deps_path=OUT/'epoch-v6/dependencies-current.json';deps=read(deps_path)
    require(sha(binary)==frozen['binary_sha256']=='212c51ec9853343fd34cc3c1df64405a77c3ff3f4617b33f28f8307eb046ca4e','wrong frozen reader')
    require(cfg['cache']['read_only'] is True and cfg['cache']['l3']['execution_core']=='legacy' and cfg['cache']['l3']['overlap_upstream'] is False and cfg['cache']['l3']['disable_vector_snapshot_warm'] is True,'probe must preserve actual failed quality mode')
    require(deps['embedding_threads']==deps['rerank_threads']==4 and deps['all_gpu_layers']==0,'providers differ from CPU4/4')
    source_path=OUT/'fresh-v5/heldout-queries.jsonl';matches=[]
    with source_path.open(encoding='utf-8-sig') as source:
        for line in source:
            row=json.loads(line)
            if row['record_id']==TARGET:matches.append(row)
    require(len(matches)==1,'failed source row is not unique');original=matches[0];payload=copy.deepcopy(original['request'])
    require(original.get('tenant_id')=='test-retrieval' and original.get('required_runtime_model_revision')=='opt-r1','unexpected failed source scope')
    stamp=dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    folder=OUT/'epoch-v6/timeout-diagnosis'/('first-repeat-'+stamp);folder.mkdir(parents=True,exist_ok=False)
    inputs={str(path):sha(path) for path in (Path(__file__).resolve(),binary,config_path,deps_path,source_path,frozen_path)}
    save(folder/'PLAN.json',dict(target_record_id=TARGET,requests=3,concurrency=1,retry=False,diagnostics=True,
        config_mode='exact actual failed warmoff-quality config; only diagnostics environment enabled',
        payload_sha256=digest(payload),expected_answer_sha256=hashlib.sha256(original['expected_answer'].encode()).hexdigest(),
        input_sha256=inputs,future_query_reads=0,source_changes=False))
    save(folder/'source-row.json',original)
    logs=sorted(Path(deps['folder']).glob('*.log'));offsets={}
    log_segments(logs,offsets,folder/'providers-before',tail=True)
    import harness as h
    import harness_v6 as v6
    v6.install()
    require(h.count('opt_n11000_v4_hnsw32')==33000,'native point count changed')
    for model in cfg['models']:require(model['cache_revision']=='opt-r1','actual runtime model revision changed')
    gateway=None;records=[]
    try:
        gateway=h.Gateway(folder.relative_to(OUT).as_posix()+'/gateway',copy.deepcopy(cfg),executable=binary,diagnostics=True)
        gateway.wait_index(33000)
        require(sha(gateway.folder/'config.json')==sha(config_path),'probe changed actual failed config')
        save(folder/'cache-initial.json',gateway.stats())
        for index in range(1,4):
            request_folder=folder/f'request-{index:02}';request_folder.mkdir(exist_ok=False)
            before=gateway.stats();save(request_folder/'cache-before.json',before)
            request_id=f'timeout-diag-{stamp}-{index}'
            item=dict(sequence=index,probe_record_id=request_id,source_record_id=TARGET,payload_sha256=digest(payload),client_request_id=request_id)
            began=time.perf_counter_ns()
            try:
                response=gateway.client.post(h.BASE+'/v1/chat/completions',json=copy.deepcopy(payload),headers={'Authorization':'Bearer '+h.KEY,'X-Request-Id':request_id})
                item.update(e2e_ms=(time.perf_counter_ns()-began)/1e6,http_status=response.status_code,response_headers=dict(response.headers),gateway_request_id=response.headers.get('x-request-id'),
                    wire_request_sha256=hashlib.sha256(response.request.content).hexdigest(),wire_request_bytes=len(response.request.content))
                with (request_folder/'response-body.bin').open('xb') as output:output.write(response.content)
                decoded=decode_response(response.text);item.update(decoded,answer_equals_GT=decoded['answer']==original['expected_answer'])
                item['semantic_query_ms']=response.headers.get('x-semantic-query-ms');item['cache_status']=response.headers.get('x-cache-status')
            except Exception as error:
                item.update(e2e_ms=(time.perf_counter_ns()-began)/1e6,error=repr(error),traceback=traceback.format_exc())
            after=gateway.stats();save(request_folder/'cache-after.json',after);save(request_folder/'cache-numeric-delta.json',numeric_delta(before,after))
            try:
                metrics=gateway.client.get(h.BASE+'/metrics');metrics.raise_for_status()
                with (request_folder/'metrics-after.txt').open('x',encoding='utf-8') as output:output.write(metrics.text)
            except Exception as error:item['metrics_error']=repr(error)
            log_segments(logs,offsets,request_folder/'providers-delta')
            require(digest(payload)==digest(original['request']),'probe mutated source request')
            save(request_folder/'request-result.json',item);records.append(item)
        save(folder/'cache-final.json',gateway.stats())
    finally:
        if gateway is not None:gateway.close()
        log_segments(logs,offsets,folder/'providers-final-delta')
        save(folder/'results.json',records)
    require(h.count('opt_n11000_v4_hnsw32')==33000,'native point count changed')
    require(all(sha(Path(name))==expected for name,expected in inputs.items()),'probe immutable input changed')
    ids={item.get('gateway_request_id'):item['sequence'] for item in records if item.get('gateway_request_id')}
    diagnostic_rows=[]
    for raw in (folder/'gateway/gateway.log').read_text(encoding='utf-8-sig',errors='replace').splitlines():
        try:row=json.loads(raw)
        except ValueError:continue
        if row.get('msg')=='request' and row.get('request_id') in ids:
            diagnostic_rows.append(dict(sequence=ids[row['request_id']],**row))
    save(folder/'full-request-diagnostics.json',diagnostic_rows)
    save(folder/'RECEIPT.json',dict(state='PROBE_COMPLETED',business_requests=len(records),planned_requests=3,
        retries=0,diagnostics_joined=len(diagnostic_rows),config_unchanged=True,input_hashes_unchanged=True,
        native_points_before_after=33000,future_query_reads=0,Go_commands=0,source_changes=False,
        original_dataset_modified=False,gateway_closed=read(folder/'gateway/closed.json'),interpretation='one three-repeat diagnostic only; no causal deadlock or performance conclusion assumed'))
    print(json.dumps(dict(state='PROBE_COMPLETED',folder=str(folder),requests=len(records),diagnostics=len(diagnostic_rows),
        observations=[{key:item.get(key) for key in ('sequence','e2e_ms','http_status','cache_status','semantic_query_ms','error')} for item in records])))


if __name__=='__main__':main()
