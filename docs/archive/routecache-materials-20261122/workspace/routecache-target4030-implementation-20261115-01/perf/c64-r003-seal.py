"""Seal the completed R003 exclusion experiment and append the full ledger."""
import datetime
import json
from pathlib import Path
import sys
import time

sys.dont_write_bytecode = True
IMPL = Path(__file__).resolve().parent.parent
H = IMPL / 'handoff-c64'
F = H / 'rounds/C64-R003'
R = IMPL.parent / 'rc4030-perf/c64-r003'
sys.path.insert(0, str(H))
from handoff_control import exclusive_metadata, read, write_new, state_write
from ledger_helper import append_event, event, sha

OWNER = '01a1dfef-7f87-77b2-8176-41fa6dcbcb63'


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
    files += [IMPL/'source-seal/receipt.json',IMPL/'source-seal/tracked-wip.patch',IMPL/'bin/gateway.exe',H/'CHARTER.md',H/'handoff_control.py',H/'ledger_helper.py',IMPL/'target-revision-c64-v1.json']
    files += [IMPL/'perf'/n for n in ('c64_r003.py','c64_r003_analyze.py','c64_r003_close.py','c64_r003_seal.py','c64_r003_backend.py','c64_quality.py')]
    index = dict(schema='c64-r003-evidence-index-v1',scope='Immutable R003 experiment, raw requests, observations, factual audit and source/runtime closure. Mutable root ledgers are verified by the next offer.',
                 files={str(p):dict(sha256=sha(p),bytes=p.stat().st_size) for p in sorted(set(files)) if p.is_file()})
    write_new(F/'evidence-index.json',index)
    with exclusive_metadata():
        s=read(H/'STATE.json');assert s['owner_chat']['thread_id']==OWNER and s['phase']=='ACTIVE'
        now=time.time();start=s['round_started_unix'];pool=result['pooled'];requests=sum(v['requests'] for v in pool.values())
        correctness=dict(mock_performance='COMPLETE_FIXED_MOCK_NOT_TARGET_ACCEPTANCE',request_integrity='PASS',
            config_factual_answer=quality['status'],config_factual_counts=quality['counts'],cache_match=quality['cache_matching_correctness'],
            real_generation_model='NOT_RUN',runtime_profile_queue='UNKNOWN_NOT_EXPOSED',per_profile_visibility='UNKNOWN_NO_TIMESTAMP_BINDING',routing_strategy='STARTUP_VERIFIED_WEIGHTED_COST_VS_FIRST_TOKEN',continuous_queue='UNKNOWN_SAMPLED_ONLY')
        evidence=[proof(p) for p in [R/'c64-result.json',R/'config-factual-quality/report.json',F/'routing-adoption.json',F/'backend-evidence.json',F/'resource-observations.json',F/'source-runtime-closeout.json',F/'evidence-index.json']]
        comp=dict(increment_vs_previous_adopted=result['pooled_gain_percent'],cumulative_vs_fixed_c64_initial_baseline='NOT_MEASURED_IN_R003',
            retained_prior_cumulative=s['c64_cumulative_improvement'],versus_historical_best=dict(scope='CROSS_BATCH_DESCRIPTIVE_ONLY',retained_formal=s['c64_metrics'],r003_weighted_cost=pool['A'],r003_first_token=pool['B']),
            percentage_addition_allowed=False,cross_batch_comparisons='DESCRIPTIVE_ONLY')
        row=event('RESULT/C64-R003/routing-4-pairs','c64-r003',kind='EXPERIMENT_COMPLETE',round_id='C64-R003',chat=s['owner_chat'],
            started_at=iso(read(R/'runtime-admission.json')['owner']['created_unix']),ended_at=closure['checked_at'],elapsed_seconds=result['elapsed_seconds'],
            starting_version=ids['A'],candidate_version=ids['B'],changes=['Only routing.strategy weighted_cost→first_token; both L3 flags=false; 16/16; same fixed workload and original telemetry in both arms'],
            control='retained full gateway OFF; no direct baseline in this experiment',hashes=dict(input=m['inputs_sha256'],labels=m['labels_sha256'],primes=m['prime_sha256'],config=m['config_sha256'],binary=m['candidate_sha256'],source=m['source_snapshot_sha256'],protocol=m['protocol_sha256']),
            requests=requests,metrics=pool,hit_denominator={k:v['hit_denominator'] for k,v in pool.items()},new_reuse=sum(v['new_reuse'] for v in pool.values()),errors=sum(v['errors'] for v in pool.values()),
            correctness=correctness,repeated_windows=dict(pairs=4,windows=8,order=read(R/'protocol.json')['order']),confidence_intervals=result['paired'],
            adoption='REJECT_FIRST_TOKEN_RETAIN_WEIGHTED_COST_FALSE_FALSE',evidence=evidence,comparisons=comp,status='COMPLETE_NOT_ADOPTED',task_complete=False)
        sealed=append_event(H,row,OWNER);s['history_last_sha256']=sealed['record_sha256']
        complete=event('ROUND/C64-R003/COMPLETE','C64-R003',kind='ROUND_COMPLETE',round_id='C64-R003',chat=s['owner_chat'],started_at=iso(start),ended_at=iso(now),elapsed_seconds=now-start,
            starting_version=s['source_state'],candidate_version=ids,changes=['Five existing FirstToken functional tests passed; all prior 32 C64 windows audited by backend','Four routing-strategy pairs completed; first_token did not meet predeclared joint adoption gate'],
            control=row['control'],hashes=row['hashes'],requests=requests,metrics=pool,hit_denominator=row['hit_denominator'],new_reuse=row['new_reuse'],errors=row['errors'],correctness=correctness,
            repeated_windows=row['repeated_windows'],confidence_intervals=row['confidence_intervals'],adoption='RETAIN_FALSE_FALSE_ENGINEERING_ANCHOR_FINAL_TARGET_NOT_ACCEPTED',evidence=evidence,comparisons=comp,
            status='ROUND_COMPLETE_OBJECTIVE_NOT_MET',substantive_work=True,task_complete=False,c64_acceptance_status='NOT_ACCEPTED',next_round='C64-R004',
            c64_metrics=s['c64_metrics'],c64_cumulative_improvement=s['c64_cumulative_improvement'],c64_best=s['c64_best'],c64_remaining_gap=s['c64_remaining_gap'])
        complete=append_event(H,complete,OWNER);s['history_last_sha256']=complete['record_sha256'];write_new(F/'round-result.json',complete)
        planned=append_event(H,event('PLAN/C64-R004','c64-r004',kind='ROUND_PLAN',round_id='C64-R004',chat='PENDING_UNIQUE_SUCCESSOR',status='NOT_STARTED',adoption='NOT_STARTED_NOT_A_COMPLETED_ROUND',
            changes=read(F/'next-round-design.json')['next_steps'],evidence=[proof(F/'round-result.json')],task_complete=False),OWNER)
        s['history_last_sha256']=planned['record_sha256'];s.update(phase='ROUND_SEALED',runtime=None,next_round='C64-R004',task_complete=False,task_status='ACTIVE_NOT_ACCEPTED',completed_c64_rounds=3)
        s['source_state'].update(config_selection='C64_R001_RETAINED_FULL_FALSE_FALSE',new_flags_on_benefit='BOTH_TESTED_C64_NO_ADOPTED_GAIN')
        s['c64_best']['r003_descriptive']=dict(scope='CROSS_BATCH_ONLY; neither arm replaces formal eight-pair pool',off=pool['A'],on=pool['B'],identities={k:v['complete_candidate_id'] for k,v in ids.items()},first_token_adopted=False)
        s['next_steps']=read(F/'next-round-design.json')['next_steps']
        s['blockers']=['Retained formal C64 TPOT gain 17.4661345353% is below 30%.','C64 factual answers FAIL; cache selected-source binding UNKNOWN; real generation NOT_RUN.','Canonical, coalesce and first_token tested without adoption; keep weighted_cost/false/false/16/16 anchor.']
        s['adopted_version'].update(config_selection='C64_R001_RETAINED_FULL_FALSE_FALSE',new_flags_on_benefit='BOTH_TESTED_C64_NO_ADOPTED_GAIN')
        ct=s['cumulative_time'];ct['known_active_stage_seconds']+=result['elapsed_seconds'];ct['known_wall_scopes'].append(dict(scope='C64-R003_ACTIVATION_TO_ROUND_SEAL',start_unix=start,end_unix=now,coverage='Preparation, tests, experiment, audit and sealing; final owner transfer pending.'))
        merged=[]
        for x,y in sorted((x['start_unix'],x['end_unix']) for x in ct['known_wall_scopes']):
            if merged and x<=merged[-1][1]:merged[-1][1]=max(merged[-1][1],y)
            else:merged.append([x,y])
        ct.update(known_wall_merged_intervals=merged,known_non_overlapping_wall_seconds=sum(y-x for x,y in merged),c64_elapsed_seconds=sum(y-x for x,y in [(v['start_unix'],v['end_unix']) for v in ct['known_wall_scopes'] if v['scope'].startswith('C64-') and v['scope'].endswith('FINAL_TRANSFER')])+now-start,
            known_wall_measurement_scope='UNION_OF_RECORDED_SPANS_AND_COMPLETED_C64_WALL; R003 final transfer correction pending')
        state_write(s,F,'round-seal');(F/'state-after-round-seal.json').write_bytes((H/'STATE.json').read_bytes())
    with (H/'BEST.md').open('a',encoding='utf-8') as out:
        out.write('\n\n## C64-R003 路由单变量对照\n\n')
        out.write(f"weighted_cost 与 first_token 共 {requests} 请求、4 对/8 窗；错误 {row['errors']}、NEW 误复用 {row['new_reuse']}。first_token 未通过预声明采用门，保留 weighted_cost、false/false、16/16。\n\n")
        for key in ('p99_ms','tpot_all','tpot_origin','p95_ms'):
            out.write(f"- {key}: weighted_cost {pool['A'][key]:.6f} → first_token {pool['B'][key]:.6f}；改善 {result['pooled_gain_percent'][key]:.6f}%。\n")
        out.write('\n全部窗口配对 CI、按后端份额/采样队列/实际回源工作及运行时策略核验见 rounds/C64-R003/routing-adoption.json 和 backend-evidence.json。\n\n本批没有固定直连对照，累计收益 NOT_MEASURED_IN_R003。当前保留版本累计证据仍是 R001 同批8对的 P99 48.922067%、TPOT 17.466135%；不同批次不拼池、不相加。独立事实答案质量仍 FAIL，缓存选中来源 UNKNOWN，真实生成模型 NOT_RUN，最终任务未完成。\n')
    print(json.dumps(dict(round='C64-R003',requests=requests,adopted=False,task_complete=False,round_result_sha256=sha(F/'round-result.json'),evidence_files=len(index['files'])),ensure_ascii=False))


if __name__=='__main__':
    main()
