"""Source-pinned public-request key exclusion. No Go/native/imported harness/bank IO.

The Python encoder is restricted to the observed text-only public schema.
The decisive uniqueness proof is the distinct normalized-messages field in
the actual Go preimage, independent of unknown additional namespace values.
"""
import base64,collections,gzip,hashlib,json,pathlib,re,zipfile

ROOT=pathlib.Path(__file__).resolve().parent
MEMO=ROOT.parent
BASE=MEMO.parents[1]
JOINT=MEMO.parent/'answer/joint-candidate-891-893-892-c07-01'
RUN=BASE/'routecache-origin-routing-goal-20261113-01/runs/routing-v12-cap16-screen-02'
ARMS=('01-G-R0','04-G-R0','05-G-R0')
GO_SPACE='\t\n\v\f\r \u0085\u00a0\u1680'+''.join(chr(n) for n in range(0x2000,0x200b))+'\u2028\u2029\u202f\u205f\u3000'
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def save(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')
def digest(b):return hashlib.sha256(b).hexdigest()
def go_json(v):
    text=json.dumps(v,ensure_ascii=False,separators=(',',':'),allow_nan=False)
    return text.replace('&','\\u0026').replace('<','\\u003c').replace('>','\\u003e').replace('\u2028','\\u2028').replace('\u2029','\\u2029').encode('utf-8')
def trim(s):return '\n'.join(line.rstrip(' \t\r') for line in s.split('\n')).strip(GO_SPACE)
def normalized_messages(payload):
    out=[]
    if not isinstance(payload['messages'],list):raise ValueError('unsupported messages schema')
    for m in payload['messages']:
        if set(m)!={'role','content'} or not isinstance(m['role'],str) or not isinstance(m['content'],str):raise ValueError('unsupported text-only message schema')
        if any(0xd800<=ord(c)<=0xdfff for c in m['role']+m['content']):raise ValueError('unpaired surrogate not covered')
        out.append({'role':m['role'],'content':trim(m['content'])})
    return go_json(out)
def memo_preimage(payload,tenant,revision,extra):
    # This is GenerationParams' exported-field JSON, NOT BuildKey.paramDoc.
    # stream/stream_options/user are excluded by ExtractParams; the outer
    # dataset session_id is never an HTTP payload field or namespace input.
    allowed={'model','messages','temperature','max_tokens','stream','stream_options','user'}
    if set(payload)-allowed:raise ValueError('unsupported generation fields in public schema')
    temp=payload.get('temperature')
    if temp is not None and (type(temp) not in (int,float) or not float(temp).is_integer()):raise ValueError('encoder limited to observed integral temperature')
    tokens=payload.get('max_tokens')
    if tokens is not None and type(tokens) is not int:raise ValueError('invalid max_tokens schema')
    params={'Temperature':int(temp) if temp is not None else None,'TopP':None,'MaxTokens':tokens,'Stop':None,'PresencePenalty':None,'FrequencyPenalty':None,'Seed':None,'Tools':None,'ResponseFormat':None,'N':None,'Extra':None}
    return go_json({'TenantID':tenant,'Model':payload['model'],'ModelRevision':revision,'NormalizedMessages':base64.b64encode(normalized_messages(payload)).decode('ascii'),'Parameters':params,'Extra':dict(sorted(extra.items())) if extra is not None else None})
def function(text,signature):
    start=text.index(signature);end=text.index('\n}',start)+2
    return {'start_line':text[:start].count('\n')+1,'end_line':text[:end].count('\n')+1,'bytes_sha256':digest(text[start:end].encode()),'code':text[start:end]}

def main():
    pins={}
    def pin(p):
        p=p.resolve();pins[str(p)]={'sha256':sha(p),'bytes':p.stat().st_size};return pins[str(p)]['sha256']
    source=JOINT/'delivery/source.zip';smap=JOINT/'delivery/FILES-SHA256.json'
    assert pin(source)=='3e875e4084101fbd877124882425898c8a2f115b3935e27da1796cc9bf96de4f'
    assert pin(smap)=='a7795759ad72a2b90750b8b5b1cd10c8e89ed493acee33585b19bfe5ced57e64'
    mapping=read(smap);assert len(mapping)==900
    specs={
      'internal/cache/key.go':['func NormalizeMessages(','func normalizeMessage(','func normalizeContentSlow(','func trimConservative(','func ExtractParams('],
      'internal/cache/semantic.go':['func SemanticInputFromKeyInput(','func semanticWritebackFingerprint('],
      'internal/cache/semantic_lifecycle.go':['func (s *semanticCache) lookupLifecycleDecision(','func (s *semanticCache) clearQueryMemo('],
      'internal/cache/semantic_query_memo.go':['func (m *semanticQueryMemo) get(','func (m *semanticQueryMemo) put(','func (m *semanticQueryMemo) clear('],
      'internal/api/cache_handler.go':['func normalizeMessagesWith(','func (s *Server) buildLookup(','func modelRevision(','func namespaceExtras('],
      'internal/api/request_execution.go':['func newRequestExecutionWithLookupPriority('],
    }
    code={}
    oldbind=MEMO/'native-plan-v12-03/BINDINGS.json';pin(oldbind);old=read(oldbind)
    oldzip=pathlib.Path(old['source_zip']);assert pin(oldzip)==old['source_zip_sha256']
    with zipfile.ZipFile(source) as z,zipfile.ZipFile(oldzip) as prior:
        assert set(n for n in z.namelist() if not n.endswith('/'))==set(mapping)
        for name,signatures in specs.items():
            data=z.read(name);assert digest(data)==mapping[name]
            text=data.decode('utf-8');before=prior.read(name).decode('utf-8')
            items={sig:function(text,sig) for sig in signatures}
            for sig,item in items.items():
                try:item['same_function_bytes_as_actual_R0_d055_source']=item['bytes_sha256']==function(before,sig)['bytes_sha256']
                except ValueError:item['same_function_bytes_as_actual_R0_d055_source']=False
            code[name]={'sha256':digest(data),'functions':items}
        for name in ['internal/cache/semantic_rpc_stats.go','internal/cache/semantic_reuse_shadow.go','internal/cache/orchestrator.go','internal/api/server.go']:
            data=z.read(name);assert digest(data)==mapping[name];text=data.decode('utf-8')
            wanted=('lookupWithLifecycle','evaluateReuse','LookupSemantic')
            refs=[{'line':i+1,'text':l} for i,l in enumerate(text.splitlines()) if any(t in l for t in wanted) or 'semanticIn = cache.SemanticInputFromKeyInput' in l or 'semanticIn.Observer =' in l or 'semanticIn.Diagnostic =' in l]
            code[name]={'sha256':digest(data),'selected_lines':refs}
    save(ROOT/'CODE-PROOF.json',{'source_zip_sha256':pins[str(source.resolve())]['sha256'],'source_map_sha256':pins[str(smap.resolve())]['sha256'],'files':code,'qualification':'Static source identity only; no new900 Go or binary qualification transfer'})
    results=[];key_rows=[]
    for name in ARMS:
        arm=RUN/name
        paths={k:arm/v for k,v in {'inputs':'inputs.jsonl','manifest':'manifest.json','requests':'gateway/requests-audited.json','analysis':'gateway/analysis.json','before':'gateway/cache-before.json','cfg':'gateway/instance/config.json','started':'gateway/instance/started.json','closed':'gateway/instance/closed.json','client_receipt':'gateway/receipt.json'}.items()}
        for p in paths.values():pin(p)
        manifest=read(paths['manifest']);cfg=read(paths['cfg']);start=read(paths['started']);closed=read(paths['closed']);analysis=read(paths['analysis']);before=read(paths['before'])
        assert pins[str(paths['inputs'].resolve())]['sha256']==manifest['inputs_sha256']=='62af4a2b35902adcaa381db9625706380421c1c4853c93ed8140a1d5b440bb98'
        assert start['executable_sha256']==manifest['gateway_sha256']==old['binary_sha256']
        argv=read(paths['client_receipt'])['command'];key=argv[argv.index('--api-key')+1];tenant=cfg['auth']['key_tenants'][key]
        models={x['name']:x for x in cfg['models']};requests=read(paths['requests']);wanted={x['session_id'] for x in requests};assert len(wanted)==len(requests)
        indexed={};norm_keys=[];pool_seen={};first_repeat=None;raw_unchanged=0;schema=collections.Counter();pool_rows=0
        with paths['inputs'].open(encoding='utf-8-sig') as f:
            for sequence,line in enumerate(f):
                row=json.loads(line);payload=row['payload'];messages=payload['messages'];schema[str((len(messages),tuple(messages[0].keys()),messages[0]['role']))]+=1
                assert len(messages)==1 and messages[0]['role']=='user'
                norm=normalized_messages(payload);raw_unchanged+=int(messages[0]['content']==trim(messages[0]['content']))
                mc=models[payload['model']];revision=mc.get('cache_revision') or mc.get('backend_model') or mc['name'];extra={'max_ctx':str(mc['max_context'])} if mc.get('max_context',0)>0 else None
                raw=memo_preimage(payload,tenant,revision,extra);keyhash=digest(raw)
                if keyhash in pool_seen and first_repeat is None:first_repeat=sequence+1
                pool_seen.setdefault(keyhash,sequence);pool_rows+=1
                if row['session_id'] in wanted:
                    indexed[row['session_id']]={'input_index':sequence,'norm':norm,'key':keyhash,'payload':payload}
        assert len(indexed)==len(requests)
        norms=[indexed[x['session_id']]['norm'] for x in requests];keys=[indexed[x['session_id']]['key'] for x in requests]
        assert len(set(norms))==len(requests) # independent injective-field proof
        assert len(set(keys))==len(requests)
        sequence=sorted(indexed[x['session_id']]['input_index'] for x in requests);assert sequence==list(range(len(requests)))
        checks={k:analysis['checks'][k] for k in ('unique_sessions','native_records_match_raw','all_payloads_match','contiguous_dispatched_workload_prefix','raw_count_matches_export','complete_count_matches_export')};assert all(checks.values())
        lookup_delta=analysis['cache_after']['semantic_l3']['lookups']-before['semantic_l3']['lookups'];assert lookup_delta==len(requests)
        assert closed['forced'] is False and closed['exit_code']==0
        for r in requests:
            row=indexed[r['session_id']]
            key_rows.append({'arm':name,'input_index':row['input_index'],'session_id':r['session_id'],'normalized_messages_sha256':digest(row['norm']),'memo_fingerprint_offline_source_mirror':row['key'],'http_start_perf_ns':r['http_start_perf_ns'],'http_end_perf_ns':r['http_end_perf_ns']})
        results.append({'arm':name,'paths':{k:str(v) for k,v in paths.items()},'actual_gateway_sha256':manifest['gateway_sha256'],'actual_gateway_pid':start['pid'],'actual_requests':len(requests),'complete_success':sum(x['success'] for x in requests),'cohorts':dict(collections.Counter(x['cohort'] for x in requests)),'normalized_messages_unique':len(set(norms)),'memo_preimage_classes_unique':len(set(keys)),'within_arm_key_repeat_excess':len(requests)-len(set(keys)),'revisit_pairs':0,'revisit_gap_ms_min':None,'revisits_within_hitTTL500ms':0,'revisits_within_missTTL100ms':0,'actual_semantic_lookup_delta':lookup_delta,'fresh_initial_l1_l2':before.get('layer_hits'),'actual_memo_setting':cfg['cache']['l3'].get('query_memo'),'actual_diagnostics_env':start['required_environment'].get('MAAS_GATEWAY_ENABLE_L3_DIAGNOSTICS'),'observer_status':'Not inferred from diag env alone; both nonnil Diagnostic and nonnil Observer independently bypass memo in900','captured_request_checks':checks,'whole_input_pool':{'rows':pool_rows,'key_classes':len(pool_seen),'first_revisit_1based':first_repeat,'unchanged_after_Go_trim':raw_unchanged,'observed_message_schema':dict(schema)},'counterfactual':'Under900 unchanged per-request key path, same observed request set and fresh empty memo, eligible subset has0 reusable previous keys. Not an executed900 memoON hit measurement or future90060s throughput forecast.'})
    with gzip.open(ROOT/'REQUEST-KEY-INDEX.jsonl.gz','wt',encoding='utf-8') as f:
        for row in key_rows:f.write(json.dumps(row,separators=(',',':'))+'\n')
    save(ROOT/'REQUEST-DENOMINATORS.json',{'actual_public_source':str(RUN),'arms':results,'total_requests':sum(x['actual_requests'] for x in results),'counterfactual_reusable_keys':0,'proof':'Distinct normalized-messages bytes survive as a separate base64 byte field in Go json.Marshal preimage; no choice of other namespace/parameters can merge these distinct preimages. SHA256 collision resistance assumed as in product. Offline mirrored hashes are not Go runtime samples.','temporal_limits':'No within-arm revisit means gap undefined. Cross-arm duplicates cannot be reused by process-local memo. TTL/LRU/global invalidation can remove opportunities, not create absent repeats. Future900 may dispatch a different prefix; do not infer its unknown throughput.'})
    save(ROOT/'INPUTS-SHA256.json',pins)
    save(ROOT/'DECISION.json',{'state':'EXCLUDE_QUERYMEMO_FROM_CURRENT_MAIN_POOL_PRIMARY_PERFORMANCE_CANDIDATE','source900':'3e875e4084101fbd877124882425898c8a2f115b3935e27da1796cc9bf96de4f','observed_R0_requests':[x['actual_requests'] for x in results],'actual_key_preimage_repeats':[0,0,0],'memo_default':'OFF','new_controller_or_CFG_or_product_patch':'NOT_CREATED','machine_request':'NONE','alternative_factor_owner':'Original L3 f6c via direct cache lead; not selected or duplicated by this memo line','historical161':'UNKNOWN; not attributed','fixture4to1':'Historical dependency-count mechanism only, not900 E2E/TTFT/TPOT gain','other_workloads':'Only reconsider on independently observed within-instance actual-key revisits, valid TTL/generation/LRU and final-guard contract; never reorder/prefill/retain across arms or change this pool for a result','new900_runtime':'NOT_RUN here; parentreported W1 build9e0eafd2... has no local path/receipt/public-pass binding yet; frozen NOT_BUILT/null unchanged','guard_contract':'900 memo stores final SemanticLookupResult; cached branch skips lookup/evaluateReuse, while outer version/cancel final fence still runs. This is not retrieval-only/per-request full-verifier behavior; do not claim the stronger contract or infer a wrong-reuse defect from this static observation.'})
    print(json.dumps({'state':'EXCLUDED_MAIN_POOL','actual_requests':[x['actual_requests'] for x in results],'normalized_message_classes':[x['normalized_messages_unique'] for x in results],'key_classes':[x['memo_preimage_classes_unique'] for x in results],'within_arm_repeat_excess':[0,0,0],'native':'NOT_RUN'}))
if __name__=='__main__':main()
