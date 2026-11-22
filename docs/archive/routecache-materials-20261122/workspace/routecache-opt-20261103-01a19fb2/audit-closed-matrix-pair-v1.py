"""Independent read-only closed-pair audit; no services/preflight/reservation."""
from collections import Counter,defaultdict
import argparse,csv,hashlib,json,math
from pathlib import Path
import matrix_timed_controller_v2 as controller
import matrix_timed_verify_v2 as verifier
import matrix_report_v1 as reporter
from archive_replace import original_process_state
from record_end_observation_gate_v2 import verify as marker_verify

BASE=Path(__file__).resolve().parent
ROOT=BASE/'matrix-001'
def read(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def audit(C):
    assert C in (4,8,16,32,64)
    tag=f'c{C:03d}';report_path=ROOT/f'report-{tag}/pair-summary.json'
    pair=read(report_path);ledger=(BASE/'load-ledger.jsonl').read_bytes();reporter_sha=sha(reporter.__file__)
    assert pair['C']==C and pair['reporter_sha256']==reporter_sha and pair['formal_pairs_added']==0
    protocol,graph=controller.verify_frozen(C)
    assert graph.acquire.verify_identity(ROOT)['diagnostic_binary']['sha256']==pair['runtime_sha256']=='c69242dd757d9b34fec30930e96110441c6a071e93e88f5036e65d9f8a58c16e'
    summary={};out_details={};source={str(report_path):sha(report_path)}
    for name,role,arm,state in [('D','direct','baseline','nc'),('O','gateway','l3','nt')]:
        batch=ROOT/'batches'/f'{tag}-{role}';gp=batch/'matrix-integrity-verification.json';mp=batch/'record-end-observation-verification.json'
        frozen=read(gp);fresh=verifier.verify(batch,ROOT/f'data/{tag}/labels.jsonl',cap=controller.tier(C)['cap'],concurrency=C,arm=arm,protocol=ROOT/f'protocol-{tag}.json')
        assert frozen['passed'] and fresh['passed'] and fresh['issued_count']==frozen['issued_count']
        assert fresh['native_counters']==frozen['native_counters'] and fresh['strict_result']['counts']==frozen['strict_result']['counts']
        assert fresh['expected_UUID_start']==frozen['expected_UUID_start'] and not fresh['native_counters']['errors'] and not fresh['native_counters']['cancelled']
        closure=controller.parent_gate.native_parent_closure(batch)
        marker=marker_verify(batch/'artifacts/native-record-end-v1',fresh['expected_UUID_start'],expected_count=fresh['issued_count'])
        assert marker['passed'];controller.parent_gate.bind_parent_closure_to_gate(closure,marker)
        assert controller.processor_links(batch,fresh,marker)['covered_requests']==fresh['issued_count']
        role_close=read(ROOT/tag/state/'role-closed.json');assert role_close['closed'] and role_close['error'] is None and not role_close['surviving_owned_pids']
        backend=[]
        for p in role_close['processes']:
            current=original_process_state(p['pid'],p['create_time']);assert current['state'] in ('original_exited','pid_absent_original_exited','pid_reused_original_exited');backend.append({'name':p['name'],'pid':p['pid'],'create_time':p['create_time'],'current':current})
        for filename in ['final-resource-check.json','final-role-resource-check.json']:
            r=read(batch/filename);assert r['passed'] and not r['failures'];source[str(batch/filename)]=sha(batch/filename)
        if role=='gateway':assert len(graph.acquire.verify_actual_config(batch,'control-2ms')['normalized_config_sha256'])==64
        computed,detail=reporter.arm(batch,gp,mp)
        reported=dict(pair['arms'][name])
        reported['verification']=str(Path(reported['verification']).resolve())
        reported['source_sha256']={str(Path(k).resolve()):v for k,v in reported['source_sha256'].items()}
        assert computed==reported
        assert computed['whole_request_TPOT_mean_ms_per_Mock_unit']==fresh['strict_result']['independent_request_arithmetic_mean_tpot_ms']
        with (ROOT/f'report-{tag}'/f'{name}-requests.csv').open(encoding='utf-8-sig',newline='') as f:export=list(csv.DictReader(f))
        assert len(export)==fresh['issued_count'] and {x['client_uuid'] for x in export}==set(fresh['expected_UUID_start'])
        traces={r['metadata']['x_request_id']:r for r in verifier.rows(batch/'artifacts/profile_export.jsonl')}
        groups=defaultdict(lambda:[0,0]);observed=Counter()
        for row in detail:
            h={k.lower():value for k,value in traces[row['client_uuid']]['trace_data']['response_headers'].items()}
            assert (row['cache_status'],row['layer'],row['outcome'],row['response_request_id'])==(h.get('x-cache-status'),h.get('x-cache-layer'),h.get('x-cache-outcome'),h.get('x-request-id'))
            path='DIRECT_MOCK' if role=='direct' else 'L3' if h.get('x-cache-status')=='HIT' and h.get('x-cache-layer')=='L3' else 'MISS'
            assert row['path']==path
            if role=='gateway' and row['cohort']=='NEW':assert path=='MISS'
            observed[path]+=1
            for key in ['ALL',row['cohort'],path,row['cohort']+'/'+path]:groups[key][0]+=1;groups[key][1]+=row['output_Mock_units']
        for key,(count,units) in groups.items():assert computed['groups'][key]['requests']==count and computed['groups'][key]['output_units']==units
        assert all(computed['groups'][key]['requests']==0 for key in ('L1','L2','MERGED'))
        samples=[json.loads(x) for x in (batch/'resources.jsonl').read_text().splitlines() if x.strip()]
        assert computed['resources']['inventory_error_samples']==0 and computed['resources']['minimum_available_memory_bytes']==min(x['available_memory_bytes'] for x in samples)
        summary[name]={'issued':fresh['issued_count'],'actual_cohorts':fresh['actual_issued_cohorts'],'errors':0,'cancelled':0,'headers_paths':dict(observed),'output_counts':fresh['strict_result']['counts'],'read_marker_occupancy':computed['observed_read_marker_concurrency_by_tier'],'resource_gates_passed':True,'native_IDctime_closed':len(closure['actual_native_identities']),'backend_closed':backend}
        source.update({str(gp):sha(gp),str(mp):sha(mp)});out_details[name]=detail
    for value in pair['comparisons'].values():assert math.isclose(value['reduction'],(value['D']-value['O'])/value['D'],abs_tol=1e-14)
    gate=read(ROOT/'batches'/f'{tag}-gateway/matrix-integrity-verification.json');scalars=gate['gateway_scalar_observations']['scalar_records'];byid={r['request_id']:r for r in scalars};assert len(byid)==len(out_details['O']) and set(byid)=={r['response_request_id'] for r in out_details['O']}
    reasons=defaultdict(Counter);joined=[]
    for row in out_details['O']:
        scalar=byid[row['response_request_id']];reason=scalar['semantic_reason'];reasons[row['cohort']][reason]+=1;attempts=scalar['segments_ns'].get('attempts',[]);first=scalar['gateway_observation'].get('upstream_first_visible')
        joined.append({'label_id':row['label_id'],'response_request_id':row['response_request_id'],'cohort':row['cohort'],'path':row['path'],'reason':reason,'client_TTFT_ms':row['ttft_ms'],'handler_to_dispatch_ns':attempts[0].get('handler_to_dispatch_ns') if attempts else None,'handler_to_upstream_first_visible_ns':first['elapsed_ns'] if first is not None else None})
    assert (BASE/'load-ledger.jsonl').read_bytes()==ledger and sha(reporter.__file__)==reporter_sha
    result={'schema':'closed_matrix_pair_independent_review_v1','C':C,'accepted_integrity':True,'all_performance_targets_passed':pair['all_performance_targets_passed'],'formal_pairs_added':0,'candidate_runtime_sha256':pair['runtime_sha256'],'comparisons':pair['comparisons'],'arms':summary,'O_reason_counts_full_cohort_denominators':{key:{'counts':dict(value),'denominator':sum(value.values())} for key,value in reasons.items()},'O_slowest_TTFT_top5':sorted(joined,key=lambda x:x['client_TTFT_ms'],reverse=True)[:5],'source_sha256':source,'reporter_sha256':reporter_sha,'auditor_source_sha256':sha(__file__),'ledger_sha256_unchanged':hashlib.sha256(ledger).hexdigest(),'no_pressure_preflight_reservation_charge_globalinventory':True,'limitations':['60s exploratory only, not formal600s or real-model qualification.','FullHTTP return and precise backend arrival remain unmeasured. Tail stages are same-request observations; no subtraction of population P99s.']}
    target=ROOT/f'{tag}-pair-independent-review-v1.json'
    with target.open('x',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print(json.dumps({'C':C,'accepted_integrity':True,'performance':pair['all_performance_targets_passed'],'review_sha256':sha(target),'O_reason_counts':result['O_reason_counts_full_cohort_denominators'],'O_tail5':result['O_slowest_TTFT_top5']},ensure_ascii=False))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('concurrency',type=int);audit(p.parse_args().concurrency)
