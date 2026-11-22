"""Serial answer-quality qualification followed by balanced four-node admission tests."""
from collections import defaultdict
import copy
import json
import time
import harness as h
import aiperf_compare as a
from experiment import run

rows=h.lines(h.OUT/'corpus-1k/train-queries.jsonl')+h.lines(h.OUT/'corpus-1k/adversarial-same-numbers.jsonl')
strata=defaultdict(list)
for row in rows:strata[(row['family'],row['kind'])].append(row)
screen=[row for key in sorted(strata) for row in strata[key][::10]]
base={'score.threshold':.7,'score.margin':.06,'max_concurrent_queries':16,'acquire_timeout_ms':50,
    'execution_core':'legacy','overlap_upstream':False,'vector_store.hnsw_ef':0}
screens=[]
for index,count in enumerate((2,4,8,2)):
    options=dict(base,rerank_candidates=count)
    value=run(f'geometry-v3-rerank{count}-{index+1}','opt_n10000_v3',screen,**options)
    screens.append(dict(options=options,result=value['groups']['ALL']))
safe=[x for x in screens if not x['result']['wrong_hits'] and not x['result']['errors']]
if not safe:raise RuntimeError('no safe serial rerank candidate')
best=max(safe,key=lambda x:(x['result']['positive_hit_rate'],-x['result']['positive_l3_ms']['p95']))
quality=run('geometry-v3-full-quality','opt_n10000_v3',rows,**best['options'])
q=quality['groups']['ALL']
h.save(h.OUT/'geometry-v3-quality.json',dict(options=best['options'],full=q,all=screens,
    binary_sha256=h.sha(h.OUT/'bin/candidate-gateway.exe'),cache=quality['cache_after']))
assert not q['wrong_hits'] and not q['errors'],'unmasked full C1 quality failed; independent holdout remains closed'

families=defaultdict(list)
for row in rows:
    if row.get('expected_l3_hit'):families[row['family']].append(row)
for family in families:families[family]=sorted(families[family],key=lambda r:(r['intent_id'],r['record_id']))[:20]
probe=[]
for index in range(20):
    for family in sorted(families):
        positive=families[family][index];number=len(probe)//2;left=900000000+number;right=700000000+number
        new=copy.deepcopy(positive);new.update(record_id=f'new-v3-{number:05}',family='new_arithmetic',kind='new',expected_l3_hit=False,
            expected_answer=str(left+right),prompt=f'请计算整数{left}与{right}的和，只返回精确整数结果。')
        new['request']['messages']=[dict(role='user',content=new['prompt'])];probe.extend((new,positive))
assert len(probe)==400
with (h.OUT/'geometry-v3-pool-queries.jsonl').open('x',encoding='utf-8') as output:
    for row in probe:output.write(json.dumps(row,ensure_ascii=False)+'\n')
matrix=[]
def candidates():
    for pool,wait in ((4,2),(8,25),(16,50),(32,100)):yield pool,wait,'staged',f'pool{pool}'
    safe=[x for x in matrix if not x['result']['wrong_hits'] and not x['result']['errors']]
    if not safe:raise RuntimeError('no safe admission profile')
    best=max(safe,key=lambda x:(x['result']['positive_hit_rate'],-x['result']['positive_l3_ms']['p95']))
    for core in ('legacy','staged'):
        yield best['options']['max_concurrent_queries'],best['options']['acquire_timeout_ms'],core,'core-'+core
for pool,wait,core,label in candidates():
    case='geometry-v3-'+label;folder=h.OUT/case;folder.mkdir();cluster=a.Cluster(folder)
    options=dict(best['options'],max_concurrent_queries=pool,acquire_timeout_ms=wait,execution_core=core)
    try:
        cluster.start()
        with h.Gateway(case+'/instance',a.make_config('opt_n10000_v3',options,'gateway')) as gateway:
            gateway.wait_index(30000);initial=cluster.status();began=time.monotonic()
            value=h.evaluate(gateway,probe,64);value.update(elapsed_seconds=time.monotonic()-began,options=options,
                cache_after=gateway.stats(),initial_status=initial,final_status=cluster.status())
            value['rps']=len(probe)/value['elapsed_seconds'];h.save(folder/'result.json',value)
            assert not any(row['hit'] for row in value['requests'] if row['kind']=='new')
            assert value['cache_after']['semantic_l3']['stores']==0 and not any(value['cache_after']['layer_hits'].values())
            assert h.count('opt_n10000_v3')==30000
            item=dict(options=options,result=value['groups']['ALL'],rps=value['rps'],
                client_http_inflight_peak=value['client_http_inflight_peak'],skips=value['cache_after']['semantic_l3']['skips'])
            matrix.append(item);print(json.dumps(item,ensure_ascii=True),flush=True)
    finally:cluster.close()
h.save(h.OUT/'geometry-v3-pool-matrix.json',matrix)
safe=[x for x in matrix if not x['result']['wrong_hits'] and not x['result']['errors']]
target=[x for x in safe if x['result']['positive_hit_rate']>=.9 and x['result']['positive_l3_ms']['p95']<=100 and x['result']['positive_l3_ms']['p99']<=200]
best=min(target,key=lambda x:x['result']['positive_l3_ms']['p95']) if target else max(safe,key=lambda x:(x['result']['positive_hit_rate'],-x['result']['positive_l3_ms']['p95']))
gate=dict(safety_qualified=True,target_reached=bool(target),quality_file='geometry-v3-quality.json',
    quality_sha256=h.sha(h.OUT/'geometry-v3-quality.json'),matrix_sha256=h.sha(h.OUT/'geometry-v3-pool-matrix.json'),
    binary_sha256=h.sha(h.OUT/'bin/candidate-gateway.exe'))
h.save(h.OUT/'CALIBRATION-GATE-V3.json',gate)
selected=dict(collection='opt_n10000_v3',options=best['options'],candidate_binary_sha256=gate['binary_sha256'],
    calibration_gate='CALIBRATION-GATE-V3.json',calibration_target_reached=bool(target),calibration=best,
    full_c1_quality=q,scope='Synthetic fixed bank; performance and serial quality modes explicitly separated.')
h.save(h.OUT/'selected-profile-v3.json',selected)
h.save(h.OUT/'best-config-v3.json',h.configuration(selected['collection'],readonly=True,**selected['options']))
