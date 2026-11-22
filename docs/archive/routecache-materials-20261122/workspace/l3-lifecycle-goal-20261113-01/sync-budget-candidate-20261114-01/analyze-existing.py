"""Exact three historical public R0 arms; one prespecified400ms hypothesis, no load."""
from pathlib import Path
import hashlib,json,math
ROOT=Path(__file__).resolve().parent
DATA=ROOT.parent.parent/'routecache-origin-routing-goal-20261113-01/runs/routing-v12-cap16-screen-02'
EXPERIMENT_MS=400
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
read=lambda p:json.loads(p.read_text(encoding='utf-8-sig'))
encode=lambda x:json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()
def q(values,p):
    values=sorted(values);at=(len(values)-1)*p;lo=math.floor(at);hi=math.ceil(at)
    return values[lo]+(values[hi]-values[lo])*(at-lo) if values else None
def save(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

def main():
    out=ROOT/'evidence';out.mkdir(exist_ok=False)
    arms=[];targets=[];risk=[];tail_rows=[];inputs={};ledger=[]
    for name,expected_count,expected_target in [('01-G-R0',1668,8),('04-G-R0',1665,8),('05-G-R0',1679,0)]:
        arm=DATA/name;audited=arm/'gateway/requests-audited.json';log=arm/'gateway/instance/gateway.log'
        rows=read(audited);assert len(rows)==expected_count
        events={};nonjson=0
        for line_no,line in enumerate(log.read_text(encoding='utf-8-sig').splitlines(),1):
            try:event=json.loads(line)
            except ValueError:nonjson+=1;continue
            if isinstance(event,dict) and event.get('request_id'):
                events.setdefault(event['request_id'],[]).append((line_no,event))
        successful=[x for x in rows if x['success']];threshold=q([x['native_ttft_ms'] for x in successful],.99)
        picked=[];hits=[];cohorts={}
        for index,row in enumerate(rows):
            gid=row['gateway_request_id'];matches=events.get(gid,[])
            # A unique full access row, not a last-write dictionary, binds every used record.
            if row['native_ttft_ms']>=threshold:
                assert len(matches)==1,('ambiguous tail log',name,gid)
                line_no,event=matches[0]
                item={'arm':name,'audited_json_pointer':'/'+str(index),'gateway_log_line':line_no,
                    'gateway_request_id':gid,'cohort':row['cohort'],'sequence':row['sequence'],
                    'cache_status':row['cache_status'],'cache_layer':row['cache_layer'],
                    'TTFT_ms':row['native_ttft_ms'],'L3_ms':row['l3_ms'],
                    'canonical_audited_row_sha256':hashlib.sha256(encode(row)).hexdigest(),
                    'canonical_gateway_row_sha256':hashlib.sha256(encode(event)).hexdigest(),
                    'request_source_ref':str(audited),'gateway_source_ref':str(log)}
                is_target=row['cohort']=='REPEAT' and row['cache_status'] not in ('HIT','MERGED') and (row.get('l3_ms') or 0)>=990
                item['target_timeout_group']=is_target;tail_rows.append(item)
                if is_target:
                    assert event.get('semantic_reason')=='timeout' and event.get('semantic_overlap_enabled') is True
                    assert event.get('semantic_sync_budget_ms')==1000
                    begin=event['semantic_overlap_lookup_start_elapsed_ns'];done=event['semantic_overlap_lookup_done_elapsed_ns']
                    upstream=event['semantic_overlap_do_return_elapsed_ns'];start=event['semantic_overlap_do_start_elapsed_ns']
                    assert type(upstream) is int and upstream<done
                    timing={'reason':'timeout','overlap':True,'sync_budget_ms':1000,
                        'lookup_start_ns':begin,'lookup_done_ns':done,'upstream_Do_start_ns':start,
                        'upstream_Do_return_headers_ns':upstream,'headers_to_lookup_done_ms':(done-upstream)/1e6,
                        'headers_return_relative_semantic_start_ms':(upstream-begin)/1e6,
                        'headers_returned_before400_deadline':upstream<=begin+EXPERIMENT_MS*10**6,
                        'body_ready_at400':'UNKNOWN; Do return proves response/headers, not body production/readiness',
                        'actual_body_first_visible_TTFT_ms':row['native_ttft_ms']}
                    picked.append(dict(item,**timing));targets.append(dict(item,**timing))
            if row.get('correct_l3_hit'):
                hits.append(row)
                if row.get('l3_ms') is not None and row['l3_ms']>EXPERIMENT_MS:
                    assert len(matches)==1
                    line_no,event=matches[0]
                    risk.append({'arm':name,'gateway_request_id':gid,'sequence':row['sequence'],
                        'audited_json_pointer':'/'+str(index),'gateway_log_line':line_no,'L3_ms':row['l3_ms'],
                        'TTFT_ms':row['native_ttft_ms'],'existing_correct_L3_hit':True,
                        'potential_lost_opportunity_not_counterfactual_result':True,
                        'upstream_Do_start_ns':event.get('semantic_overlap_do_start_elapsed_ns'),
                        'upstream_Do_return_ns':event.get('semantic_overlap_do_return_elapsed_ns'),
                        'source':str(audited),'canonical_row_sha256':hashlib.sha256(encode(row)).hexdigest()})
            group=row['cohort']+'/'+('HIT' if row['cache_status'] in ('HIT','MERGED') else 'MISS')
            cohorts.setdefault(group,[]).append(row)
        assert len(picked)==expected_target
        refs=[audited,log,arm/'manifest.json',arm/'gateway/instance/config.json',arm/'gateway/instance/started.json',arm/'inputs.jsonl',arm/'labels.jsonl',arm/'bank-before.json']
        for path in refs:
            assert path.exists(),str(path)
            inputs[str(path)]={'path':str(path),'sha256':sha(path)}
        started=read(arm/'gateway/instance/started.json');cfg=read(arm/'gateway/instance/config.json')
        ledger.append({'arm':name,'actual_gateway_sha256':started.get('executable_sha256'),
            'actual_gateway_argv':started.get('command'),'actual_sync_budget_ms':cfg['cache']['l3']['sync_budget_ms'],
            'actual_execution_core':cfg['cache']['l3'].get('execution_core'),
            'actual_overlap':cfg['cache']['l3'].get('overlap_upstream'),
            'scope':'Historical source/build, not new joint900 timing qualification'})
        arms.append({'arm':name,'requests':len(rows),'success':len(successful),'native_TTFT_P99_ms':threshold,
            'P99_tail_requests':sum(x['native_ttft_ms']>=threshold for x in successful),'target_requests':len(picked),
            'correct_L3_hits':len(hits),'correct_L3_hit_max_elapsed_ms':max(x['l3_ms'] for x in hits),
            'correct_L3_hits_after400':sum(x['l3_ms']>400 for x in hits),
            'cohort_final_status':{k:{'requests':len(v),'TTFT_p99_ms':q([x['native_ttft_ms'] for x in v],.99),
                'L3_ms_p99':q([x['l3_ms'] for x in v if x.get('l3_ms') is not None],.99)} for k,v in cohorts.items()},
            'non_JSON_gateway_lines':nonjson})
    assert len(targets)==16 and len(tail_rows)==51 and len(risk)==2
    assert all(x['headers_returned_before400_deadline'] for x in targets)
    for name,items in [('TARGET16.jsonl',targets),('TAIL51.jsonl',tail_rows),('CORRECT-HIT-RISK2.jsonl',risk)]:
        (out/name).write_text(''.join(encode(x).decode()+'\n' for x in items),encoding='utf-8')
    save(out/'INPUTS-SHA256.json',inputs);save(out/'HISTORICAL-EXECUTION-IDENTITY.json',ledger)
    summary={'state':'ACTUAL_OLD_PUBLIC_REQUESTS_RECOMPUTED_NO_NEW_NATIVE','factor':'cache.l3.sync_budget_ms',
        'control_ms':1000,'single_prespecified_candidate_ms':EXPERIMENT_MS,'arms':arms,
        'all_requests':sum(x['requests'] for x in arms),'all_P99_tail_requests':51,'target_timeouts':16,
        'target_fraction_of_tail':16/51,'target_fraction_all':16/sum(x['requests'] for x in arms),
        'target_all_in_initial_dispatch32':all(x['sequence']<32 for x in targets),
        'upstream_headers_return_ms_relative_semantic_start_range':[min(x['headers_return_relative_semantic_start_ms'] for x in targets),max(x['headers_return_relative_semantic_start_ms'] for x in targets)],
        'headers_to_lookup_completion_ms_range':[min(x['headers_to_lookup_done_ms'] for x in targets),max(x['headers_to_lookup_done_ms'] for x in targets)],
        'correct_L3_hits':sum(x['correct_L3_hits'] for x in arms),'historical_correct_hit_opportunities_after400':len(risk),
        'mechanism':'Candidate ends lookup wait earlier so an already-started/returned upstream can be selected/delivered earlier; does not move recorded RPC start earlier.',
        'value_rationale':'400ms lies above all16 observed response-header returns (max311.384ms) and below all3 observedP99 cutoffs(min416.447ms); one round value is preregistered, no parameter sweep. Two correcthits422/427ms are explicit opportunity risks.',
        'limits':['All16 targets are early dispatch indices<32; startup/generalization risk retained.',
            '05 tail17 has no target; all tail causes/40-30 target cannot be solved/inferred from this group.',
            'Header readiness is observed; body readiness at400 and new-source scheduling/cancellation effects UNKNOWN.',
            'No counterfactual TTFT/TPOT/RPS fabricated. Earlier unbuffered delivery may increase receiveTPOT/ITL while serverTPOT unchanged.',
            'Correct-hit opportunity risk2/1725 is not predicted new-run loss; origin work/CPU and cancelled work must be measured.',
            'Historical source/build differs from joint900/next900-02. No runtime PASS or benefit transfers.',
            'Old161 unknown internal stages remain UNKNOWN; no semantic bank/model/private792/future answers read.'],
        'new_Go_HTTP_native':0}
    save(out/'SUMMARY.json',summary)
    print(json.dumps({'requests':summary['all_requests'],'tail51':51,'target16':16,'correct_hit_risk':2,'candidate_ms':400,'new_native':'NOT_RUN'}))

if __name__=='__main__':main()
