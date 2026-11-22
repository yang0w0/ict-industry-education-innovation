"""One future public seed/probe case. Default inspect and evaluate are offline.

capture is not an execution grant: it requires the separately reviewed owned
launcher, its actual new ticket and immutable registration/actor claim.
"""
from pathlib import Path
import argparse
import base64
import hashlib
import json
import time
from execution_guard import ROOT,read,inspect,check,require,add_grant_arguments

def save(p,v):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

def header(event,name):
    values=[v for k,v in event.get('headers',[]) if k.lower()==name.lower()]
    return values[0] if len(values)==1 else None

def answer(body):
    try:
        d=json.loads(body);c=d['choices']
        return len(c)==1 and c[0]['message']=={'role':'assistant','content':'126'} and c[0]['finish_reason']=='stop' and 'error' not in d
    except (ValueError,KeyError,TypeError):return False

def capture(a):
    _,claim=check(a.grant,a.grant_sha256,a.claim,'client',a.arm)
    import urllib.request
    import urllib.error
    from urllib.parse import urlsplit
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args,**kwargs):return None
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    cfg=read(ROOT/'FULL-CFG-TEMPLATE.json');recipe=read(ROOT/'ARM-RECIPE.json')
    base='http://'+cfg['server']['listen'];vector=cfg['cache']['l3']['vector_store']
    scroll=vector['address']+'/collections/'+vector['collection']+'/points/scroll'
    out=Path(claim['run_root'])/a.arm/'client';out.mkdir(parents=True,exist_ok=False)
    records=[];controls=[]
    def call(label,url,method='GET',body=None,headers=None):
        check(a.grant,a.grant_sha256,a.claim,'client',a.arm)
        require(urlsplit(url).hostname=='127.0.0.1','nonloopback refused')
        begin=time.time();event={'label':label,'url':url,'method':method,'started_unix':begin,'headers':[],
            'status':None,'read_complete':False,'error':None};raw=b''
        try:
            req=urllib.request.Request(url,data=body,headers=headers or {},method=method)
            timeout=min(1 if label.startswith('boot-') else 5,claim['work_deadline_unix']-time.time(),claim['work_deadline_monotonic']-time.monotonic())
            require(timeout>0,'request dispatch deadline reached')
            try:resp=opener.open(req,timeout=timeout)
            except urllib.error.HTTPError as error:resp=error
            with resp:
                event['status']=resp.status;event['headers']=list(resp.headers.items())
                try:raw=resp.read(1024*1024+1);require(len(raw)<=1024*1024,'response body cap exceeded');event['read_complete']=True
                except Exception as error:
                    raw=getattr(error,'partial',raw);event['error']=str(error)
        except Exception as error:event['error']=str(error)
        event['ended_unix']=time.time();event['body_file']=label+'.body';event['body_sha256']=hashlib.sha256(raw).hexdigest()
        (out/event['body_file']).write_bytes(raw);save(out/(label+'.response.json'),event)
        return event,raw
    def control(label,url,method='GET',obj=None):
        body=json.dumps(obj).encode() if obj is not None else None
        event,raw=call(label,url,method,body,{'Authorization':'Bearer '+read(ROOT/'PUBLIC-CASE.json')['public_credential']['value'],
            'Content-Type':'application/json'})
        controls.append(event)
        require(event['status']==200 and event['read_complete'],'control response incomplete: '+label)
        return json.loads(raw)
    result={'state':'INCOMPLETE','arm':a.arm,'records':records,'controls':controls,'readiness':{'ready':False},
        'no_final_lookup_or_adoption_judgment_until_access_log_join':True}
    try:
        boot_started=time.monotonic()
        for i in range(40):
            require(time.monotonic()-boot_started<10,'gateway startup readiness timeout')
            try:
                control(f'boot-{i}',base+'/healthz');break
            except Exception:
                if i==39:raise
                time.sleep(.1)
        empty=control('initial-points',scroll,'POST',{'limit':2,'with_payload':True,'with_vector':True})
        require(empty['result']['points']==[],'public collection is not empty')
        stats=control('initial-stats',base+'/debug/cache')
        require(stats['semantic_l3']['stores']==0 and stats['semantic_l3']['stage1_index']['entries']==0,'gateway state is not fresh')
        arm=next(x for x in recipe['arms'] if x['arm']==a.arm)
        for stage in arm['stages']:
            phase=stage['phase'];body=(ROOT/stage['body_file']).read_bytes()
            (out/(phase+'.request.body')).write_bytes(body);save(out/(phase+'.request.headers.json'),stage['headers'])
            event,raw=call(phase,base+'/v1/chat/completions','POST',body,stage['headers'])
            records.append(dict(stage,input_body_sha256=hashlib.sha256(body).hexdigest(),response=event))
            require(event['status']==200 and event['read_complete'] and answer(raw),'business response incomplete/wrong: '+phase)
            if phase=='seed':
                require(raw==(ROOT/'responses/origin-seed.json').read_bytes(),'seed did not return exact public origin body')
                seed=raw;started=time.monotonic()
                for i in range(40):
                    stats=control(f'ready-stats-{i}',base+'/debug/cache')['semantic_l3']
                    points=control(f'ready-points-{i}',scroll,'POST',{'limit':2,'with_payload':True,'with_vector':True})['result']['points']
                    if len(points)==1:
                        payload=points[0]['payload']
                        value=base64.b64decode(payload['value'],validate=True)
                        if value==seed and payload['expires_at']>time.time()+5 and stats['stores']==1 and stats['dropped_profiles']==0 and stats['stage1_index']['ready'] and stats['stage1_index']['entries']==1:
                            result['readiness']={'ready':True,'source':'independent per-arm stats+actual Mock protocol profile read',
                                'point':points[0],'stats':stats,'seed_body_sha256':hashlib.sha256(seed).hexdigest(),
                                'at_unix':time.time(),'expires_at':payload['expires_at'],'no_background_request_id_claim':True}
                            break
                    require(time.monotonic()-started<20,'index/profile visibility timeout')
                    time.sleep(.5)
                require(result['readiness']['ready'],'not ready; probe not dispatched')
        result['state']='CAPTURED_NOT_EVALUATED'
    except Exception as error:result['first_error']=str(error)
    finally:save(out/'CAPTURE.json',result)
    require(result['state']=='CAPTURED_NOT_EVALUATED',result.get('first_error','capture incomplete'))

def evaluate(a):
    inspect()
    request=read(ROOT/'EXECUTION-REQUEST.json');runroot=(ROOT/'runs'/request['run_id']).resolve()
    rows=[]
    denominator_reports=[]
    for arm in request['arm_order']:
        on=arm.endswith('ON')
        cap_path=runroot/arm/'client/CAPTURE.json'
        if not cap_path.exists():
            rows.append({'arm':arm,'state':'NOT_RUN','overall':'UNKNOWN'});continue
        cap=read(cap_path);log_events=[];parse_fail=0
        for name in ('gateway.stdout.log','gateway.stderr.log'):
            p=runroot/arm/name
            if not p.exists():continue
            for line in p.read_text(encoding='utf-8-sig',errors='replace').splitlines():
                try:d=json.loads(line)
                except ValueError:parse_fail+=1;continue
                if isinstance(d,dict):log_events.append(d)
        private=[x for x in log_events if 'l3_diagnostic' in x]
        # Export actual private records only. OFF normal request reports are not
        # converted into fake UNKNOWN trace rows. Unexpected OFF traces are kept
        # and counted as failures rather than discarded to force zero.
        import importlib.util
        exporter_path=read(ROOT/'RUNTIME-PINS.json')['exporter']['path']
        spec=importlib.util.spec_from_file_location('bound_public_exporter',exporter_path)
        exporter=importlib.util.module_from_spec(spec);spec.loader.exec_module(exporter)
        exported=[]
        for event in private:
            diagnostic=event.get('l3_diagnostic')
            exported.append(exporter.convert(event.get('request_id'),read(ROOT/'PUBLIC-CASE.json')['case_identity_sha256'],
                diagnostic.get('stages') if isinstance(diagnostic,dict) else None))
        private_file=runroot/arm/'PRIVATE-DIAGNOSTICS.jsonl'
        private_file.write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in exported),encoding='utf-8')
        denominator={'arm':arm,'setup_seed_requests':{'expected':1,'sent':sum(x['phase']=='seed' for x in cap['records']),
                'actual_associated':0,'missing':None,'discarded':'UNKNOWN_NO_PRODUCTION_COUNTER'},
            'business_probe_requests':{'expected':1,'sent':sum(x['phase']=='probe' for x in cap['records']),
                'actual_associated':0,'missing':None,'discarded':'UNKNOWN_NO_PRODUCTION_COUNTER'},
            'normal_request_association':{'expected':2,'actual_associated':0,'missing':None,'discarded':'UNKNOWN_NO_PRODUCTION_COUNTER'},
            'private_diagnostics':{'expected':2 if on else 0,'applicability':'EXPECTED_GATE_ELIGIBLE' if on else 'NOT_APPLICABLE_SWITCH_OFF',
                'actual_log_records':len(private),'actual_export_records':len(exported),'actual_associated':0,
                'actual_associated_seed':0,'actual_associated_probe':0,'production_gate_eligible_counter':'UNKNOWN_NOT_EXPOSED',
                'missing_expected':None if on else 'NOT_APPLICABLE','unexpected_OFF_failure':not on and bool(private),
                'discarded':'UNKNOWN_NO_PRODUCTION_COUNTER'},
            'candidate_stage_denominators':{'production_candidate_total':'UNKNOWN','dropped_candidates':'UNKNOWN',
                'production_stage_event_total':'UNKNOWN','dropped_stage_events':'UNKNOWN',
                'observed_exported_stages':sum(len(x.get('steps',{})) for x in exported),
                'observed_stage_event_records':sum(len(y.get('events',[])) for x in exported for y in x.get('steps',{}).values()),
                'expected':'UNKNOWN_PRODUCTION_DENOMINATOR','missing':'UNKNOWN_UNOBSERVED_IS_NOT_REJECTED','discarded':'UNKNOWN',
                'captured_candidate_observations':[{'request_sha256':x['request_sha256'],'stage':stage,
                    'raw_returned_count':event.get('raw_returned_count'),'captured_count':event.get('captured_count'),
                    'eligible_captured_count':event.get('eligible_returned_point_count'),'truncated':event.get('truncated'),
                    'whole_scope_universe_complete':event.get('whole_scope_universe_complete'),'global_ANN_rank':'UNKNOWN'}
                    for x in exported for stage,step in x.get('steps',{}).items() if stage=='store_candidates' for event in step['events']],
                'scope':'Only recorded returned/captured candidates; not whole scope universe or global ANN rank',
                'per_request_branch_applicability':[{'request_sha256':x['request_sha256'],'branch':x.get('actual_branch'),
                    'coverage':x.get('step_coverage'),'earliest_unobserved':x.get('earliest_unobserved_step_in_declared_order')} for x in exported]}}
        denominator_reports.append(denominator)
        seed=(runroot/arm/'client/seed.body').read_bytes() if (runroot/arm/'client/seed.body').exists() else None
        for stage in cap['records']:
            event=stage['response'];body=(runroot/arm/'client'/event['body_file']).read_bytes();rid=header(event,'X-Request-Id')
            matches=[x for x in log_events if rid and x.get('request_id')==rid and x.get('path')=='/v1/chat/completions' and x.get('trace_index')==int(stage['headers']['X-Trace-Index'])]
            log=matches[0] if len(matches)==1 else None
            correlated=bool(log and event['status']==log.get('status'))
            diagnostic=log.get('l3_diagnostic') if log else None
            diag_correlated=bool(correlated and isinstance(diagnostic,dict) and diagnostic.get('request_id')==rid)
            if correlated:denominator['normal_request_association']['actual_associated']+=1
            stage_bucket='setup_seed_requests' if stage['phase']=='seed' else 'business_probe_requests'
            if correlated:denominator[stage_bucket]['actual_associated']+=1
            if diag_correlated:
                denominator['private_diagnostics']['actual_associated']+=1
                denominator['private_diagnostics']['actual_associated_'+stage['phase']]+=1
            states=diagnostic.get('stages',[]) if isinstance(diagnostic,dict) else []
            stage_is_v2=bool(states) and all(isinstance(s,dict) and s.get('diagnostic_version')==2 for s in states)
            source='UNKNOWN';lookup='UNKNOWN';lookup_basis=None;conflict=False
            hs,ho,hl=(header(event,n) for n in ('X-Cache-Status','X-Cache-Outcome','X-Cache-Layer'))
            consistent=bool(correlated and hs==log.get('cache_status') and ho==log.get('cache_outcome') and (hl==log.get('cache_layer') if hl else not log.get('cache_layer')))
            normal_path=not any(k.startswith(('request_execution_','semantic_overlap_')) for k in log or {})
            body_complete=event['read_complete'] and event['error'] is None and event['status']==200
            if consistent:
                if hs=='HIT' and ho=='STORED_HIT' and hl=='L3' and body_complete and body==seed and header(event,'X-Backend-Id') is None and not log.get('error') and log.get('delivery_complete') is not False:source='L3_ADOPTED'
                elif hs=='HIT' and hl in ('L1','L2'):source='EXACT_'+hl
                elif hs=='MERGED' or ho=='MERGE_WAITER':source='MERGED'
                elif hs=='MISS' and header(event,'X-Backend-Id')=='public-origin-area-126' and log.get('backend_id')=='public-origin-area-126' and body_complete:source='ORIGIN'
            if correlated and normal_path and log.get('semantic_query_observed') is True and header(event,'X-Semantic-Query-Ms') is not None:
                if on and stage_is_v2 and diag_correlated:
                    returns=[s for s in states if s.get('stage')=='lookup_return' and s.get('observed') is True and type(s.get('hit')) is bool]
                    finals=[s for s in states if s.get('stage')=='final']
                    branches=[s.get('path') for s in states if s.get('stage')=='lookup_branch']
                    if len(returns)==1 and len(finals)==1 and branches==['normal']:
                        got='HIT' if returns[0]['hit'] else 'MISS'
                        want='HIT' if finals[0].get('outcome')=='HIT' else 'MISS' if finals[0].get('outcome') in ('MISS','failure_open') else 'UNKNOWN'
                        if got==want and returns[0].get('reason')==log.get('semantic_reason'):lookup=got;lookup_basis='Actual same-request version2 return+final+normal branch'
                        else:conflict=True
                elif not on and diagnostic is None:
                    if source=='L3_ADOPTED' and log.get('semantic_reason')=='accepted':lookup='HIT';lookup_basis='Independent OFF served-L3 witness and fixed synchronous M11 Hit branch'
                    elif source=='ORIGIN' and log.get('semantic_reason'):lookup='MISS';lookup_basis='Independent OFF ordinary MISS continuation after observed synchronous lookup; subtype retained'
            if not on and private:conflict=True
            if log and (not normal_path):conflict=True
            opaque_ok=None
            if on and isinstance(diagnostic,dict):
                serialized=json.dumps({k:v for k,v in diagnostic.items() if k!='request_id'},ensure_ascii=False)
                public=read(ROOT/'PUBLIC-CASE.json')
                forbidden=[public['tenant'],public['model'],public['model_revision'],public['knowledge_revision'],
                    public['context']['system'],read(ROOT/'requests/seed.json')['messages'][-1]['content'],read(ROOT/'requests/probe.json')['messages'][-1]['content']]
                point_id=cap.get('readiness',{}).get('point',{}).get('id')
                if point_id:forbidden.append(point_id)
                raw_leak=any(x in serialized for x in forbidden)
                scopes=[s.get('query_scope_values') for s in states if s.get('stage')=='query_scopes']
                import re
                expected_scopes={'tenant_scope','model_scope','revision_scope','knowledge_scope','constraint_scope','extra_scope','prompt_scope'}
                if raw_leak:opaque_ok=False;conflict=True
                elif stage_is_v2 and len(scopes)==1 and isinstance(scopes[0],dict) and set(scopes[0])==expected_scopes:
                    opaque_ok=all(re.fullmatch('[0-9a-f]{64}',str(v)) for v in scopes[0].values())
                    if not opaque_ok:conflict=True
            ready=bool(cap['readiness'].get('ready'))
            if stage['phase']=='probe' and ready and event['ended_unix']>=cap['readiness']['expires_at']:source='UNKNOWN';ready=False
            business='PASS' if body_complete and answer(body) else 'FAIL' if event['read_complete'] and event['status']==200 else 'UNKNOWN'
            verdict='UNKNOWN'
            if conflict or business=='FAIL':verdict='FAIL'
            elif correlated and business=='PASS':
                if on and (not diag_correlated or opaque_ok is not True):verdict='UNKNOWN'
                elif stage['phase']=='seed':verdict='PASS' if source=='ORIGIN' and lookup=='MISS' and body==(ROOT/'responses/origin-seed.json').read_bytes() else 'UNKNOWN'
                elif ready and source=='L3_ADOPTED' and lookup=='HIT':
                    exact_miss=(not on) or any(s.get('stage')=='exact_lookup' and s.get('outcome')=='MISS' for s in states)
                    verdict='PASS' if exact_miss else 'UNKNOWN'
                elif ready and source in ('ORIGIN','EXACT_L1','EXACT_L2','MERGED'):verdict='FAIL'
            rows.append({'arm':arm,'phase':stage['phase'],'input_id':stage['input_id'],'gateway_request_id':rid,
                'request_correlation':'PASS' if correlated else 'UNKNOWN','business':business,
                'http_status_observed':event['status'],
                'semantic_lookup_return':lookup,'lookup_basis':lookup_basis,'semantic_reason':log.get('semantic_reason') if log else None,
                'lookup_failure_or_timeout':{k:log.get(k) for k in ('semantic_failure_open','semantic_timeout','semantic_busy_skip')} if log else {},
                'final_served_source':source,'readiness_independently_observed':ready,'overall':verdict,
                'diagnostic_opaque_fields':opaque_ok,'candidate_A_B':'NOT_OBSERVED_NOT_REQUIRED_FOR_THIS_SINGLE_POSITIVE_CASE',
                'diagnostic_association':'PASS' if diag_correlated else 'UNKNOWN' if on else 'NOT_APPLICABLE',
                'log_matches':len(matches),'nonjson_log_lines_retained':parse_fail})
        denominator['normal_request_association']['missing']=2-denominator['normal_request_association']['actual_associated']
        for bucket in ('setup_seed_requests','business_probe_requests'):
            denominator[bucket]['missing']=1-denominator[bucket]['actual_associated']
        if on:denominator['private_diagnostics']['missing_expected']=max(0,2-denominator['private_diagnostics']['actual_associated'])
    verdict='PASS' if len(rows)==8 and all(x.get('overall')=='PASS' for x in rows) and all(x['private_diagnostics']['actual_log_records']==x['private_diagnostics']['expected'] for x in denominator_reports) else 'FAIL' if any(x.get('overall')=='FAIL' for x in rows) or any(x['private_diagnostics']['unexpected_OFF_failure'] for x in denominator_reports) else 'UNKNOWN'
    out=runroot/'OFFLINE-EVALUATION.json';save(out,{'overall':verdict,'rows':rows,'denominators':denominator_reports,'scope':'One controlled real-handler case with Mock dependencies only; not real Qdrant/model/performance',
        'evaluation_performed_no_network':True,'parent_actual_exit_and_return_review_separate':True})
    print(json.dumps({'overall':verdict,'result':str(out)}))

def main():
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest='command');sub.add_parser('inspect')
    sub.add_parser('evaluate');c=sub.add_parser('capture');add_grant_arguments(c);c.add_argument('--arm',choices=['01-OFF','02-ON','03-ON','04-OFF'],required=True)
    a=p.parse_args()
    if a.command in (None,'inspect'):print(json.dumps(inspect()));return
    if a.command=='evaluate':evaluate(a);return
    capture(a)
if __name__=='__main__':main()
