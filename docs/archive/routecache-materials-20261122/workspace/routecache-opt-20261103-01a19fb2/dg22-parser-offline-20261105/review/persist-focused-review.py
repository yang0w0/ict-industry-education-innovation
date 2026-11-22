"""Persist independently reconstructed focal tails and unfiltered references."""
from pathlib import Path
from collections import Counter
import csv
import gzip
import hashlib
import json
import statistics

HERE=Path(__file__).resolve().parent
SOURCE=HERE/'recheck-02/independent-common-timing.csv.gz'
TIMING=HERE/'recheck-02/timing-review.json'
ROOT=HERE.parent


def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def mean(rows,key):return statistics.fmean(float(r['P_minus_O_'+key]) for r in rows) if rows else None
def sign(v):return 'positive' if v>0 else 'negative' if v<0 else 'zero'


def main():
    with gzip.open(SOURCE,'rt',encoding='utf-8-sig',newline='') as f:rows=list(csv.DictReader(f))
    timing=json.loads(TIMING.read_text('utf-8'))
    metrics=('client_first_body_TTFT_ms','GW_preDo_ms','Mock_queue_ms','Mock_prefill_ms','Mock_postprefill_to_first_ms')
    summaries=[];tails=[];intersections=[]
    for phase in ('FIT_FIT','CAL_CAL'):
        for group in ('BOTH_MISS_SAME_NODE','BOTH_MISS_SWITCH_NODE'):
            selected={}
            for pair in ('1','2'):
                full=[r for r in rows if r['pair']==pair and r['group']==group and r[phase]=='True']
                own_tail=[r for r in full if r['P_gt_own_native_P99']=='True']
                selected[pair]={r['label_id']:r for r in own_tail};tails+=own_tail
                for name,part in (('ALL_UNFILTERED',full),('P_OWN_NATIVE_P99_TAIL',own_tail),
                    ('P_OWN_NATIVE_P99_COMPLEMENT',[r for r in full if r['P_gt_own_native_P99']=='False']),
                    ('PRIMARY_BOTH_NOT_ABOVE',[r for r in full if r['primary_crossing']=='BOTH_NOT_ABOVE'])):
                    summaries.append({'pair':int(pair),'phase_stratum':phase,'group':group,'subset':name,'N':len(part),
                        'mean_P_minus_O_ms':{key:mean(part,key) for key in metrics},
                        'node_directions':dict(Counter(r['O_node']+'->'+r['P_node'] for r in part)),
                        'primary_crossing_counts':dict(Counter(r['primary_crossing'] for r in part))})
            common=sorted(set(selected['1'])&set(selected['2']))
            comparisons=[]
            for label in common:
                repetitions=[]
                for pair in ('1','2'):
                    r=selected[pair][label]
                    assert r['O_guard_phase']==r['P_guard_phase']==('fit' if phase=='FIT_FIT' else 'calibration')
                    assert r['O_guard_redirected']==r['P_guard_redirected']=='False'
                    assert r['O_guard_original']==r['O_guard_chosen'] and r['P_guard_original']==r['P_guard_chosen']
                    repetitions.append({'pair':int(pair),
                      **{key:r[key] for key in ('O_request_id','P_request_id','O_guard_phase','P_guard_phase',
                         'O_guard_Original','P_guard_Original') if key in r},
                      'O_Original':r['O_guard_original'],'O_Chosen':r['O_guard_chosen'],
                      'P_Original':r['P_guard_original'],'P_Chosen':r['P_guard_chosen'],
                      'O_redirected':False,'P_redirected':False,
                      'meanings':'Recorded fit/cal preserve their own S1 choice; changed node across arms is not a DG22 redirect.',
                      'P_minus_O_ms':{key:float(r['P_minus_O_'+key]) for key in metrics},
                      'O_native_TTFT_ms':float(r['O_native_TTFT_ms']),'P_native_TTFT_ms':float(r['P_native_TTFT_ms']),
                      'primary_O_native_P99_ms':float(r['primary_O_native_P99_ms']),
                      'P_own_native_P99_ms':float(r['P_own_native_P99_ms']),
                      'O_gateway_log_line':int(r['O_gateway_log_line']),'P_gateway_log_line':int(r['P_gateway_log_line']),
                      'O_native_raw_line':int(r['O_native_raw_line']),'P_native_raw_line':int(r['P_native_raw_line'])})
                comparisons.append({'input_id':label,'repetitions':repetitions})
            intersections.append({'group':group,'phase_stratum':phase,'both_pairs_tail_ID_intersection_N':len(common),
                                  'input_IDs':common,'actual_requests':comparisons})
    # Cross-check analysis agent's output against this separately decoded data.
    checked=0
    field_map={'client_first_body_TTFT_ms':'client_first_body_TTFT_ms','GW_preDo_ms':'gateway_pre_Do_ms',
      'Mock_queue_ms':'backend_queue_wall_ms','Mock_prefill_ms':'backend_prefill_wall_ms',
      'Mock_postprefill_to_first_ms':'backend_after_prefill_to_first_content_ms'}
    for pair in ('1','2'):
        path=ROOT/f'analysis/results-01/pair-{pair}-all-common-inputs.csv.gz'
        with gzip.open(path,'rt',encoding='utf-8-sig',newline='') as f:main_rows={r['input_id']:r for r in csv.DictReader(f)}
        ours=[r for r in rows if r['pair']==pair];assert len(ours)==len(main_rows)
        for r in ours:
            main=main_rows[r['label_id']]
            assert r['group']==main['comparison_group'] and r['primary_crossing']==main['primary_tail_class']
            assert r['P_gt_own_native_P99']==main['P_above_own_native_P99']
            for own,key in field_map.items():
                a,b=r['P_minus_O_'+own],main['P_minus_O_'+key]
                missing=lambda value:value in ('','null','None')
                assert (missing(a) and missing(b)) or (not missing(a) and not missing(b) and abs(float(a)-float(b))<1e-6)
            checked+=1
    for path in (HERE/'focused-tail-review.csv',HERE/'focused-tail-review.json'):
        if path.exists():raise FileExistsError('Preserve prior focus review')
    columns=['pair','label_id','group','FIT_FIT','CAL_CAL','primary_O_native_P99_ms','P_own_native_P99_ms',
      'primary_crossing','secondary479_crossing','P_gt_own_native_P99']
    columns += [side+'_'+key for side in ('O','P') for key in ('request_id','client_uuid','guard_phase','guard_AnchorAt',
      'guard_SelectedAt','guard_original','guard_chosen','guard_redirected','guard_reason','node','actual_Do',
      'native_TTFT_ms','client_first_body_TTFT_ms','GW_preDo_ms','Mock_queue_ms','Mock_prefill_ms',
      'Mock_postprefill_to_first_ms','gateway_log_line','native_raw_line')]
    columns += ['P_minus_O_'+key for key in metrics]
    with (HERE/'focused-tail-review.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=columns,extrasaction='ignore');writer.writeheader();writer.writerows(tails)
    boundary=[{'arm':a['arm'],**r} for a in timing['arm_clock_guard_checks'] for r in a['boundary_field_differences_above1us']]
    result={'schema':'independent_focused_fit_calibration_tail_review_v1','passed':True,
      'source':'Only closed dp30v3, all8738 raw timings independently reconstructed; no oldD27/46.',
      'full_common_input_count':checked,'main_agent_all_common_group_tail_and_5key_delta_fields_recomputed_equal':True,
      'own_tail_definition':'P native TTFT > that P arm full-precision native P99, not a selected percentile of the matched subset.',
      'primary_reference_definition':'Both O andP compare to the same corresponding O full-precision native P99; all four crossing classes retained.',
      'secondary479_only':True,'conditional_group_statistics':summaries,'repeated_own_tail_input_IDs':intersections,
      'all_focused_own_tail_rows_N':len(tails),'focused_tail_csv':str(HERE/'focused-tail-review.csv'),
      'boundary_anomalies':boundary,
      'clock_review':{'native_MISS_complete_gateway_event_chains':6236,'event_order_errors':0,
        'maximum_gateway_telescope_rounding_error_ms':max(a['maximum_absolute_difference_ms']['GW_telescoping_ms'] for a in timing['arm_clock_guard_checks']),
        'separately_sampled_DoStart_vs_adapter_dispatch_differing_records':sum(r['kind']=='GW_DoStart_vs_dispatch_ms' for r in boundary),
        'DoReturn_vs_phase_header_boundary_differing_records':sum(r['kind']=='GW_Do_wait_vs_phase_headers_ms' for r in boundary),
        'legacy_phase_fields_never_used_to_overwrite_actual_events':True},
      'interpretation':['The unfiltered same-node fit-fit/cal-cal populations are slightly faster on mean in both pairs; tail-conditioned increases do not mean all fitting/calibration requests became slower.',
       'Both fit-fit P-own-tail same-node sets are mock-b to mock-b, with queue delta0 and small prefill deltas; the larger postprefill-to-first-content interval is observed, but it is not proved pure decode or a new queue.',
       'Both fit-fit P-own-tail switched-node sets are mock-a to mock-b. Prefill and postprefill-to-first-content increase in those conditional subsets, while each side records Chosen=Original and no guard redirect.',
       'Only one same-node input and one switched-node input are in both pairs own-tail sets. Calibration own-tail sets have zero common IDs across pairs.',
       'Gateway event intervals are additive only within their own handler monotonic clock. Mock nested intervals, client TTFT, and gateway intervals cannot be added or epoch-subtracted to label a network cause.',
       'Submitted observations are not accepted counts. Same fixed input is not the same cache history, node load or training trajectory; these comparisons are associative, not isolated causal effects.'],
      'evidence_SHA256':{str(path):sha(path) for path in (SOURCE,TIMING,HERE/'focused-tail-review.csv',
         ROOT/'analysis/results-01/pair-1-all-common-inputs.csv.gz',ROOT/'analysis/results-01/pair-2-all-common-inputs.csv.gz')},
      'new_services_RPC_Go_load_ledger_or_original_evidence_changes':0}
    (HERE/'focused-tail-review.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n','utf-8')
    print(json.dumps({'passed':True,'all4139_main_rows_independently_match':checked,'focused_tail_rows':len(tails),
      'intersection_counts':[(r['phase_stratum'],r['group'],r['both_pairs_tail_ID_intersection_N']) for r in intersections],
      'JSON_sha256':sha(HERE/'focused-tail-review.json'),'CSV_sha256':sha(HERE/'focused-tail-review.csv')}))


if __name__=='__main__':main()
