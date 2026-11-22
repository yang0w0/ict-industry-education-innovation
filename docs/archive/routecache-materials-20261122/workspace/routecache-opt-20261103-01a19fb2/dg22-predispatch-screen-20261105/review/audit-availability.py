"""Zero-load source/trace availability review. No routing replay or estimator."""
from pathlib import Path
from collections import Counter
import datetime as dt
import gzip
import hashlib
import json

HERE=Path(__file__).resolve().parent
BASE=HERE.parents[1]
CAMPAIGN=BASE/'dp30v3'


def choose(path):return path if path.exists() else Path(str(path)+'.gz')
def read(path):
    path=choose(path)
    with (gzip.open(path,'rt',encoding='utf-8') if path.suffix=='.gz' else path.open(encoding='utf-8')) as f:return json.load(f)
def records(path):
    path=choose(path)
    with (gzip.open(path,'rt',encoding='utf-8') if path.suffix=='.gz' else path.open(encoding='utf-8')) as f:
        for s in f:
            try:r=json.loads(s)
            except ValueError:continue
            if isinstance(r,dict):yield r
def sha(path):
    with choose(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def timestamp(value):return dt.datetime.fromisoformat(value.replace('Z','+00:00'))


def feature_availability(index):
    """Reads only P decision-time snapshots; no O, baseline or tail membership."""
    batch=CAMPAIGN/f'a{index:02d}/batches/c030-gateway'
    c=Counter();phase_support=Counter();width4_disagrees=Counter();support_checks=Counter()
    for r in records(batch/'native/gateway.stdout.log'):
        if r.get('msg')!='request':continue
        dg=r.get('decode_guard_decision')
        if dg and dg.get('warmup'):continue
        c['all_native_requests']+=1
        if not dg:
            c['no_origin_guard_context']+=1
            assert r.get('cache_status')=='HIT'
            continue
        assert r.get('cache_status')=='MISS'
        phase=dg['phase'];c['actual_origin_requests']+=1;c['phase_'+phase]+=1
        nodes=dg['nodes'];assert len(nodes)==2
        chosen=next(n for n in nodes if n['instance_id']==dg['Chosen'])
        other=next(n for n in nodes if n['instance_id']!=dg['Chosen'])
        n_supported=sum(n['supported'] is True for n in nodes)
        phase_support[(phase,n_supported)]+=1
        for node in nodes:
            assert node['projected_inflight']==node['raw_inflight']+node['reserved']+1
            # This is an explicit independently derived pressure partition,
            # not a claim that fit/cal's published default band is a model cell.
            derived=(node['projected_inflight']-1)//4
            width4_disagrees[phase]+=int(derived!=node['occupancy_band'])
            if node['supported']:
                assert phase=='evaluation' and node['FitSamples']>=8 and node['CalibrationSamples']>=8
                times=[timestamp(node[key]) for key in ('FitOldestAt','FitLatestAt','CalibrationOldestAt','CalibrationLatestAt')]
                snapshot=timestamp(dg['SnapshotCompletedAt'])
                assert max(times)<snapshot
                assert 0<=(snapshot-min(times)).total_seconds()<=60
                support_checks['supported_node_snapshots_with_prior_wall_sample_times_and_age60s']+=1
        if n_supported==2:
            c['both_supported_decisions']+=1
            c['other_lower_TMS_mean_than_current_Chosen']+=int(other['TMS']<chosen['TMS'])
            c['other_lower_DMS_mean_than_current_Chosen']+=int(other['DMS']<chosen['DMS'])
            c['other_TMS_residual_bands_strictly_separated_lower']+=int(other['TMS']+other['ErrorTMS']<chosen['TMS']-chosen['ErrorTMS'])
            c['other_DMS_residual_bands_strictly_separated_lower']+=int(other['DMS']+other['ErrorDMS']<chosen['DMS']-chosen['ErrorDMS'])
    assert c['all_native_requests']==(2377 if index==2 else 2222)
    assert c['actual_origin_requests']==(1549 if index==2 else 1550)
    return {'arm':index,'counts':dict(c),
        'phase_by_supported_node_count':[{'phase':k[0],'supported_nodes':k[1],'requests':v} for k,v in phase_support.items()],
        'logged_vs_independently_derived_width4_band_disagreements_by_phase':dict(width4_disagrees),
        'supported_snapshot_checks':dict(support_checks),
        'scope':'Actual final Chosen of this P request, not O-arm choice or an oracle. No policy decisions or expected performance computed.'}


def posthoc_reference_budget():
    """Separate output: references/outcomes cannot enter feature availability."""
    old_path=BASE/'dg22-cache-c30-infra2-20261105/results-recovery-01/SUMMARY.json'
    current_path=BASE/'dg22-parser-pair-20261105/interim/after-arm-04/SUMMARY.json'
    old={r['index']:r for r in read(old_path)['arms']};current={r['index']:r for r in read(current_path)['arms']}
    output=[]
    for index,baseline in ((2,2),(3,7)):
        b,p=old[baseline],current[index]
        line=b['native_TTFT_ms']['p99']*.6
        tpot_line=b['groups']['ALL']['delivery_TPOT_ms_per_Mock_unit']['avg']*.8
        avg=p['groups']['ALL']['delivery_TPOT_ms_per_Mock_unit']['avg']
        batch=CAMPAIGN/f'a{index:02d}/batches/c030-gateway'
        above=Counter();count=0
        for r in records(batch/'artifacts/profile_export.jsonl'):
            count+=1
            above['native_TTFT_above_reference']+=int(r['metrics']['time_to_first_token']['value']>line)
        output.append({'P_arm':index,'old_B_full_arm':baseline,'all_requests':count,
          'old_B_native_P99_ms':b['native_TTFT_ms']['p99'],'TTFT_reference_times_0_6_ms':line,
          'current_P_native_P99_ms':p['native_TTFT_ms']['p99'],'reference_P99_met_by_current_trace':p['native_TTFT_ms']['p99']<=line,
          'posthoc_above_reference_count':above['native_TTFT_above_reference'],
          'old_B_all_mean_TPOT':b['groups']['ALL']['delivery_TPOT_ms_per_Mock_unit']['avg'],
          'TPOT_reference_times_0_8_ms_per_Mock_unit':tpot_line,'current_P_all_mean_TPOT':avg,
          'TPOT_mean_margin_ms_per_Mock_unit_per_request':tpot_line-avg,
          'current_trace_TPOT_reference_met':avg<=tpot_line,
          'unmeasured_static_reroute_TTFT_P99_and_TPOT':'UNKNOWN; recorded reference coverage is not counterfactual performance'})
    return {'scope':'User-selected old B24-full references only, posthoc; never selector inputs and no contemporaneous-control claim.',
            'arms':output,'source_SHA256':{str(old_path):sha(old_path),str(current_path):sha(current_path)}}


def main():
    arms=[feature_availability(index) for index in (2,3)]
    source=Path(read(BASE/'scheduler-followup-20261105/native-dg22/source-candidate.json')['source_root'])
    docs=[source/'docs/interfaces'/name for name in ('routing.md','api.md','backend.md','mock-backend.md')]
    summary={'schema':'P2P3_zero_load_online_feature_identifiability_review_v1','passed_read_only_review':True,
      'arms':arms,'all4599_request_denominator_retained':True,
      'allowed_current_feature_sources':[
        'Actual request Decision.PromptTokens and ExpectedOutput, not completed output length.',
        'Both node raw_inflight/reserved/projected_inflight from the same recorded immutable guard snapshot; projected already includes the current request.',
        'Evaluation node TMS/DMS/Error/count/sample timestamps only when supported; these were available at selection although access log was emitted later.'],
      'visibility_distinctions':{
        'decision_model_snapshot':'Online captured immutable state before reserve/dispatch; valid existing feature witness.',
        'current_request_first_body_or_DMS_target':'Future outcome at this request decision, forbidden as selector input.',
        'historical_first_body_in_HTTP_access_log':'Request-local event happened earlier, but a shared online history consumer was not observed. Completed-history reconstruction is hypothetical unless actual observer visibility is evidenced.',
        'M11_observation_at':'Actual callback fact-available time passed to M7; submitted means invoked, not accepted. Do not substitute first-body time for this currently implemented completion observer.',
        'max_logts_finalize_history':'Conservative ex-post/log-observer simulation; not a description of when the existing M7 model must wait until. Serialized wall timestamp ordering is auxiliary, not exported Go monotonic ordering.'},
      'fit_calibration_conclusion':'Published predictors are unavailable in fit/cal; default0 is neither a zero latency prediction nor proof of zero accepted history. The existing frozen interface alone cannot prove the other node better there.',
      'current_model_opportunities':'Both-supported evaluation snapshots contain zero other-node lower TMS or DMS versus actual final Chosen. This is a capability audit, not proof that every hypothetical estimator has no opportunity.',
      'leakage_denied':['O-arm decisions/outcomes','Node fast/slow labels or Mock latency coefficients','Tail membership/reference threshold as rule input','Current request complete response/first body/actual output length','Future fitted/calibrated models or observations after the decision'],
      'counterfactual_and_pressure_limits':[
        'Historical node-cell association does not identify this same request on the unchosen node under the same cache/queue/training state.',
        'Empirical calibration P95 absolute errors are not certified confidence bounds for a counterfactual P99 or post-routing workload.',
        'Static remapping can count proposed incoming jobs per node under the fixed recorded origin-job set; it cannot update all later inflight/reservations or regenerate completion times/cache outcomes.',
        'Observed raw+reserved+1 describes baseline-world projected pressure only. After earlier reroutes it is not the new world state, and arrivals alone do not imply concurrent occupancy without service assumptions.',
        'TTFT first-body evidence cannot guarantee delivery mean TPOT. DMS=Mock decode_wall/N differs from delivery TPOT=(last-first)/(N-1), including zero replay and changed cache/load composition.'],
      'posthoc_reference_budget':posthoc_reference_budget(),
      'source_contract_docs_SHA256':{str(p):sha(p) for p in docs},
      'native_log_SHA256':{str(choose(CAMPAIGN/f'a{i:02d}/batches/c030-gateway/native/gateway.stdout.log')):sha(CAMPAIGN/f'a{i:02d}/batches/c030-gateway/native/gateway.stdout.log') for i in (2,3)},
      'no_new_rule_or_performance_claim':True,'new_services_RPC_Go_load_threshold_model_or_ledger_changes':0}
    output=HERE/'online-availability-review.json'
    if output.exists():raise FileExistsError('Preserve prior review')
    output.write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n','utf-8')
    print(json.dumps({'review':str(output),'all_requests':4599,'phase_support':[a['phase_by_supported_node_count'] for a in arms],
                     'counterfactual_performance':'UNKNOWN','new_load':0}))


if __name__=='__main__':main()
