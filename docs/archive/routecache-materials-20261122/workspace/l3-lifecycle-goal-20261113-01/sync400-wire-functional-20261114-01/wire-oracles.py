"""Wire/body and causal oracles; headers alone never establish a successful hit."""
import base64,hashlib,json,time

def require(value,message):
    if not value:raise ValueError(message)

def parse_sse(lines):
    answer=[];done=finish=False;roles=[];packets=0
    for raw in lines:
        line=raw.strip()
        if not line:continue
        require(line.startswith(b'data:'),'unexpected non-SSE line')
        data=line[5:].strip()
        require(not done,'data after DONE')
        if data==b'[DONE]':done=True;continue
        event=json.loads(data);packets+=1
        choices=event.get('choices',[])
        require(isinstance(choices,list) and len(choices)==1,'unexpected choice count')
        for choice in choices:
            delta=choice.get('delta') or {}
            if delta.get('role') is not None:roles.append(delta['role'])
            if delta.get('content') is not None:answer.append(delta['content'])
            if choice.get('finish_reason') is not None:
                require(choice['finish_reason']=='stop','unexpected/truncated finish reason');finish=True
    require(done and finish and packets>0,'incomplete wire response')
    require(roles and all(x=='assistant' for x in roles),'missing/invalid wire role')
    return ''.join(answer)

def read_wire(response,start_ns):
    lines=[];first=None;raw=bytearray()
    while True:
        line=response.readline()
        if not line:break
        now=time.monotonic_ns();raw.extend(line);lines.append(line)
        if line.strip().startswith(b'data:') and line[5:].strip()!=b'[DONE]':
            packet=json.loads(line[5:].strip())
            if first is None and any((x.get('delta') or {}).get('content') for x in packet.get('choices',[])):first=now
    answer=parse_sse(lines)
    require(first is not None,'no actual content bytes observed')
    return {'status':response.status,'headers':dict(response.getheaders()),'answer':answer,
        'body':bytes(raw),'first_content_monotonic_ns':first,'complete_monotonic_ns':time.monotonic_ns(),
        'client_content_TTFT_ms':(first-start_ns)/1e6,'complete':True}

def primary_oracle(case,policy,wire,row,events):
    expected=case['expected'][policy]
    require(row.get('request_execution_staged_overlap') is True,'real staged/overlap path not observed')
    require(row.get('semantic_sync_budget_ms')=={'CONTROL':1000,'EXPERIMENT':400}[policy],'actual handler budget not wired')
    require(row.get('request_execution_lookup_joined') is True,'lookup not joined')
    origins=[x for x in events if x['event']=='origin_Do_received']
    require(len(origins)==1,'expected exactly one real upstream HTTP request; no duplicate Do or replay origin')
    if expected=='CANCEL':
        require(row.get('status')==499,'intentional client close not observed as499')
        require(wire is None,'cancellation cannot be counted as successful delivery')
        return
    require(wire['status']==200 and wire['complete'],'normal handler did not complete200 wire body')
    require(row.get('delivery_complete') is not False,'handler marked the wire delivery incomplete')
    target=case['cached_answer'] if expected=='HIT' else case['origin_answer']
    require(wire['answer']==target,'wrong or mixed final wire content')
    headers={k.lower():v for k,v in wire['headers'].items()}
    require(headers.get('x-request-id')==row.get('request_id'),'body/access-log request association failed')
    if expected=='HIT':
        require(headers.get('x-cache-status')=='HIT' and headers.get('x-cache-layer')=='L3','correct body was not an actual L3 HIT')
        require(row.get('request_execution_selected_outcome')=='cache','final selection was not cache')
        question_hash=hashlib.sha256(json.dumps(case['query_question'],ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
        answer_hash=hashlib.sha256(json.dumps(case['cached_answer'],ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
        require(any(x['event']=='judge_full_verifier_HTTP' and x.get('armed') and x.get('current_question_sha256')==question_hash
            and x.get('cached_answer_sha256')==answer_hash for x in events),'same-question/answer real enforce verifier HTTP not observed')
    else:
        require(headers.get('x-cache-status') not in ('HIT','MERGED'),'fallback was replaced by a late hit')
        require(row.get('request_execution_selected_outcome')=='upstream','final source was not upstream')
    if case['id'] in ('late422','late427'):
        require(any(x['event']=='armed_vector_query' and x['returned_anchor_ids'] for x in events),'real published anchor was not supplied during this controlled lookup')
        returned=row.get('semantic_overlap_do_return_elapsed_ns');finished=row.get('semantic_overlap_lookup_done_elapsed_ns')
        require(type(returned) is int and type(finished) is int and returned<finished,'actual upstream headers-before-lookup completion not observed in the handler')
        if policy=='EXPERIMENT':require(row.get('semantic_timeout') is True,'400ms fallback was not caused by real L3 timeout')
    if case['kind'] in ('negative','scope'):
        require(row.get('semantic_reason') not in ('timeout','dependency_error','busy'),'negative rejected only by an unrelated failure')
    if case['id']=='body600_miss':
        require(wire['client_content_TTFT_ms']>=600,'headers incorrectly substituted for measured content readiness')

def stored_answer(point):
    raw=base64.b64decode(point['payload']['value'],validate=True)
    if raw.lstrip().startswith(b'data:'):return parse_sse(raw.splitlines())
    obj=json.loads(raw)
    return ''.join(x.get('message',{}).get('content','') for x in obj.get('choices',[]))
