"""Independent B24 recorded both-local/busy-fast audit, offline only."""
from pathlib import Path
import argparse
import collections
import csv
import gzip
import hashlib
import io
import json
import math
import statistics

HERE=Path(__file__).resolve().parent
REV=HERE.parent.parent
BASE=REV.parent.parent
REPORT=REV/'postprocess-recovery-01'
COLD=REV/'offline-b24-tail-20261105'
SOURCES={}


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def data(path):
    path=Path(path)
    if not path.exists():path=Path(str(path)+'.gz')
    SOURCES[path.relative_to(BASE).as_posix()]=sha(path)
    raw=path.read_bytes();return gzip.decompress(raw) if path.suffix=='.gz' else raw
def read(path):return json.loads(data(path))
def csv_rows(path):return list(csv.DictReader(io.StringIO(data(path).decode('utf-8-sig'))))


def valid(field):return bool(field and field.get('valid') is True and type(field.get('value')) in (int,float) and math.isfinite(field['value']))
def local(field):return valid(field) and field.get('source')=='request_path_ewma'
def band(a,b):
    if a>min(a,b)+.02:return 'UNEXPECTED_fast_outside_band'
    return 'slow_outside_absolute_0.02_band' if b>min(a,b)+.02 else 'both_eligible_final_fast'
def bucket(value,bounds):
    if value is None:return 'UNKNOWN'
    low=0
    for high in bounds:
        if value<=high:return f'{low}-{high}'
        low=high+1
    return str(low)+'+'
def dist(values):
    values=sorted(values)
    if not values:return {'N':0,'mean':None,'p99':None}
    x=(len(values)-1)*.99;lo=math.floor(x);hi=math.ceil(x)
    return {'N':len(values),'mean':statistics.fmean(values),'p99':values[lo]+(values[hi]-values[lo])*(x-lo)}


def load_arm(arm):
    requests=csv_rows(REPORT/f'arm-{arm:02d}/requests.csv')
    by_id={r['response_request_id']:r for r in requests};assert len(by_id)=={1:1279,4:1346}[arm]
    tails={r['input_id'] for r in csv_rows(COLD/f'audit-cohorts/a{arm:02d}-worst{13 if arm==1 else 14}-to-a{4 if arm==1 else 1:02d}.csv')}
    cost=read(BASE/f'dg30v2/a{arm:02d}/batches/c030-gateway/backend-cost-verification.json')
    stages={r['request_id']:r['raw_stage_records'] for r in cost['requests']}
    phase_rows=csv_rows(COLD/'cold-score-contract-audit-20261105/population-segments/request-states.csv')
    phase={r['request_id']:r for r in phase_rows if int(r['arm'])==arm}
    capacity=read(BASE/f'dg30v2/a{arm:02d}/batches/c030-gateway/window.json')['capacity'];assert capacity==1024
    both_N=0;rows=[];details={};seen=set()
    for text in data(BASE/f'dg30v2/a{arm:02d}/batches/c030-gateway/native/gateway.stdout.log.gz').splitlines():
        if not text.startswith(b'{'):continue
        raw=json.loads(text)
        if raw.get('msg')!='request' or raw['request_id'] not in by_id:continue
        rid=raw['request_id'];assert rid not in seen;seen.add(rid)
        assert len(raw['route_decision_evidence'])==1
        decision=raw['route_decision_evidence'][0];fields=collections.defaultdict(list)
        for field in decision['fields']:fields[field['candidate_backend_id'],field['field']].append(field)
        field=lambda node,name: fields[node,name][0] if len(fields[node,name])==1 else None
        E=all(local(field(node,'ewma_ttft_ms')) for node in ('mock-a','mock-b'))
        ET=E and all(local(field(node,'effective_tpot_ms')) for node in ('mock-a','mock-b'))
        ETL=ET and all(local(field(node,'long_request_ratio')) for node in ('mock-a','mock-b'))
        assert (phase[rid]['E_state']=='both')==E
        assert E==ET==ETL
        if not E:continue
        both_N+=1
        fa,fb=field('mock-a','effective_inflight'),field('mock-b','effective_inflight')
        if not (valid(fa) and valid(fb) and fa['value']>0 and fb['value']==0 and raw['backend_id']=='mock-a'):continue
        assert decision['selected_backend']=='mock-a'
        scores={s['backend_id']:s for s in decision['candidate_scores']};assert set(scores)=={'mock-a','mock-b'}
        a,b=scores['mock-a'],scores['mock-b'];assert len(stages[rid])==1
        stage=stages[rid][0];request=by_id[rid]
        assert stage['backend_id']=='mock-a' and stage['request_id']==rid and stage['status']=='completed'
        row={'arm':arm,'input_id':request['label_id'],'request_id':rid,'client_uuid':request['client_uuid'],
             'own_original_tail':request['label_id'] in tails,'strategy':raw['route_strategy'],'tie_band_class':band(a['cost'],b['cost']),
             'a_effective_inflight':fa['value'],'b_effective_inflight':fb['value'],'inflight_source_a':fa['source'],'inflight_source_b':fb['source'],
             'visible_estimated_prompt_tokens':raw.get('estimated_prompt_tokens'),'visible_expected_output_tokens':raw.get('expected_output_tokens'),
             'visible_output_class':raw.get('output_class'),'cost_a':a['cost'],'cost_b':b['cost'],'slow_minus_fast_cost':b['cost']-a['cost'],
             'concurrency_contribution_a':a['contributions']['concurrency'],'concurrency_contribution_b':b['contributions']['concurrency'],
             'normalized_concurrency_cost_a':a['contributions']['concurrency']/1.3,
             'native_TTFT_ms':float(request['ttft_ms']),'delivered_TPOT_ms_per_Mock_unit':float(request['tpot_ms_per_Mock_unit']),
             'actual_backend_queue_ms':stage['queue_wall_ms'],'actual_backend_prefill_ms':stage['prefill_wall_ms'],
             'actual_backend_first_content_elapsed_ms':stage['first_content_elapsed_ms']}
        for node,suffix in [('mock-a','a'),('mock-b','b')]:
            for name in ('ewma_ttft_ms','effective_tpot_ms','long_request_ratio'):
                f=field(node,name)
                row[name+'_'+suffix]=f['value'];row[name+'_age_ms_'+suffix]=f['age_at_decision_ms']
            for name in ('ewma_ttft','ewma_tpot','long_request','concurrency'):
                row['contribution_'+name+'_'+suffix]=scores[node]['contributions'][name]
        row['historical_TTFT_advantage_ms']=row['ewma_ttft_ms_b']-row['ewma_ttft_ms_a']
        row['historical_TPOT_advantage_ms']=row['effective_tpot_ms_b']-row['effective_tpot_ms_a']
        row['historical_speed_contribution_advantage']=b['contributions']['ewma_ttft']+b['contributions']['ewma_tpot']-a['contributions']['ewma_ttft']-a['contributions']['ewma_tpot']
        assert math.isclose(a['contributions']['concurrency'],.25*fa['value']/capacity,abs_tol=1e-14)
        assert b['contributions']['concurrency']==0
        for score in (a,b):assert math.isclose(sum(score['contributions'].values())/1.3,score['cost'],abs_tol=1e-12)
        assert row['tie_band_class']!='UNEXPECTED_fast_outside_band'
        assert (row['strategy']=='lowest_cost')==(row['tie_band_class']=='slow_outside_absolute_0.02_band')
        rows.append(row);details[rid]={'row':row,'original_recorded_decision':decision,'original_Mock_stages':stage,
                                     'gateway_observation':raw['gateway_observation'],
                                     'visible_length_only':{k:raw.get(k) for k in ('estimated_prompt_tokens','expected_output_tokens','output_class')}}
    assert len(seen)==len(by_id)
    assert (both_N,len(rows),sum(r['own_original_tail'] for r in rows))=={1:(1242,134,0),4:(1293,130,11)}[arm]
    return rows,details,{'original_native_N':len(requests),'both_local_N':both_N,'busy_fast_final_fast_N':len(rows),
        'own_original_tail_N':len(tails),'busy_fast_own_tail_hits':sum(r['own_original_tail'] for r in rows),
        'strategy_counts':dict(collections.Counter(r['strategy'] for r in rows)),
        'band_class_counts':dict(collections.Counter(r['tie_band_class'] for r in rows)),
        'historical_TTFT_a_faster_count':sum(r['historical_TTFT_advantage_ms']>0 for r in rows),
        'historical_TPOT_a_faster_count':sum(r['historical_TPOT_advantage_ms']>0 for r in rows),
        'actual_TTFT_ms':dist([r['native_TTFT_ms'] for r in rows]),'actual_backend_queue_ms':dist([r['actual_backend_queue_ms'] for r in rows])}


def write_csv(path,rows):
    fields=list(dict.fromkeys(k for r in rows for k in r)) or ['none']
    with path.open('x',encoding='utf-8-sig',newline='') as f:writer=csv.DictWriter(f,fields);writer.writeheader();writer.writerows(rows)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output-dir',type=Path,default=HERE);args=parser.parse_args();out=args.output_dir.resolve();assert out.is_relative_to(HERE);out.mkdir(exist_ok=True,parents=True)
    ledger=BASE/'load-ledger.jsonl';before=sha(ledger)
    rows=[];details={};arms={}
    for arm in (1,4):
        arm_rows,arm_details,summary=load_arm(arm);rows+=arm_rows;details.update(arm_details);arms[str(arm)]=summary
    groups=collections.defaultdict(list)
    for row in rows:
        dims={'ALL':'ALL','occupancy_exact':str(row['a_effective_inflight']),
              'occupancy_bucket':bucket(row['a_effective_inflight'],[4,8,16,24,32]),
              'visible_prompt':bucket(row['visible_estimated_prompt_tokens'],[32,64,128,512]),
              'visible_expected_output':bucket(row['visible_expected_output_tokens'],[128,256,512,1024]),
              'strategy':row['strategy'],'band_class':row['tie_band_class']}
        dims['joint_occupancy_prompt_output_strategy']='|'.join(dims[k] for k in ('occupancy_bucket','visible_prompt','visible_expected_output','strategy'))
        for dimension,stratum in dims.items():groups[row['arm'],dimension,stratum].append(row)
    strata=[]
    for (arm,dimension,stratum),group in sorted(groups.items()):
        strata.append({'arm':arm,'dimension':dimension,'stratum':stratum,'N':len(group),'own_tail_hits':sum(r['own_original_tail'] for r in group),
                       'TTFT_ms_mean':statistics.fmean(r['native_TTFT_ms'] for r in group),
                       'backend_queue_ms_mean':statistics.fmean(r['actual_backend_queue_ms'] for r in group),
                       'historical_TTFT_advantage_ms_mean':statistics.fmean(r['historical_TTFT_advantage_ms'] for r in group),
                       'historical_TPOT_advantage_ms_mean':statistics.fmean(r['historical_TPOT_advantage_ms'] for r in group)})
    tails=[r for r in rows if r['own_original_tail']]
    candidates=[r for r in tails if r['arm']==4 and r['tie_band_class']=='slow_outside_absolute_0.02_band'
                and r['historical_TTFT_advantage_ms']>0 and r['historical_TPOT_advantage_ms']>0]
    representative=max(candidates,key=lambda r:(r['native_TTFT_ms'],r['input_id'])) if candidates else None
    checks={'absolute_not_relative_tie_band':band(.3,.321)=='slow_outside_absolute_0.02_band',
            'both_eligible_equality_boundary':band(.3,.32)=='both_eligible_final_fast',
            'fast_more_costly_inside_band_still_eligible':band(.31,.3)=='both_eligible_final_fast',
            'valid_zero_long_is_local':local({'valid':True,'source':'request_path_ewma','value':0}),
            'valid_cluster_not_local':not local({'valid':True,'source':'cluster_aggregate','value':2})}
    assert all(checks.values()) and sha(ledger)==before and all(sha(BASE/p)==v for p,v in SOURCES.items())
    result={'schema':'B24_both_local_busy_fast_independent_v1','arms':arms,'predicate':'E both-local; a effective_inflight valid>0; b effective_inflight valid==0; final=a',
            'E_ET_ETL_identical_for_all_B24_native_decisions':True,'normalization_invariants':{'capacity':1024,'concurrency_weight':.25,'total_weight_divisor':1.3,'absolute_tie_band':.02},
            'representative':representative,'representative_selection':'At most one A04 original-tail hit, complete evidence, slow outside absolute band, a historical TTFT+TPOT advantages; largest native TTFT',
            'validation':checks,'sources_sha256':SOURCES,'ledger_sha256':before,'new_load_seconds':0,
            'limitations':['Decision-complete field labels are not an atomic two-node occupancy observation.',
                          'Historical speed, visible expected lengths and recorded score are selection evidence; actual queue/body timing is outcome-only.',
                          'Tie eligibility does not prove a specific RNG draw or the idle-node counterfactual.',
                          'A01 own-tail zero is retained; neither tail nor busy-fast subset replaces original 1279/1346 acceptance denominators.',
                          'No cold-start cases, new mechanism, causal claim, or load authorization is introduced.']}
    for name,value in [('SUMMARY.json',result),('representative.json',details.get(representative['request_id']) if representative else None)]:
        with (out/name).open('x',encoding='utf-8') as f:json.dump(value,f,ensure_ascii=True,indent=2);f.write('\n')
    write_csv(out/'busy-fast-events.csv',rows);write_csv(out/'original-tail-hits.csv',tails);write_csv(out/'strata.csv',strata)
    text=['# B24 双本地有效、忙快节点仍获选的独立复核','',
          '|臂|原native/双本地有效|忙a、空闲b、最终a|原tail命中/原tail分母|b出绝对0.02带|双方合格仍选a|','|---|---|---:|---|---:|---:|']
    for arm,value in arms.items():text.append(f'|{arm}|{value["original_native_N"]}/{value["both_local_N"]}|{value["busy_fast_final_fast_N"]}|{value["busy_fast_own_tail_hits"]}/{value["own_original_tail_N"]}|{value["band_class_counts"].get("slow_outside_absolute_0.02_band",0)}|{value["band_class_counts"].get("both_eligible_final_fast",0)}|')
    text+=['','E/ET/ETL在全部B24 native决策逐条一致。134/130条事件按选择时有效占用、可见prompt估计、expected output与strategy分层；使用visible字段，不把事后actual output长度当调度已知。',
           '原记录并发贡献逐条满足0.25×effective_inflight/1024；candidate cost逐条等于全部contributions之和/1.3。绝对候选带为cost≤mincost+0.02，不是2%相对带。idle b在带外对应lowest_cost；双方带内仍选a对应tie_break_weighted_random。随机draw/seed与选b的反事实保持未知。',
           '逐11条A04原tail见original-tail-hits.csv，直接关联同请求Mock queue/prefill/first content；A01原tail0/13对照完整保留，不以空表删除该组。',
           '最多提名一个代表：'+(representative['input_id']+'；完整原decision、来源标志、score及gateway/Mock直接时间见representative.json。' if representative else '无符合全部解释条件的观测。'),
           '这些是记录字段的描述性选择与结果关联；不称原子占用、不作因果，不扩冷启动、不改原裁决或验收分母。原文件SHA和ledger未变，0新增负载。','']
    with (out/'B24-AUDIT.md').open('x',encoding='utf-8') as f:f.write('\n'.join(text))
    print(json.dumps({'arms':arms,'representative':representative['input_id'] if representative else None,'checks':checks},ensure_ascii=True))


if __name__=='__main__':main()
