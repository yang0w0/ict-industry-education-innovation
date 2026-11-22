import collections,csv,datetime,gzip,hashlib,json,re
from pathlib import Path
HERE=Path(__file__).resolve().parent;BASE=HERE.parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
arms=[];sources={};sequences=[]
for i in range(1,5):
    p=HERE/f'arm-{i:02}/requests.csv';rows=list(csv.DictReader(p.open(encoding='utf-8-sig',newline='')));sources[str(p)]=sha(p)
    batch=BASE/f'sc64i2/a{i:02}/batches/c064-gateway';primes=[];states={};stages={}
    for k in range(1,5):
        p=batch/f'native/prime/source-{k:02}.json';x=json.loads(p.read_text('utf-8'));sources[str(p)]=sha(p);primes.append(x)
    sequence=[{'source_i':x['source_i'],'intent_id':x['intent_id'],'request':x['request']} for x in primes];sequences.append(sequence)
    for stem,node in [('mock','mock-a'),('mock-slow','mock-b')]:
        p=batch/f'native-snapshots/before/{stem}-status.txt';state=json.loads(p.read_text('utf-8'));sources[str(p)]=sha(p)
        assert state['node_id']==node and all(state[k]==0 for k in ('inflight','waiting','decoding_tokens','failed','rejected'))
        states[node]=state['completed'];p=batch/f'native/{stem}.stderr.log.gz';sources[str(p)]=sha(p)
        for line in gzip.open(p,'rt',encoding='utf-8'):
            try:x=json.loads(re.sub(r'^\d{4}/\d{2}/\d{2} \d{2}:\d{2}:\d{2} ','',line,count=1))
            except json.JSONDecodeError:continue
            if x.get('event')=='mock_request_stages':
                assert x['backend_id']==node and x['request_id'] not in stages;stages[x['request_id']]=x
    prime_ids={x['response_request_id'] for x in primes};native_ids={x['response_request_id'] for x in rows}
    assert len(native_ids)==len(rows) and not native_ids&prime_ids and set(stages)==native_ids|prime_ids
    counts=collections.Counter(stages[x]['backend_id'] for x in prime_ids)
    assert all(counts[node]==n for node,n in states.items())
    for x in rows:
        raw=stages[x['response_request_id']]
        assert raw['status']=='completed' and float(x['queue_rule_ms'])==raw['queue_rule_ms'] and float(x['output_Mock_units'])==raw['output_work_units'] and raw['max_queue_delay_ms']==800
    def stat(items):
        n=len(items);tail=sum(float(x['ttft_ms'])>=1500 for x in items);cap=sum(stages[x['response_request_id']]['queue_rule_ms']==800 for x in items)
        return {'denominator':n,'ttft_gte_1500ms_count':tail,'ttft_gte_1500ms_fraction':tail/n if n else None,
            'queue_rule_eq_800ms_count':cap,'queue_rule_eq_800ms_fraction':cap/n if n else None,
            'unknown_ttft':sum(not x['ttft_ms'] for x in items),'unknown_queue_rule':sum(not x['queue_rule_ms'] for x in items)}
    arms.append({'arm':i,'variant':'B24' if i in (1,4) else 'S1','native_full_population':stat(rows),
        'by_node':{node:stat([x for x in rows if x['backend_id']==node]) for node in states},
        'initialization_before_completed':states,'initialization_request_order':[{'source_i':x['source_i'],'intent_id':x['intent_id'],
            'backend_id':stages[x['response_request_id']]['backend_id'],'output_work_units':stages[x['response_request_id']]['output_work_units'],
            'elapsed_seconds':x['elapsed_seconds'],'response_request_id':x['response_request_id']} for x in primes],
        'initialization_sequence_sha256':hashlib.sha256(json.dumps(sequence,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()})
assert all(x==sequences[0] for x in sequences)
out={'schema':'supplementary_numeric_check_v1','at_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'passed':True,'new_requests':0,
    'posthoc_diagnostic_not_acceptance_rule':True,'thresholds':{'ttft_ms':{'operator':'>=','value':1500},
        'queue_rule_ms':{'operator':'==','value':800,'meaning':'Mock declared queue sleep rule at cap, not actual queue duration'}},
    'native_population_excludes_four_initialization_requests':True,'denominators_are_all_native_completed_requests_no_tail_trimming':True,
    'same_four_initialization_inputs_order_and_parameters':True,'initialization_sequence':sequences[0],
    'initialization_caveat':'Same four sequential HTTP inputs/settings; routing applies during initialization, so node sample counts differ. No equal initial signal claim.',
    'arms':arms,'source_sha256':sources}
(HERE/'supplementary-numeric-check.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
for arm in arms:print(json.dumps({k:arm[k] for k in ('arm','native_full_population','by_node','initialization_before_completed')}))
