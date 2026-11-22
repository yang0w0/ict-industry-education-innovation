"""Seal the completed R005 exclusion experiment and append the full ledger."""
import datetime
import json
from pathlib import Path
import sys
import time

sys.dont_write_bytecode = True
IMPL = Path(__file__).resolve().parent.parent
H = IMPL / 'handoff-c64'
F = H / 'rounds/C64-R005'
R = IMPL.parent / 'rc4030-perf/c64-r005-02'
sys.path.insert(0, str(H))
from handoff_control import exclusive_metadata, read, write_new, state_write
from ledger_helper import append_event, event, sha

OWNER = '01a1e029-ac59-7670-a4a6-93d53e8da412'


def proof(path):
    return dict(path=str(path), sha256=sha(path))


def iso(unix):
    return datetime.datetime.fromtimestamp(unix, datetime.timezone(datetime.timedelta(hours=8))).isoformat()


def main():
    result = read(R/'c64-result.json')
    adoption = read(F/'routing-adoption.json')
    quality = read(R/'config-factual-quality/report.json')
    closure = read(F/'source-runtime-closeout.json')
    m = read(R/'manifest.json')
    ids = read(R/'identities.json')
    assert adoption['adopted'] is False, 'An adopted candidate requires a fresh same-batch direct baseline first.'
    assert not closure['source_drift'] and closure['global_runtime_lock_absent'] and not closure['related_service_processes']
    files = list(R.glob('*.json')) + list(R.glob('*.csv')) + list((R/'configs').glob('*.json')) + list((R/'runtimes').glob('*.json'))
    files += list((R/'config-factual-quality').glob('*'))
    for arm in m['arms']:
        folder = R/'runs'/arm['name']
        files += [p for p in folder.iterdir() if p.is_file()]
        files += [folder/'aiperf'/name for name in ('profile_export_raw.jsonl','profile_export.jsonl','profile_export_aiperf.json')]
    files += [Path(f['actual_collection_path']) for f in quality['facts']]
    files += [p for p in F.iterdir() if p.is_file() and p.name not in ('evidence-index.json','round-result.json','handoff.md')]
    files += [p for p in F.rglob('*') if p.is_file() and p.parent != F]
    files += list((IMPL.parent/'rc4030-perf/c64-r005').glob('*.json')) + list((IMPL.parent/'rc4030-perf/c64-r005/configs').glob('*.json'))
    files += [IMPL/'source-seal/receipt.json',IMPL/'source-seal/tracked-wip.patch',IMPL/'bin/gateway.exe']
    files += [IMPL/'source-seal-r005/receipt.json',IMPL/'source-seal-r005/tracked-wip.patch',IMPL/'bin/gateway-c64-r005.exe',H/'CHARTER.md',H/'handoff_control.py',H/'ledger_helper.py',IMPL/'target-revision-c64-v1.json']
    files += [IMPL/'perf'/n for n in ('c64_r005.py','c64_r005_analyze.py','c64_r005_close.py','c64_r005_seal.py','c64_r005_backend.py','c64_r005_signal_audit.py','c64_r005_v2.py','c64_r005_cache_audit.py','c64_r005_decisions.py','c64_quality.py')]
    index = dict(schema='c64-r005-evidence-index-v1',scope='Immutable R005 experiment, raw requests, observations, factual audit and source/runtime closure. Mutable root ledgers are verified by the next offer.',
                 files={str(p):dict(sha256=sha(p),bytes=p.stat().st_size) for p in sorted(set(files)) if p.is_file()})
    write_new(F/'evidence-index.json',index)
    with exclusive_metadata():
        s=read(H/'STATE.json');assert s['owner_chat']['thread_id']==OWNER and s['phase']=='ACTIVE'
        now=time.time();start=s['round_started_unix'];pool=result['pooled'];requests=sum(v['requests'] for v in pool.values())
        correctness=dict(mock_performance='COMPLETE_FIXED_MOCK_NOT_TARGET_ACCEPTANCE',request_integrity='PASS',
            config_factual_answer=quality['status'],config_factual_counts=quality['counts'],cache_match=quality['cache_matching_correctness'],
            real_generation_model='NOT_RUN',runtime_profile_queue='UNKNOWN_NOT_EXPOSED',per_profile_visibility='UNKNOWN_NO_TIMESTAMP_BINDING',routing_strategy='WEIGHTED_COST_BOTH; ACTUAL_PICK_TPOT_WEIGHT_0_VS_0.20_FRESH_TOKEN_SOURCE_VERIFIED',continuous_queue='UNKNOWN_SAMPLED_ONLY')
        evidence=[proof(p) for p in [R/'c64-result.json',R/'config-factual-quality/report.json',F/'routing-adoption.json',F/'backend-evidence.json',F/'unit-qualification.json',F/'source-validation.json',F/'cache-reasons.json',F/'actual-pick-evidence.json',F/'analysis-scope-clarification.json',F/'resource-observations.json',F/'source-runtime-closeout.json',F/'evidence-index.json']]
        comp=dict(increment_vs_previous_adopted='NOT_MEASURED_EXACT_PRIOR_COMPLETE_ID',common_observer_paired_increment=result['pooled_gain_percent'],common_observer_scope='Both arms new e176 binary/log_decisions=true; prior adopted complete ID original3a05/logfalse; exact retained increment not measured',cumulative_vs_fixed_c64_initial_baseline='NOT_MEASURED_IN_R005',
            retained_prior_cumulative=s['c64_cumulative_improvement'],versus_historical_best=dict(scope='CROSS_BATCH_DESCRIPTIVE_ONLY',retained_formal=s['c64_metrics'],r004_weighted_cost=pool['A'],r004_normalizer1000=pool['B']),
            percentage_addition_allowed=False,cross_batch_comparisons='DESCRIPTIVE_ONLY')
        row=event('RESULT/C64-R005/routing-4-pairs','c64-r005',kind='EXPERIMENT_COMPLETE',round_id='C64-R005',chat=s['owner_chat'],
            started_at=iso(read(R/'runtime-admission.json')['owner']['created_unix']),ended_at=closure['checked_at'],elapsed_seconds=result['elapsed_seconds'],
            starting_version=ids['A'],candidate_version=ids['B'],changes=['Only routing.weights.tpot0→0.20 in shared new binary; weighted_cost/TTFTnormalize3000/logtrue/flagsfalse/16/16; fixed full workload'],
            control='common-observer new binary full gateway weighted_cost/tpot0/logtrue; no fixed direct baseline in this experiment',hashes=dict(input=m['inputs_sha256'],labels=m['labels_sha256'],primes=m['prime_sha256'],config=m['config_sha256'],binary=m['candidate_sha256'],source=m['source_snapshot_sha256'],protocol=m['protocol_sha256']),
            requests=requests,metrics=pool,hit_denominator={k:v['hit_denominator'] for k,v in pool.items()},new_reuse=sum(v['new_reuse'] for v in pool.values()),errors=sum(v['errors'] for v in pool.values()),
            correctness=correctness,repeated_windows=dict(pairs=4,windows=8,order=read(R/'protocol.json')['order']),confidence_intervals=result['paired'],
            adoption='REJECT_TPOT020_RETAIN_TPOT0_NORMALIZER3000_WEIGHTED_COST_FALSE_FALSE',evidence=evidence,comparisons=comp,status='COMPLETE_NOT_ADOPTED',task_complete=False)
        sealed=append_event(H,row,OWNER);s['history_last_sha256']=sealed['record_sha256']
        complete=event('ROUND/C64-R005/COMPLETE','C64-R005',kind='ROUND_COMPLETE',round_id='C64-R005',chat=s['owner_chat'],started_at=iso(start),ended_at=iso(now),elapsed_seconds=now-start,
            starting_version=s['retained_source_anchor'],candidate_version=ids,changes=['M7-only fresh finite non-derived token source correction implemented with zero-weight bit-identity and actual Pick tests; all Go tests/build/structure passed; full run-all failed and both attempts retained','Four TPOT weight pairs completed; both primary CIs cross0, origin TPOT worsened; candidate rejected; partial preparation failure and original failed script preserved'],
            control=row['control'],hashes=row['hashes'],requests=requests,metrics=pool,hit_denominator=row['hit_denominator'],new_reuse=row['new_reuse'],errors=row['errors'],correctness=correctness,
            repeated_windows=row['repeated_windows'],confidence_intervals=row['confidence_intervals'],adoption='RETAIN_FALSE_FALSE_ENGINEERING_ANCHOR_FINAL_TARGET_NOT_ACCEPTED',evidence=evidence,comparisons=comp,
            status='ROUND_COMPLETE_OBJECTIVE_NOT_MET',substantive_work=True,task_complete=False,c64_acceptance_status='NOT_ACCEPTED',next_round='C64-R006',
            c64_metrics=s['c64_metrics'],c64_cumulative_improvement=s['c64_cumulative_improvement'],c64_best=s['c64_best'],c64_remaining_gap=s['c64_remaining_gap'])
        complete=append_event(H,complete,OWNER);s['history_last_sha256']=complete['record_sha256'];write_new(F/'round-result.json',complete)
        planned=append_event(H,event('PLAN/C64-R006','c64-r006',kind='ROUND_PLAN',round_id='C64-R006',chat='PENDING_UNIQUE_SUCCESSOR',status='NOT_STARTED',adoption='NOT_STARTED_NOT_A_COMPLETED_ROUND',
            changes=read(F/'next-round-design.json')['next_steps'],evidence=[proof(F/'round-result.json')],task_complete=False),OWNER)
        s['history_last_sha256']=planned['record_sha256'];s.update(phase='ROUND_SEALED',runtime=None,next_round='C64-R006',task_complete=False,task_status='ACTIVE_NOT_ACCEPTED',completed_c64_rounds=5)
        s['source_state'].update(config_selection='R005_ENGINEERING_BINARY_NOT_ADOPTED; use TPOT0 to keep new source inactive')
        s['c64_best']['r004_descriptive']=dict(scope='CROSS_BATCH_ONLY; neither arm replaces formal eight-pair pool',off=pool['A'],on=pool['B'],identities={k:v['complete_candidate_id'] for k,v in ids.items()},tpot020_adopted=False)
        s['c64_best']['lowest_observed_descriptive_asof_R005']=read(F/'descriptive-bests.json')
        s['next_steps']=read(F/'next-round-design.json')['next_steps']
        s['blockers']=['R005 full run-all regression failed with empty native logs; root cause unresolved.','Retained formal C64 TPOT gain 17.4661345353% is below 30%.','C64 factual answers FAIL; cache selected-source binding UNKNOWN; real generation NOT_RUN.','Canonical/coalesce/first_token/normalizer1000/TPOT0.20 rejected; ETA excluded; retain original weighted_cost/3000/TPOT0/false/false/16/16 complete identity.']
        s['adopted_version'].update(config_selection='C64_R001_RETAINED_FULL_FALSE_FALSE',new_flags_on_benefit='BOTH_TESTED_C64_NO_ADOPTED_GAIN')
        ct=s['cumulative_time'];ct['known_active_stage_seconds']+=result['elapsed_seconds']+sum(v['elapsed_seconds'] for v in read(F/'source-validation.json')['checks'])+read(F/'run-all-validation.json')['elapsed_seconds']+read(F/'run-all-validation-02.json')['elapsed_seconds'];ct['known_wall_scopes'].append(dict(scope='C64-R005_ACTIVATION_TO_ROUND_SEAL',start_unix=start,end_unix=now,coverage='Preparation, tests, experiment, audit and sealing; final owner transfer pending.'))
        merged=[]
        for x,y in sorted((x['start_unix'],x['end_unix']) for x in ct['known_wall_scopes']):
            if merged and x<=merged[-1][1]:merged[-1][1]=max(merged[-1][1],y)
            else:merged.append([x,y])
        ct.update(known_wall_merged_intervals=merged,known_non_overlapping_wall_seconds=sum(y-x for x,y in merged),c64_elapsed_seconds=sum(y-x for x,y in [(v['start_unix'],v['end_unix']) for v in ct['known_wall_scopes'] if v['scope'].startswith('C64-') and v['scope'].endswith('FINAL_TRANSFER')])+now-start,
            known_wall_measurement_scope='UNION_OF_RECORDED_SPANS_AND_COMPLETED_C64_WALL; R005 final transfer correction pending')
        state_write(s,F,'round-seal');(F/'state-after-round-seal.json').write_bytes((H/'STATE.json').read_bytes())
    with (H/'BEST.md').open('a',encoding='utf-8') as out:
        out.write('\n\n## C64-R005 TPOT权重与信号来源对照\n\n')
        out.write(f"同一新e176二进制、共同log_decisions=true，仅TPOT权重0→0.20。{requests}请求、4对8窗，错误0、NEW误复用0。两项主CI跨0，回源TPOT退化，拒绝0.20；正式保留原R001完整身份44295a...，二进制3a05，TPOT0、TTFT上界3000、false/false、16/16。\n\n")
        for key in ('p99_ms','p95_ms','tpot_all','tpot_origin'):
            out.write(f"- {key}: A {pool['A'][key]:.9f} → B {pool['B'][key]:.9f}; 改善 {result['pooled_gain_percent'][key]:.9f}%。\n")
        out.write(f"\nP55: {pool['A']['p55_ms']}→{pool['B']['p55_ms']}ms；RPS: {pool['A']['rps']}→{pool['B']['rps']}。全部配对CI、按节点工作/份额/采样队列与实际Pick核验在rounds/C64-R005；不得仅保留有利指标。\n\n")
        out.write('M7来源修正仅在非零权重时启用，默认0逐位一致测试通过；没有修改M4/M11实现，没有伪造纯decode信号。新源码1431文件与e176二进制另封存，原1430文件封存/3a05未覆盖。实现与来源资格不等于性能采用。全部Go测试/构建/结构通过；完整run-all两次失败均保留，第二次空日志原因未确认。\n\n')
        out.write('精确上一采用身份的增量NOT_MEASURED；本批没有直连基线，累计NOT_MEASURED_IN_R005。正式保留证据仍R0018对P99降低48.922067%、TPOT降低17.466135%，不能相加。事实6100/6100 REPEAT（含99/99 L3HIT）FAIL，不是缓存错配率；缓存来源UNKNOWN、真实生成NOT_RUN。\n\n')
        out.write('跨批最低P99仍R004B498.9199ms，最低全请求TPOT现为被拒R005B17.4354035047，来自不同完整版本，不能拼接：\n\n'+json.dumps(read(F/'descriptive-bests.json'),ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(dict(round='C64-R005',requests=requests,adopted=False,task_complete=False,round_result_sha256=sha(F/'round-result.json'),evidence_files=len(index['files'])),ensure_ascii=False))


if __name__=='__main__':
    main()
