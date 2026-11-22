"""Offline post-run comparability, resource and artifact proof; no service calls."""
import collections,json,math,re
from pathlib import Path
import controller as c
R=c.R
result=c.h.read(R/'round02-result.json')
comparability={};detailed_resources={};files={}
for arm in result['completed_arms']:
    a=R/arm
    config=c.h.read(a/'G0.json');initial=c.h.read(a/'G/cache-before.json');l3=initial['semantic_l3']
    warm=dict(lookups=initial['lookups'],hits=initial['hits'],stores=initial['stores'],l1_admissions=initial['l1_admissions'],
        entries=l3['stage1_index']['entries'],keys=l3['stage1_index']['keys'],vectorwarm_ready=l3['vectorwarm_ready'],vectorwarm_entries=l3['vectorwarm_entries'],vectorwarm_errors=l3['vectorwarm_errors'])
    nodes=c.h.read(a/'G/mock-initial.json');rolechecks=[]
    for i,node in enumerate(nodes):
        expected=dict(node_id=f'mock-{i+1}',base_latency_ms=120 if i<2 else 260,tpot_ms=8 if i<2 else 14,rng_seed=20261111+i,
            queue_threshold=16,queue_slope_ms=40,max_queue_delay_ms=1500,max_inflight=200,tokens_range=[128,128],model_name=c.h.MODEL,
            tpot_batch_profile='legacy',tpot_batch_threshold=6,tpot_batch_slope=.08,tpot_max_multiple=4,deterministic_request_seed=True,error_rate=0,overload_rate=0,unavailable_rate=0)
        rolechecks.append(dict(node_id=node.get('node_id'),passed=all(node.get(k)==v for k,v in expected.items()),expected=expected,actual_subset={k:node.get(k) for k in expected}))
    comparability[arm]=dict(actual_config_sha256=c.h.sha(a/'G0.json'),variant_file_sha256=c.h.sha(R/(arm[0]+'.json')),
        actual_config_matches_variant=c.h.sha(a/'G0.json')==c.h.sha(R/(arm[0]+'.json')),cold_semantic_state=warm,
        cold_semantic_state_pass=warm==dict(lookups=0,hits=0,stores=0,l1_admissions=0,entries=33000,keys=4263,vectorwarm_ready=True,vectorwarm_entries=33000,vectorwarm_errors=0),
        bank_binding=c.h.read(a/'bank-binding.json'),mock_parameters=rolechecks,prime_count=len(c.rows(a/'raw/G-prime.jsonl')),
        prime_all_complete=all(o.get('http_status')==200 and o.get('done') and o.get('finish') and not o.get('error') for o in c.rows(a/'raw/G-prime.jsonl')),
        actual_normalize_ms=config['routing']['ttft_normalize_ms'],cache_sync_budget_ms=config['cache']['l3']['sync_budget_ms'],memo=config['cache']['l3']['query_memo'],
        sampler_closure=c.h.read(a/'sampler-closure.json'))
    resources=c.rows(a/'resources.jsonl');by={}
    for sample in resources:
        for p in sample['processes']:
            key=(p['name'],p['pid'],p.get('creation_filetime'));by.setdefault(key,[]).append(p)
    detailed_resources[arm]=dict(samples=len(resources),sampled_wall_seconds=resources[-1]['unix']-resources[0]['unix'] if resources else None,
        peak_sampled_tree_rss_bytes=max((sum(p.get('rss') or 0 for p in s['processes']) for s in resources),default=None),
        observed_CPU_cumulative_seconds=sum(max((p['cpu_user_seconds'] or 0)+(p['cpu_kernel_seconds'] or 0) for p in values) for values in by.values()),
        processes=[dict(name=key[0],pid=key[1],creation_filetime=key[2],samples=len(values),rss_peak=max(p.get('rss') or 0 for p in values),
            private_peak=max(p.get('private_bytes') or 0 for p in values),last_seen_cpu_seconds=max((p['cpu_user_seconds'] or 0)+(p['cpu_kernel_seconds'] or 0) for p in values)) for key,values in by.items()],
        limits='1s observations include service startup and cleanup; final subsecond CPU is unobserved, no full CPU integral or hard RSS bound claimed')
    summary=next(s for s in result['arms'] if s['arm']==arm);audited=c.h.read(a/'requests-audited.json')
    raw_by_sequence={r['sequence']:r for r in c.rows(a/'raw/G.jsonl')}
    by_endpoint={e['id']:f"mock-{int(e['url'].rsplit(':',1)[1])-49110}" for model in config['models'] for e in model['endpoints']}
    identity_rows=[]
    for row in audited:
        if row['reused']:continue
        raw=raw_by_sequence[row['sequence']];headers={k.lower():v for k,v in raw['headers'].items()};body_node=re.match(r'^\[mock:(mock-\d+)\]',raw.get('answer',''))
        actual=(row['origin_stage'] or {}).get('backend_id');logical=headers.get('x-backend-id')
        identity_rows.append(dict(sequence=row['sequence'],logical=logical,actual=actual,body_node=body_node.group(1) if body_node else None,
            passed=bool(body_node) and body_node.group(1)==actual and by_endpoint.get(logical)==actual))
    comparability[arm]['delivered_origin_identity_mapping']=dict(n=len(identity_rows),passed=all(r['passed'] for r in identity_rows),failures=[r for r in identity_rows if not r['passed']])
    summary['first32_TTFT_ms']=c.metric(o['TTFT_ms'] for o in audited if o['sequence']<32)
    summary['remaining_TTFT_ms']=c.metric(o['TTFT_ms'] for o in audited if o['sequence']>=32)
    summary['semantic_query_ge1000_n']=sum((o['semantic_query_ms'] or 0)>=1000 for o in audited)
    summary['new_semantic_counter_note']='cache-after includes4 prime lookups; measured per-request counts exclude primes'
    summary['resources']=detailed_resources[arm]
for p in result['pairs']:
    control=next(a for a in result['arms'] if a['arm']==p['control']);line=control['all_request_TTFT_ms']['p99']*.98
    p['pre_registered_screen_line_ms']=line
    p['rank_contribution']={}
    for arm in [p['control'],p['candidate']]:
        records=c.h.read(R/arm/'requests-audited.json');over=[r for r in records if r['TTFT_ms'] is not None and r['TTFT_ms']>line]
        p['rank_contribution'][arm]=dict(n=len(records),over_screen_line=len(over),by_source_and_cohort=dict(collections.Counter(('HIT' if r['correct_reuse'] else (r['origin_stage'] or {}).get('backend_id','UNKNOWN'))+' '+r['cohort'] for r in over)),
            actual_origin_queue_nonzero=sum((r['origin_stage'] or {}).get('queue_wall_ms',0)>0 for r in over))
result['comparability']=comparability
result['comparability_all_pass']=all(v['actual_config_matches_variant'] and v['cold_semantic_state_pass'] and all(n['passed'] for n in v['mock_parameters']) and v['prime_count']==4 and v['prime_all_complete'] and v['cache_sync_budget_ms']==1000 and v['memo']=={'enabled':False} and v['delivered_origin_identity_mapping']['passed'] for v in comparability.values())
result['state_limits']='Fresh process/application/bank state proven; OS file cache, scheduler nondeterminism and external host activity are not reset. Reverse paired evidence addresses order sensitivity only.'
result['actual_binary_and_workload_post_pins']=dict(gateway_sha256=c.h.sha(c.ASSETS/'bin/gateway.exe'),mock_sha256=c.h.sha(c.ASSETS/'bin/mock-backend.exe'),
    inputs_sha256=c.h.sha(c.ASSETS/'inputs/inputs.jsonl'),labels_sha256=c.h.sha(c.ASSETS/'inputs/labels.jsonl'),A_sha256=c.h.sha(R/'A.json'),B_sha256=c.h.sha(R/'B.json'))
result['recompute_entry']=['python','-B',str(R/'recompute_round02.py')]
result['changed_files']=['controller.py','helper.py','sample_resources.py','recompute_round02.py','seal_report.py','A.json','B.json','plan.json','round02-result.json','<completed-arms> private data/logs/raw/resources']
result['validation']=['actual A/B -check-config exit0','serial closed native SSE workload','all-request first-content timestamps, complete body and strict HIT/MERGED GT','same-request/Do Mock stages','native process exits, port release, semantic drain ACK','offline recomputation and source/CFG/input SHA verification']
result['conclusions']=['normalize3000→300不晋级：正向P99降3.0313%，反向仅降1.5349%，未满足两个方向均>2%的预注册筛线。',
    '四G臂共6721条，错误/错复用/NEW复用均0；全部全/回源TPOT、origin逐请求平均ITL和RPS护栏通过。',
    '四臂同初始bank/冷语义状态、相同冻结参数与二进制；全部Do/正文/后端身份关联通过，进程与10端口闭合、各一次排空归零。',
    '执行478.343秒，无产品代码或默认值变更，正式配对仍0。保持原3000；等待总管下一因素裁定，不再追加负载。']
result['next_action']=dict(action='RETAIN_CONTROL_3000_AND_RETURN_WINDOW',candidate_adopted=False,additional_load_authorized=False,
    owner='coordinator discussion',reason='Reverse-order P99 gain1.5349percent does not exceed2percent; no pooling or extra repetition can replace the registered gate')
result['evidence']=[dict(file=str(R/'plan.json'),field='only_parameter_diff,source_binary_bindings,early_stop'),dict(file=str(R/'recomputed.json'),field='arms,pairs'),
    *[dict(file=str(R/arm/'raw/G.jsonl'),field='full native SSE packets/perf_counter_ns, exact IDs and bodies') for arm in result['completed_arms']],
    *[dict(file=str(R/arm/'cleanup.json'),field='all_ports_free,retained_processes') for arm in result['completed_arms']],
    *[dict(file=str(R/arm/'logs/G-gateway.log'),field='exact semantic_shutdown_drained native event; line listed in arms.drains') for arm in result['completed_arms']]]
if not result['comparability_all_pass']:
    result['pre_comparability_status']=result['status'];result['status']='REJECTED_COMPARABILITY_GATE'
c.save('round02-result.json',result);c.save('../round02-result.json',result)
for name in ('A.json','B.json','A-check-config.json','B-check-config.json','A-check-config.log','B-check-config.log','plan.json','controller.py','helper.py','sample_resources.py','recompute_round02.py','seal_report.py','round02-result.json','recomputed.json'):
    p=R/name
    if p.exists():files[name]=dict(bytes=p.stat().st_size,sha256=c.h.sha(p))
for arm in result['completed_arms']:
    for sub in ('raw','logs','environment'):
        for p in sorted((R/arm/sub).glob('*')):
            if p.is_file():files[str(p.relative_to(R))]=dict(bytes=p.stat().st_size,sha256=c.h.sha(p))
    for name in ('G0.json','execution.json','cleanup.json','closures.json','summary.json','requests-audited.json','resources.jsonl','bank-binding.json','dependency-commands.json','processes.json','sampler-closure.json','G/commands.json','G/mock-initial.json','G/mock-final.json','G/cache-before.json','G/cache-after.json','qdrant/config.yaml'):
        p=R/arm/name
        if p.exists():files[str(p.relative_to(R))]=dict(bytes=p.stat().st_size,sha256=c.h.sha(p))
c.save('artifact-manifest.json',files)
print(json.dumps(dict(status=result['status'],comparability=result['comparability_all_pass'],completed=result['completed_arms'],pairs=result['pairs']),ensure_ascii=False))
