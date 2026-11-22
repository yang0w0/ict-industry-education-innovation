"""Seal the completed R002 exclusion experiment and append the full ledger."""
import datetime
import json
from pathlib import Path
import sys
import time

sys.dont_write_bytecode = True
IMPL = Path(__file__).resolve().parent.parent
H = IMPL / 'handoff-c64'
F = H / 'rounds/C64-R002'
R = IMPL.parent / 'rc4030-perf/c64-r002'
sys.path.insert(0, str(H))
from handoff_control import exclusive_metadata, read, write_new, state_write
from ledger_helper import append_event, event, sha

OWNER = '01a1dfce-03ad-7120-8744-0c3278b3d6f8'


def proof(path):
    return dict(path=str(path), sha256=sha(path))


def iso(unix):
    return datetime.datetime.fromtimestamp(unix, datetime.timezone(datetime.timedelta(hours=8))).isoformat()


def main():
    result = read(R/'c64-result.json')
    adoption = read(F/'coalesce-adoption.json')
    quality = read(R/'config-factual-quality/report.json')
    closure = read(F/'source-runtime-closeout.json')
    m = read(R/'manifest.json')
    ids = read(R/'identities.json')
    assert adoption['adopted'] is False, 'An adopted candidate requires a fresh same-batch direct baseline first.'
    assert adoption['actual_coalescing_observed'] is False, 'Review activity before using this exclusion summary.'
    assert not closure['source_drift'] and closure['global_runtime_lock_absent'] and not closure['related_service_processes']
    files = list(R.glob('*.json')) + list(R.glob('*.csv')) + list((R/'configs').glob('*.json')) + list((R/'runtimes').glob('*.json'))
    files += list((R/'config-factual-quality').glob('*'))
    for arm in m['arms']:
        folder = R/'runs'/arm['name']
        files += [p for p in folder.iterdir() if p.is_file()]
        files += [folder/'aiperf'/name for name in ('profile_export_raw.jsonl','profile_export.jsonl','profile_export_aiperf.json')]
    files += [Path(f['actual_collection_path']) for f in quality['facts']]
    files += [p for p in F.iterdir() if p.is_file() and p.name not in ('evidence-index.json','round-result.json','handoff.md')]
    files += [IMPL/'source-seal/receipt.json',IMPL/'source-seal/tracked-wip.patch',IMPL/'bin/gateway.exe',H/'CHARTER.md',H/'handoff_control.py',H/'ledger_helper.py',IMPL/'target-revision-c64-v1.json']
    files += [IMPL/'perf'/n for n in ('c64_r002.py','c64_r002_analyze.py','c64_r002_close.py','c64_r002_seal.py','c64_quality.py')]
    index = dict(schema='c64-r002-evidence-index-v1',scope='Immutable R002 experiment, raw requests, observations, factual audit and source/runtime closure. Mutable root ledgers are verified by the next offer.',
                 files={str(p):dict(sha256=sha(p),bytes=p.stat().st_size) for p in sorted(set(files)) if p.is_file()})
    write_new(F/'evidence-index.json',index)
    with exclusive_metadata():
        s=read(H/'STATE.json');assert s['owner_chat']['thread_id']==OWNER and s['phase']=='ACTIVE'
        now=time.time();start=s['round_started_unix'];pool=result['pooled'];requests=sum(v['requests'] for v in pool.values())
        correctness=dict(mock_performance='COMPLETE_FIXED_MOCK_NOT_TARGET_ACCEPTANCE',request_integrity='PASS',
            config_factual_answer=quality['status'],config_factual_counts=quality['counts'],cache_match=quality['cache_matching_correctness'],
            real_generation_model='NOT_RUN',runtime_profile_queue='UNKNOWN_NOT_EXPOSED',per_profile_visibility='UNKNOWN_NO_TIMESTAMP_BINDING')
        evidence=[proof(p) for p in [R/'c64-result.json',R/'config-factual-quality/report.json',F/'coalesce-adoption.json',F/'profile-observations.json',F/'source-runtime-closeout.json',F/'evidence-index.json']]
        comp=dict(increment_vs_previous_adopted=result['pooled_gain_percent'],cumulative_vs_fixed_c64_initial_baseline='NOT_MEASURED_IN_R002',
            retained_prior_cumulative=s['c64_cumulative_improvement'],versus_historical_best=dict(scope='CROSS_BATCH_DESCRIPTIVE_ONLY',retained_formal=s['c64_metrics'],r002_off=pool['A'],r002_on=pool['B']),
            percentage_addition_allowed=False,cross_batch_comparisons='DESCRIPTIVE_ONLY')
        row=event('RESULT/C64-R002/coalesce-4-pairs','c64-r002',kind='EXPERIMENT_COMPLETE',round_id='C64-R002',chat=s['owner_chat'],
            started_at=iso(read(R/'runtime-admission.json')['owner']['created_unix']),ended_at=closure['checked_at'],elapsed_seconds=result['elapsed_seconds'],
            starting_version=ids['A'],candidate_version=ids['B'],changes=['Only coalesce_profiles OFF→ON; canonical=false; 16/16; same fixed workload and observer in both arms'],
            control='retained full gateway OFF; no direct baseline in this experiment',hashes=dict(input=m['inputs_sha256'],labels=m['labels_sha256'],primes=m['prime_sha256'],config=m['config_sha256'],binary=m['candidate_sha256'],source=m['source_snapshot_sha256'],protocol=m['protocol_sha256']),
            requests=requests,metrics=pool,hit_denominator={k:v['hit_denominator'] for k,v in pool.items()},new_reuse=sum(v['new_reuse'] for v in pool.values()),errors=sum(v['errors'] for v in pool.values()),
            correctness=correctness,repeated_windows=dict(pairs=4,windows=8,order=read(R/'protocol.json')['order']),confidence_intervals=result['paired'],
            adoption='REJECT_COALESCE_ON_RETAIN_FALSE_FALSE',evidence=evidence,comparisons=comp,status='COMPLETE_NOT_ADOPTED',task_complete=False)
        sealed=append_event(H,row,OWNER);s['history_last_sha256']=sealed['record_sha256']
        complete=event('ROUND/C64-R002/COMPLETE','C64-R002',kind='ROUND_COMPLETE',round_id='C64-R002',chat=s['owner_chat'],started_at=iso(start),ended_at=iso(now),elapsed_seconds=now-start,
            starting_version=s['source_state'],candidate_version=ids,changes=['Five independent ProfileCoalesce unit tests passed','Four OFF/ON pairs completed; no actual coalescing and no adopted joint gain'],
            control=row['control'],hashes=row['hashes'],requests=requests,metrics=pool,hit_denominator=row['hit_denominator'],new_reuse=row['new_reuse'],errors=row['errors'],correctness=correctness,
            repeated_windows=row['repeated_windows'],confidence_intervals=row['confidence_intervals'],adoption='RETAIN_FALSE_FALSE_ENGINEERING_ANCHOR_FINAL_TARGET_NOT_ACCEPTED',evidence=evidence,comparisons=comp,
            status='ROUND_COMPLETE_OBJECTIVE_NOT_MET',substantive_work=True,task_complete=False,c64_acceptance_status='NOT_ACCEPTED',next_round='C64-R003',
            c64_metrics=s['c64_metrics'],c64_cumulative_improvement=s['c64_cumulative_improvement'],c64_best=s['c64_best'],c64_remaining_gap=s['c64_remaining_gap'])
        complete=append_event(H,complete,OWNER);s['history_last_sha256']=complete['record_sha256'];write_new(F/'round-result.json',complete)
        planned=append_event(H,event('PLAN/C64-R003','c64-r003',kind='ROUND_PLAN',round_id='C64-R003',chat='PENDING_UNIQUE_SUCCESSOR',status='NOT_STARTED',adoption='NOT_STARTED_NOT_A_COMPLETED_ROUND',
            changes=['Use C64 slow-node tails to predeclare a single routing strategy comparison; preserve full gateway, fixed inputs, thresholds and both flags false.'],evidence=[proof(F/'round-result.json')],task_complete=False),OWNER)
        s['history_last_sha256']=planned['record_sha256'];s.update(phase='ROUND_SEALED',runtime=None,next_round='C64-R003',task_complete=False,task_status='ACTIVE_NOT_ACCEPTED')
        s['source_state'].update(config_selection='C64_R001_RETAINED_FULL_FALSE_FALSE',new_flags_on_benefit='BOTH_TESTED_C64_NO_ADOPTED_GAIN')
        s['c64_best']['r002_descriptive']=dict(scope='CROSS_BATCH_ONLY; neither arm replaces formal eight-pair pool',off=pool['A'],on=pool['B'],identities={k:v['complete_candidate_id'] for k,v in ids.items()},coalesce_on_adopted=False)
        s['next_steps']=['R003 read-only verify original authorization and latest Sol/max control; complete bidirectional takeover.','Derive new C64 routing comparison; existing routing.strategy weighted_cost vs first_token is the proposed single variable, subject to current C64 evidence and public routing contract review.','Both cache flags remain false, 16/16 remains anchor, 0.92/0.08 and full payload/answers unchanged.','Run at least four predeclared balanced pairs; check P99, all/origin TPOT, P95, fast/slow load and safety. Any adopted full candidate needs fresh direct RR same-batch cumulative validation.','Final >=8 pairs with both 40/30 pooled and CI lower bounds plus separate quality gates; do not remove frozen Mock factual failures.']
        s['blockers']=['Retained formal C64 TPOT gain 17.4661345353% is below 30%.','C64 factual answer checks FAIL; cache selected-source matching UNKNOWN; real generation NOT_RUN.','Canonical and coalesce ON tested and rejected; runtime profile queue and per-profile visibility remain UNKNOWN.']
        ct=s['cumulative_time'];ct['known_active_stage_seconds']+=result['elapsed_seconds'];ct['known_wall_scopes'].append(dict(scope='C64-R002_ACTIVATION_TO_ROUND_SEAL',start_unix=start,end_unix=now,coverage='Preparation, tests, experiment, audit and sealing; final owner transfer pending.'))
        merged=[]
        for x,y in sorted((x['start_unix'],x['end_unix']) for x in ct['known_wall_scopes']):
            if merged and x<=merged[-1][1]:merged[-1][1]=max(merged[-1][1],y)
            else:merged.append([x,y])
        ct.update(known_wall_merged_intervals=merged,known_non_overlapping_wall_seconds=sum(y-x for x,y in merged),c64_elapsed_seconds=ct['c64_r001_final_transfer_wall_seconds']+now-start,
            known_wall_measurement_scope='UNION_OF_RECORDED_SPANS_AND_COMPLETED_C64_WALL; R002 final transfer correction pending')
        state_write(s,F,'round-seal');(F/'state-after-round-seal.json').write_bytes((H/'STATE.json').read_bytes())
    with (H/'BEST.md').open('a',encoding='utf-8') as out:
        out.write('\n\n## C64-R002 增量与排除结论\n\n')
        out.write(f"coalesce_profiles 的 4 对 / 8 窗完成，共 {requests} 请求，错误 {row['errors']}、NEW 误复用 {row['new_reuse']}。ON 未采用，两开关继续 false。\n\n")
        for key in ('p99_ms','tpot_all','tpot_origin','p95_ms'):
            out.write(f"- {key}: OFF {pool['A'][key]:.6f} → ON {pool['B'][key]:.6f}，改善 {result['pooled_gain_percent'][key]:.6f}%。\n")
        out.write('\n窗口配对 CI、实际合并/RPC/CPU/索引状态和独立事实失败见 rounds/C64-R002/coalesce-adoption.json、profile-observations.json 与 c64-r002/config-factual-quality/report.json。运行时画像队列深度和逐条可见时间为 UNKNOWN。\n\n本轮没有直连对照，累计收益 NOT_MEASURED_IN_R002；上方 R001 固定直连正式 8 对成绩保留不变，跨批次不能拼池或相加。旧文 coalesce 未测与不更换后续模型的描述是历史状态：现已完成 coalesce 排除验证；最新人类控制要求后续全部 gpt-6.1-sol / max。最终目标未完成。\n')
    print(json.dumps(dict(round='C64-R002',requests=requests,adopted=False,task_complete=False,round_result_sha256=sha(F/'round-result.json'),evidence_files=len(index['files'])),ensure_ascii=False))


if __name__=='__main__':
    main()
