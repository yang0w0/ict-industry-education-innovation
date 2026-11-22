"""Read only the O600 derived source ledger once; never read the raw native captures."""
import gc, gzip, hashlib, json, math, sys, time
from pathlib import Path

ROOT=Path(__file__).resolve().parent.parent
OUT=Path(__file__).with_name('ledger-scroll-v2.json')
RUNS=('f1-l3-low-r1-o',)
MAX_COMPRESSED=8*1024*1024
MAX_DECODED=64*1024*1024

def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def q(v,p):
    v=sorted(v)
    return None if not v else v[math.ceil(p*len(v))-1]
def phase_boundaries(p):
    phases={}
    for line in p.read_text(encoding='utf-8-sig').splitlines():
        row=json.loads(line); name=row.get('stage'); event=row.get('event')
        if name in ('phase_source','phase_warmup','phase_formal') and event in ('STAGE_START','STAGE_END'):
            if event in phases.setdefault(name,{}): raise ValueError('duplicate boundary')
            phases[name][event]=row['monotonic_ns']
    if len(phases)!=3 or any(set(v)!={'STAGE_START','STAGE_END'} for v in phases.values()): raise ValueError('missing boundary')
    return [(p['STAGE_START'],p['STAGE_END'],name) for name,p in phases.items()]
def stats(rows):
    n=[x['points'] for x in rows]
    b=[x['bytes'] for x in rows]
    ratios=[x['bytes']/x['points'] for x in rows if x['points']>0]
    return {'responses':len(rows),'body_bytes_sum':sum(b),'body_bytes_max':max(b,default=0),
            'decoded_bytes_sum':sum(x['decoded_bytes'] for x in rows),'decoded_bytes_max':max((x['decoded_bytes'] for x in rows),default=0),
            'encodings':{k:sum(x['encoding']==k for x in rows) for k in sorted(set(x['encoding'] for x in rows))},
            'points_sum':sum(n),'points_min':min(n,default=None),'points_p50':q(n,.5),
            'points_p99':q(n,.99),'points_max':max(n,default=None),
            'nonempty_responses':len(ratios),'wire_bytes_per_point_weighted_mean':None if not sum(n) else sum(b)/sum(n),
            'wire_bytes_per_point_per_response_p99':q(ratios,.99),'wire_bytes_per_point_per_response_max':max(ratios,default=None),
            'note':'Response-level ratios include wrappers; no individual point maximum inferred.'}

def analyze(name):
    base=ROOT/'batches'/name/'run'; path=base/'source-ledger.json.gz'; audit_path=base/'source-audit.json'; events_path=base/'events.jsonl'
    audit=json.loads(audit_path.read_text(encoding='utf-8-sig')); compressed_sha=sha(path)
    if compressed_sha!=audit.get('source_ledger_sha256') or not audit.get('evidence_valid') or path.stat().st_size>MAX_COMPRESSED:
        raise ValueError('source ledger identity/audit/size failed')
    with gzip.open(path,'rb') as f: data=f.read(MAX_DECODED+1)
    if len(data)>MAX_DECODED: raise ValueError('ledger decoded limit')
    ledger=json.loads(data); del data
    if ledger.get('schema')!='perf_day_face_source_evidence_v1' or ledger.get('failures'):
        raise ValueError('invalid source ledger')
    native=ledger['native']; capture=native['capture_summary']
    if native['schema']!='perf_day_native_consumer_v1' or native['first_failure'] or not native['origins_closed'] or not capture['capture_valid'] or capture['events_dropped']:
        raise ValueError('native projection not complete')
    events=native['events']; ops=native['operations']; reads=native['reads']; bounds=phase_boundaries(events_path)
    by_req={x['request_event_id']:x for x in ops.values()}
    if len(by_req)!=len(ops): raise ValueError('duplicate operation request')
    selected=[]
    for read in reads:
        if not read['path'].endswith('/points/scroll'): continue
        op=by_req[read['request_event_id']]
        if op['response_event_id']!=read['event_id'] or op['http_status']!=200: raise ValueError('scroll request response mismatch')
        obj=op['response_entity']; n=read['points_count']; t=events[read['request_event_id']]['event_monotonic_ns']
        if type(n)!=int or n<0 or type(obj['raw_bytes'])!=int or type(obj['decoded_bytes'])!=int:
            raise ValueError('unexpected count or response sizes')
        flag=read['with_vector']
        if type(flag)!=bool: raise ValueError('unknown scroll vector selector')
        stage=next((label for a,b,label in bounds if a<=t<b),'outside_phase')
        selected.append({'phase':stage,'vector':flag,'bytes':obj['raw_bytes'],'decoded_bytes':obj['decoded_bytes'],'encoding':obj['encoding'],'points':n})
    versions=native['versions']; points=[v['point'] for v in versions.values()]
    ids=[v['id'] for v in points]
    fields=('tenant_scope','model_scope','revision_scope','knowledge_scope','constraint_scope','extra_scope','prompt_scope','question','evidence','slots','stored_at','expires_at','profile_identity_version')
    def bjson(x): return len(json.dumps(x,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode('utf-8'))
    meta=[]; vectors=[]; values=[]; max_number_chars=0
    for pt in points:
        payload=pt['payload']; meta.append(bjson({'id':pt['id'],'payload':{k:payload[k] for k in fields if k in payload}}))
        vec=pt['vector'];
        if len(vec)!=512: raise ValueError('unexpected submitted vector')
        vectors.append(bjson(vec)); values.append(len(payload['value']))
        max_number_chars=max(max_number_chars,max(len(json.dumps(x,allow_nan=False)) for x in vec))
    result={'ledger_sha256':compressed_sha,'source_audit_sha256':sha(audit_path),'events_sha256':sha(events_path),
            'native_capture_sha256_from_ledger':capture.get('event_file_sha256'),'capture_closed_valid':capture['capture_valid'],
            'native_versions':len(versions),'unique_submitted_point_ids':len(set(ids)),
            'submitted_point_shape':{'metadata_python_json_bytes_min':min(meta,default=None),'metadata_python_json_bytes_max':max(meta,default=None),
                'vector_python_json_bytes_min':min(vectors,default=None),'vector_python_json_bytes_max':max(vectors,default=None),
                'max_numeric_python_json_chars':max_number_chars,'value_base64_chars_max':max(values,default=None),
                'scope':'JSON reserialization of captured PUT point, not Qdrant scroll response encoding'},
            'scroll':{}}
    for stage in ('outside_phase','phase_source','phase_warmup','phase_formal','all'):
        result['scroll'][stage]={}
        for flag,label in ((False,'metadata'),(True,'vector')):
            rows=[x for x in selected if x['vector']==flag and (stage=='all' or x['phase']==stage)]
            result['scroll'][stage][label]=stats(rows)
    dist_path=Path(__file__).with_name('native-o24-distribution.json' if name=='f1-l1-cap-03-r1-o' else 'native-o600-distribution.json')
    dist=json.loads(dist_path.read_text(encoding='utf-8-sig'))
    matching=[g for g in dist['groups'] if g['stage']=='phase_formal' and g['operation'].endswith('/points/scroll') and g['kind']=='native_response' and str(g['status'])=='200']
    if len(matching)!=1: raise ValueError('native distribution group missing')
    f=result['scroll']['phase_formal']; count=sum(x['responses'] for x in f.values()); size=sum(x['body_bytes_sum'] for x in f.values())
    result['formal_distribution_crosscheck']={'distribution_sha256':sha(dist_path),'counts_equal':count==matching[0]['count'],
        'body_bytes_equal':size==matching[0]['body_bytes_sum'],'expected_count':matching[0]['count'],'expected_bytes':matching[0]['body_bytes_sum']}
    if not result['formal_distribution_crosscheck']['counts_equal'] or not result['formal_distribution_crosscheck']['body_bytes_equal']:
        raise ValueError('formal distribution mismatch')
    del ledger,native,events,ops,reads,points,versions; gc.collect()
    return result

def main():
    if OUT.exists(): raise ValueError('output already exists')
    before={str(ROOT/'main'/p):sha(ROOT/'main'/p) for p in ('execution-ledger.jsonl','load-time-ledger.jsonl')}
    result={'schema':'derived_ledger_scroll_analysis_v2','source':'Existing audited source-ledger projection only; raw native capture is not opened or decompressed.',
        'phase_attribution':'runner and capture monotonic clocks assumed comparable on same host; not independently verified',
        'interpretation':'Observed response averages include envelope, not per-point maxima or target conservative bound.',
        'runs':{},'complete':False,'started_unix_ns':time.time_ns()}
    try:
        for run in RUNS: result['runs'][run]=analyze(run)
        result['complete']=True
    except Exception as exc:
        result['error_type']=type(exc).__name__; result['error_message']=str(exc)
    result['ended_unix_ns']=time.time_ns(); result['source_sha256']=sha(Path(__file__))
    result['owner_record_sha256']=sha(Path(__file__).with_name('ownership-ledger-scroll-v2.json'))
    result['ledger_before']=before; result['ledger_after']={str(ROOT/'main'/p):sha(ROOT/'main'/p) for p in ('execution-ledger.jsonl','load-time-ledger.jsonl')}
    result['ledger_unchanged']=result['ledger_before']==result['ledger_after']
    with OUT.open('x',encoding='utf-8') as f: json.dump(result,f,ensure_ascii=False,indent=2,allow_nan=False)
    print(json.dumps({'complete':result['complete'],'error':result.get('error_message'),'sha256':sha(OUT),
       'summary':{name:{'versions':x['native_versions'],'unique_ids':x['unique_submitted_point_ids'],
                        'formal':x['scroll']['phase_formal'],'crosscheck':x['formal_distribution_crosscheck']} for name,x in result['runs'].items()}},ensure_ascii=False))
    if not result['complete']: sys.exit(1)
if __name__=='__main__': main()
