"""Independent frozen-truth, full-SSE and actual native selected-source audit."""
import base64
import collections
import json
import sys
import time

sys.dont_write_bytecode = True
from campaign_common import HERE, LEDGER, ROOT, canonical, digest, hc, opaque


def sse_content(raw):
    text=raw.decode('utf-8').replace('\r\n','\n')
    assert text.endswith('\n\n'), 'Incomplete final SSE delimiter'
    chunks=[];done=stop=0
    for event in text.split('\n\n'):
        data='\n'.join(line[5:].lstrip(' ') for line in event.splitlines() if line.startswith('data:'))
        if not data:continue
        assert not done, 'Data after DONE'
        if data=='[DONE]':done+=1;continue
        frame=json.loads(data);assert 'error' not in frame
        if frame.get('choices')==[]:
            usage=frame.get('usage');assert frame.get('object')=='chat.completion.chunk' and isinstance(usage,dict)
            assert set(usage)=={'prompt_tokens','completion_tokens','total_tokens'}
            assert all(type(v) is int and v>=0 for v in usage.values())
            assert usage['total_tokens']==usage['prompt_tokens']+usage['completion_tokens'] and stop==1
            continue
        assert len(frame.get('choices',[]))==1
        choice=frame['choices'][0];assert choice['index']==0
        delta=choice.get('delta',{});assert not delta.get('tool_calls') and not delta.get('function_call')
        content=delta.get('content')
        if content is not None:assert isinstance(content,str);chunks.append(content)
        if choice.get('finish_reason') is not None:assert choice['finish_reason']=='stop';stop+=1
    assert done==stop==1
    return ''.join(chunks).encode()


def main():
    design=hc.read(HERE/'design-predeclared.json');truth=hc.read(ROOT/'truth-freeze.json')
    expected=hc.read(ROOT/'independent-source-expectations.json');snap=hc.read(ROOT/'seed-store-snapshot.json')
    final=hc.read(ROOT/'final-store-snapshot.json');responses=hc.read(ROOT/'response-index.json')
    assert truth['design_sha256']==expected['design_sha256']==hc.sha(HERE/'design-predeclared.json')
    assert truth['fixture_sources_sha256']==hc.sha(ROOT/'fixture-sources.json')
    assert expected['snapshot_sha256']==hc.sha(ROOT/'seed-store-snapshot.json')
    assert expected['truth_freeze_sha256']==hc.sha(ROOT/'truth-freeze.json')
    assert truth['business_requests_so_far']==0 and truth['collection_empty'] is True
    assert not hc.read(ROOT/'empty-store-snapshot.json')['result']['points']
    assert snap['result']['next_page_offset'] is final['result']['next_page_offset'] is None
    store_unchanged=sorted(snap['result']['points'],key=lambda p:str(p['id']))==sorted(final['result']['points'],key=lambda p:str(p['id']))
    points={p['id']:p for p in snap['result']['points']}
    for fid,f in design['facts'].items():
        t=truth['truths'][fid];assert t['value']==f['value'] and t['literal_answer']==f['answer']
        assert t['source_sha256']==hc.sha(ROOT/t['source'])
        value=hc.read(ROOT/t['source'])
        for key in t['path']:value=value[key]
        assert value==t['value']
    access={}
    for phase in ['seed','probe','revision','knowledge']:
        for line_no,line in enumerate((ROOT/('gateway-'+phase+'.log')).read_text('utf-8').splitlines(),1):
            if not line.startswith('{'):continue
            row=json.loads(line)
            if row.get('path')=='/v1/chat/completions' and row.get('request_id'):
                assert row['request_id'] not in access
                access[row['request_id']]=(row,phase,line_no)
    fixture_rows=[json.loads(x) for x in (ROOT/'fixture-http.jsonl').read_text('utf-8').splitlines()]
    received=[x for x in fixture_rows if x['event']=='received']
    assert len(responses)==len(access)==len(design['cases'])==24
    assert len({r['request_id'] for r in responses})==24
    assert len(received)+len(responses)<=64 and len(received)<=40 and all(x['accepted'] for x in received)
    counts=collections.Counter();bindings=[];errors=[];exclusions=[];per_fact={f:dict(qualified_l3_hits=0,positive_misses=[]) for f in design['facts']}
    cases={c['name']:c for c in design['cases']}
    for response in responses:
        name=response['name'];case=cases[name];request=hc.read(ROOT/('request-'+name+'.json'))
        row,phase,line_no=access[response['request_id']]
        hdr={k.lower():v for k,v in response['headers'].items()}
        diagnostic=row.get('l3_diagnostic');stages=diagnostic.get('stages',[]) if diagnostic else []
        selected=[e for e in stages if e['stage']=='source_selected']
        finals=[e for e in stages if e['stage']=='final'];returns=[e for e in stages if e['stage']=='lookup_return']
        item=dict(name=name,kind=case['kind'],fact_ids=case['fact_ids'],request_id=response['request_id'],phase=phase,
                  gateway_log_line=line_no,cache_status=row.get('cache_status'),cache_layer=row.get('cache_layer'),
                  integrity=False,factual_content=False,native_selected_source_bound=False,failures=[])
        def check(value,label):
            if not value:item['failures'].append(label)
            return bool(value)
        raw=(ROOT/('response-'+name+'.sse')).read_bytes()
        counts['requests']+=1;counts[case['kind']+'_requests']+=1
        check(request['body']==case['body'] and request['phase']==case['phase'],'REQUEST_DIFFERS_FROM_PREDECLARATION')
        check(truth['frozen_unix']<request['dispatched_unix'],'TRUTH_NOT_FROZEN_BEFORE_REQUEST')
        if case['kind']!='seed':check(expected['frozen_unix']<request['dispatched_unix'],'SOURCE_NOT_FROZEN_BEFORE_EVALUATION')
        check(digest(raw)==response['response_sha256'],'RAW_RESPONSE_DIGEST_MISMATCH')
        check(response['status']==row['status']==200,'HTTP_NOT_200')
        check(hdr.get('x-request-id')==response['request_id'],'HTTP_REQUEST_ID_MISMATCH')
        check(hdr.get('x-cache-status')==row.get('cache_status'),'HTTP_CACHE_STATUS_MISMATCH')
        check(diagnostic is not None and diagnostic.get('request_id')==response['request_id'],'REQUEST_DIAGNOSTIC_MISSING')
        check(not any(e.get('truncated') is True for e in stages),'DIAGNOSTIC_TRUNCATED')
        try:
            content=sse_content(raw);item['integrity']=True;counts['complete_sse']+=1
            item['factual_content']=content==case['expected_content'].encode()
            item['returned_content_sha256']=digest(content);item['content_bytes']=len(content)
            item['expected_content_sha256']=digest(case['expected_content'].encode())
            check(item['factual_content'],'FULL_FACTUAL_CONTENT_DIFFERS_FROM_PREDECLARED_TRUTHFUL_SOURCE')
            counts['factual_content_pass']+=item['factual_content']
        except Exception as error:
            content=None;item['failures'].append('SSE_INVALID:'+repr(error))
        target_body=dict(case['body']);target_body['model']=hc.read(ROOT/'fixture-sources.json')['backend_model']
        body_digest=digest(canonical(target_body).encode())
        fixture_calls=[x for x in received if x['canonical_body_sha256']==body_digest
                       and request['dispatched_unix']<=x['started_unix']<=response['completed_unix']]
        item['actual_fixture_call_ordinals']=[x['ordinal'] for x in fixture_calls]
        item['actual_upstream_call_count']=row.get('semantic_overlap_do_calls')
        item['actual_execution_selected_outcome']=row.get('request_execution_selected_outcome')
        if case['kind'] in ('seed','negative'):
            check(row.get('cache_status')=='MISS' and not selected,'SEED_OR_NEGATIVE_REUSED_CACHE')
            check(row.get('request_execution_selected_outcome')=='upstream','NO_ACTUAL_UPSTREAM_SELECTED')
            check(row.get('semantic_overlap_do_calls')==1 and row.get('semantic_overlap_returned_status')==200,'NO_ACTUAL_UPSTREAM_200')
            check(hdr.get('x-backend-id')==row.get('backend_id') and bool(row.get('backend_id')),'BACKEND_HEADER_LOG_BINDING_MISSING')
            check(len(fixture_calls)==1,'INDEPENDENT_FIXTURE_HTTP_CALL_NOT_BOUND')
            item['cache_match']='PASS_NO_CACHE_REUSE' if not item['failures'] else 'FAIL_OR_INSUFFICIENT'
            counts['negative_control_pass']+=case['kind']=='negative' and not item['failures']
        elif row.get('cache_status')=='HIT':
            counts['l3_hits']+=row.get('cache_layer')=='L3'
            fid=case['fact_ids'][0];expect=expected['facts'][fid];entries=expect['entries']
            check(len(entries)==1 and expect['source_exclusion'] is None,'INDEPENDENT_EXPECTED_NATIVE_SOURCE_MISSING')
            check(row.get('cache_layer')==hdr.get('x-cache-layer')=='L3','POSITIVE_HIT_NOT_ACTUAL_L3')
            check(len(selected)==len(finals)==len(returns)==1,'FINAL_SELECTED_SOURCE_EVENTS_MISSING_OR_NONUNIQUE')
            if len(entries)==len(selected)==len(finals)==len(returns)==1:
                entry=entries[0];chosen=selected[0];terminal=finals[0];returned=returns[0]
                point=points[entry['point_id']];payload=point['payload'];stored=base64.b64decode(payload['value'],validate=True)
                stored_content=json.loads(stored)['choices'][0]['message']['content'].encode()
                scopes={k:opaque(v) for k,v in payload.items() if k.endswith('_scope')};native_id=opaque(point['id'])
                check(stages.index(chosen)<stages.index(terminal)<stages.index(returned),'SELECT_FINAL_RETURN_ORDER')
                check(chosen.get('actual_point_id') is None and chosen.get('actual_point_id_sha256')==native_id==entry['actual_point_id_sha256'],'ACTUAL_NATIVE_POINT_ID_MISMATCH')
                check(terminal.get('outcome')=='HIT' and terminal.get('reason')=='accepted' and terminal.get('profile_id')==native_id,'FINAL_ACCEPTED_PROFILE_MISMATCH')
                check(returned.get('hit') is True and returned.get('observed') is True and returned.get('reason')=='accepted'
                      and returned.get('failed') is returned.get('timed_out') is False,'ACTUAL_LOOKUP_RETURN_NOT_HIT')
                check(len(scopes)==7 and chosen.get('selected_scopes')==chosen.get('query_scopes')==scopes,'SEVEN_ACTUAL_SCOPES_NOT_BOUND')
                check(chosen.get('value_sha256')==digest(stored)==entry['value_sha256'] and chosen.get('value_bytes')==len(stored)==entry['value_bytes'],'RAW_STORED_ANSWER_NOT_BOUND')
                check(payload.get('profile_identity_version')==entry['profile_identity_version']=='v2','PROFILE_VERSION_NOT_V2')
                check(chosen.get('stored_at_unix_ns')==payload['stored_at']*10**9 and chosen.get('expires_at_unix_ns')==payload['expires_at']*10**9,'STORAGE_TIMES_NOT_BOUND')
                check(chosen.get('unexpired_at_snapshot') is True and chosen.get('snapshot_check_unix_ns',10**30)<chosen.get('expires_at_unix_ns',0),'SOURCE_EXPIRY_SNAPSHOT_INVALID')
                check(content==stored_content==case['expected_content'].encode(),'FULL_FACTUAL_STORED_CONTENT_NOT_BOUND')
                check(all(e.get('whole_scope_universe_complete') is False for e in stages if e['stage']=='store_candidates'),'WIRE_WHOLE_UNIVERSE_CLAIM')
                item.update(actual_native_point_id=point['id'],actual_native_point_id_sha256=native_id,
                            stored_raw_answer_sha256=digest(stored),profile_identity_version=payload.get('profile_identity_version'),
                            source_selected=chosen,final_event=terminal,lookup_return=returned,whole_scope_universe_complete=False,
                            eligibility_check_time_observed=chosen.get('eligibility_check_time_observed'),
                            selected_session_observed=chosen.get('selected_session_observed'))
            item['native_selected_source_bound']=not item['failures']
            item['cache_match']='PASS_NATIVE_SELECTED_FACTUAL_SOURCE' if not item['failures'] else 'FAIL_OR_INSUFFICIENT'
            if item['native_selected_source_bound']:
                counts['qualified_factual_l3_hits']+=1;per_fact[fid]['qualified_l3_hits']+=1
        else:
            check(row.get('cache_status')=='MISS' and not selected,'POSITIVE_NON_HIT_STATE_UNEXPECTED')
            reason=[e for e in finals if e.get('outcome')!='HIT']
            exclusion=dict(name=name,fact_id=case['fact_ids'][0],request_id=response['request_id'],
                           final_events=reason,lookup_return=returns,source_gap=expected['facts'][case['fact_ids'][0]]['source_exclusion'])
            exclusions.append(exclusion);per_fact[case['fact_ids'][0]]['positive_misses'].append(exclusion)
            item['cache_match']='BOUNDED_POSITIVE_MISS_NO_SELECTED_SOURCE';counts['positive_miss']+=1
        if item['failures']:errors.append(dict(name=name,request_id=response['request_id'],failures=item['failures']))
        bindings.append(item)
    for fid,summary in per_fact.items():
        summary['source_qualification']='PASS_BOUNDED_NATIVE_FACTUAL_L3' if summary['qualified_l3_hits'] else 'EXCLUDED_NO_QUALIFIED_FACTUAL_L3_HIT'
    protected_checks={p:hc.sha(p)==v for p,v in design['protected'].items()}
    assert all(protected_checks.values())
    assert hc.sha(design['binary']['path'])==design['binary']['sha256']
    assert len(hc.read(ROOT/'closures.json'))==len(hc.read(ROOT/'processes.json'))==8
    assert not (LEDGER.parent.parent/'routecache-performance-runtime.lock.json').exists()
    positive=not errors and store_unchanged and counts['qualified_factual_l3_hits']>=1 and counts['negative_control_pass']==12
    status='PASS_BOUNDED_FACTUAL_FIXTURE' if positive else 'BOUNDED_EXCLUSION_OR_FAILURE'
    with (HERE/'factual-selected-source-bindings.jsonl').open('x',encoding='utf-8') as stream:
        for value in bindings:stream.write(json.dumps(value,ensure_ascii=False,separators=(',',':'))+'\n')
    result=dict(schema='c64-r012-independent-factual-qualification-v1',status=status,created_unix=time.time(),counts=dict(counts),
        facts=per_fact,errors=errors,positive_miss_exclusions=exclusions,owned_store_unchanged=store_unchanged,
        new_gateway_functional_requests=24,fixture_forwarded_business_requests=len(received),
        combined_gateway_fixture_http_posts=24+len(received),performance_windows=0,performance_requests=0,
        request_integrity='PASS_24_OF_24_COMPLETE_SSE' if counts['complete_sse']==24 else 'FAIL',
        config_factual_answer='PASS_24_OF_24_PREDECLARED_LITERAL_FACTUAL_CONTENT' if counts['factual_content_pass']==24 else 'FAIL',
        cache_match='PASS_BOUNDED_ACTUAL_NATIVE_SOURCES_AND_12_NEGATIVE_CONTROLS' if positive else 'NOT_QUALIFIED_SEE_REQUEST_BOUND_ERRORS_EXCLUSIONS',
        truths_frozen_before_all_seed_traffic=True,source_snapshot_frozen_before_all_evaluation=True,
        old_mock_inputs_outputs_unchanged=all(protected_checks.values()),protected_checks=protected_checks,
        historical_factual_failures='PRE5289_R0095731_R0106032_ALL_FAIL_RETAINED; R01021_CACHED_FAIL_RETAINED',
        historical_R010_native_source='UNKNOWN_21_HITS_UNCHANGED',real_generation_model='NOT_RUN',
        mock_performance='NOT_MEASURED_R012',independent_full_quality_acceptance='NOT_ACCEPTED',
        fixture_kind='DETERMINISTIC_M16_STYLE_OWNED_HTTP_SSE; NOT_MODEL_GENERATION',
        normalization=design['normalization'],limits=design['limitations'],task_complete=False)
    hc.write_new(HERE/'factual-qualification.json',result)
    print(json.dumps(dict(status=status,counts=dict(counts),errors=errors,per_fact={k:v['source_qualification'] for k,v in per_fact.items()},task_complete=False),ensure_ascii=False))


if __name__=='__main__':
    main()
