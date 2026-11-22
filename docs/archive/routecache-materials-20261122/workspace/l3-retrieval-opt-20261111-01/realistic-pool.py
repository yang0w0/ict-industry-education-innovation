"""Admission calibration on the user's four-node, balanced workload."""
from collections import defaultdict
import copy
import json
import time
import harness as h
import aiperf_compare as a
from experiment import run

quality=json.loads((h.OUT/'geometry-v2-quality.json').read_text(encoding='utf-8'))
assert quality['full']['wrong_hits']==0 and quality['full']['errors']==0
assert quality['binary_sha256']==h.sha(h.OUT/'bin/candidate-gateway.exe'),'binary changed after full quality calibration'
options=quality['selection']['options']
serial_options=dict(options,execution_core='legacy',overlap_upstream=False)
serial_rows=h.lines(h.OUT/'corpus-1k/train-queries.jsonl')+h.lines(h.OUT/'corpus-1k/adversarial-same-numbers.jsonl')
serial=run('geometry-v2-serial-quality','opt_n10000_v3',serial_rows,**serial_options)
h.save(h.OUT/'geometry-v2-serial-quality.json',dict(options=serial_options,full=serial['groups']['ALL'],
    cache=serial['cache_after'],binary_sha256=h.sha(h.OUT/'bin/candidate-gateway.exe')))
assert not serial['groups']['ALL']['wrong_hits'] and not serial['groups']['ALL']['errors'],'unmasked serial quality failed'
families=defaultdict(list)
for row in h.lines(h.OUT/'corpus-1k/train-queries.jsonl'):
    if row.get('expected_l3_hit'):families[row['family']].append(row)
for family in families:families[family]=sorted(families[family],key=lambda r:(r['intent_id'],r['record_id']))[:20]
rows=[]
for index in range(20):
    for family in sorted(families):
        positive=families[family][index];number=len(rows)//2
        left=900000000+number;right=700000000+number
        new=copy.deepcopy(positive);new.update(record_id=f'new-pool-{number:05}',family='new_arithmetic',kind='new',expected_l3_hit=False,
            expected_answer=str(left+right),prompt=f'请计算整数{left}与{right}的和，只返回精确整数结果。')
        new['request']['messages']=[dict(role='user',content=new['prompt'])]
        rows.extend((new,positive))
assert len(rows)==400 and sum(r.get('expected_l3_hit',False) for r in rows)==200
with (h.OUT/'geometry-v2-pool-queries.jsonl').open('x',encoding='utf-8') as output:
    for row in rows:output.write(json.dumps(row,ensure_ascii=False)+'\n')
matrix=[]
def cases():
    for pool,wait in ((4,2),(8,25),(16,50),(32,100)):yield pool,wait,'staged',f'geometry-v2-pool{pool}'
    safe=[x for x in matrix if not x['result']['wrong_hits'] and not x['result']['errors']]
    if not safe:raise RuntimeError('no safe staged calibration case')
    best=max(safe,key=lambda x:(x['result']['positive_hit_rate'],-x['result']['positive_l3_ms']['p95']))
    for core in ('legacy','staged'):
        yield best['options']['max_concurrent_queries'],best['options']['acquire_timeout_ms'],core,'geometry-v2-core-'+core
for pool,wait,core,case in cases():
    folder=h.OUT/case;folder.mkdir()
    cluster=a.Cluster(folder)
    current=dict(options,max_concurrent_queries=pool,acquire_timeout_ms=wait,execution_core=core,**{'vector_store.hnsw_ef':0})
    try:
        cluster.start();cfg=a.make_config('opt_n10000_v3',current,'gateway')
        with h.Gateway(case+'/instance',cfg) as gateway:
            gateway.wait_index(30000);before=cluster.status();start=time.monotonic()
            result=h.evaluate(gateway,rows,64);result['elapsed_seconds']=time.monotonic()-start
            result['rps']=len(rows)/result['elapsed_seconds'];result['cache_after']=gateway.stats()
            result['initial_status']=before;result['final_status']=cluster.status();result['options']=current
            h.save(folder/'result.json',result)
            assert not any(row['hit'] for row in result['requests'] if row['kind']=='new'),'NEW reuse is forbidden'
            assert result['cache_after']['semantic_l3']['stores']==0 and not any(result['cache_after']['layer_hits'].values())
            assert h.count('opt_n10000_v3')==30000
            item=dict(kind='pool',options=current,result=result['groups']['ALL'],rps=result['rps'],
                client_http_inflight_peak=result['client_http_inflight_peak'],skips=result['cache_after']['semantic_l3']['skips'])
            matrix.append(item);print(json.dumps(item,ensure_ascii=True),flush=True)
    finally:cluster.close()
h.save(h.OUT/'geometry-v2-pool-matrix.json',matrix)
safe=[x for x in matrix if not x['result']['wrong_hits'] and not x['result']['errors']]
if not safe:raise RuntimeError('no safe admission profile')
target=[x for x in safe if x['result']['positive_hit_rate']>=.90 and x['result']['positive_l3_ms']['p95']<=100 and x['result']['positive_l3_ms']['p99']<=200]
best=min(target,key=lambda x:x['result']['positive_l3_ms']['p95']) if target else max(safe,key=lambda x:(x['result']['positive_hit_rate'],-x['result']['positive_l3_ms']['p95']))
selected=dict(collection='opt_n10000_v3',options=best['options'],candidate_binary_sha256=h.sha(h.OUT/'bin/candidate-gateway.exe'),
    calibration_target_reached=bool(target),calibration=best,full_c1_quality=serial['groups']['ALL'],
    qdrant='auto ef0, measured dense Recall@20 0.99921875; actual narrowed pipeline is separately validated')
h.save(h.OUT/'selected-profile-v2.json',selected)
h.save(h.OUT/'best-config-v2.json',h.configuration(selected['collection'],readonly=True,**selected['options']))
h.save(h.OUT/'CALIBRATION-GATE-V2.json',dict(safety_qualified=True,target_reached=bool(target),quality_sha256=h.sha(h.OUT/'geometry-v2-serial-quality.json'),
    pool_matrix_sha256=h.sha(h.OUT/'geometry-v2-pool-matrix.json'),binary_sha256=selected['candidate_binary_sha256'],
    note='Original HOLD-CALIBRATION.json retained as historical failure evidence; selected profile requalified at C1.'))
