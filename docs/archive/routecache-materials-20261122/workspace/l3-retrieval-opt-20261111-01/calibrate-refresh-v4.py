"""ABBA comparison of refresh intervals on the explicitly immutable native bank."""
import copy
import datetime as dt
import hashlib
import json
import statistics
import time
import harness as h
import aiperf_compare as a
from calibrate_v4 import check
from experiment import run

selected=json.loads((h.OUT/'selected-profile-v4.json').read_text(encoding='utf-8'))
collection=selected['collection'];base=selected['options']
source=h.lines(h.OUT/'calibration-v4-pool-queries.jsonl');probe=[]
for repeat in range(2):
    for row in source:
        value=copy.deepcopy(row);number=len(probe)//2
        value['record_id']=f'refresh-v4-{len(probe):04}'
        if value['kind']=='new':
            left=920000000+number;right=720000000+number
            prompt=f'请计算整数{left}与{right}的和，只返回精确整数结果。'
            value.update(intent_id=f'refresh-v4-new-{number:04}',expected_answer=str(left+right),prompt=prompt,
                prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest())
            value['request']['messages']=[dict(role='user',content=prompt)]
        probe.append(value)
assert len(probe)==800 and len({r['prompt'] for r in probe if r['kind']=='new'})==400
protocol=dict(at_utc=dt.datetime.now(dt.timezone.utc).isoformat(),order=[15000,300000,300000,15000],
    requests_each=800,concurrency=64,repeat_fraction=.5,source_selection_sha256=h.sha(h.OUT/'selected-profile-v4.json'),
    decision='Compare worst-round recall first; ties choose lower mean positive p95, then original interval.',
    static_bank_assumption='Read-only owned bank, full before/after identity checked elsewhere; no external writer. Not suitable as a default for mutable banks.',
    freshness_and_timeout='IndexRefresh/2 is tick; IndexRefresh also bounds stale visibility and metadata-load timeout. No source/default setting changes.',
    fresh_reserved_queries_read=0)
assert not (h.OUT/'refresh-v4-protocol.json').exists()
h.save(h.OUT/'refresh-v4-protocol.json',protocol)
with (h.OUT/'refresh-v4-queries.jsonl').open('x',encoding='utf-8') as output:
    for row in probe:output.write(json.dumps(row,ensure_ascii=False)+'\n')
matrix=[]
for index,refresh in enumerate(protocol['order']):
    case=f'refresh-v4-{refresh}-{index+1}';folder=h.OUT/case;folder.mkdir();cluster=a.Cluster(folder)
    options=dict(base,**{'stage1.index_refresh_ms':refresh})
    try:
        cluster.start()
        with h.Gateway(case+'/instance',a.make_config(collection,options,'gateway')) as gateway:
            gateway.wait_index(33000);initial=cluster.status();start=time.monotonic()
            value=h.evaluate(gateway,probe,64);value.update(elapsed_seconds=time.monotonic()-start,
                options=options,cache_after=gateway.stats(),initial_status=initial,final_status=cluster.status())
            value['rps']=len(probe)/value['elapsed_seconds'];h.save(folder/'result.json',value)
            check(value)
            assert value['cache_after']['semantic_l3']['stores']==0 and not any(value['cache_after']['layer_hits'].values())
            assert h.count(collection)==33000
            matrix.append(dict(case=case,options=options,result=value['groups']['ALL'],rps=value['rps']))
            h.save(h.OUT/'refresh-v4-matrix.json',matrix)
    finally:cluster.close()
groups={refresh:[x for x in matrix if x['options']['stage1.index_refresh_ms']==refresh] for refresh in (15000,300000)}
def rank(refresh):
    rows=groups[refresh]
    assert all(x['result']['positive_l3_timing_coverage']==1 for x in rows)
    return (-min(x['result']['positive_hit_rate'] for x in rows),
            statistics.mean(x['result']['positive_l3_ms']['p95'] for x in rows),refresh!=15000)
choice=min(groups,key=rank);options=dict(base,**{'stage1.index_refresh_ms':choice})
smoke=run('refresh-v4-selected-c1',collection,source,**options);check(smoke,serial=True)
h.save(h.OUT/'refresh-v4-selected-c1.json',dict(options=options,result=smoke['groups']['ALL'],cache=smoke['cache_after']))
prior_gate=json.loads((h.OUT/'CALIBRATION-GATE-V4.json').read_text(encoding='utf-8'))
gate=dict(prior_gate,matrix_file='refresh-v4-matrix.json',matrix_sha256=h.sha(h.OUT/'refresh-v4-matrix.json'),
    prior_gate_file='CALIBRATION-GATE-V4.json',prior_gate_sha256=h.sha(h.OUT/'CALIBRATION-GATE-V4.json'),
    selected_c1_smoke_file='refresh-v4-selected-c1.json',selected_c1_smoke_sha256=h.sha(h.OUT/'refresh-v4-selected-c1.json'),
    target_reached=all(x['result']['positive_hit_rate']>=.9 and x['result']['positive_l3_ms']['p95']<=100
        and x['result']['positive_l3_ms']['p99']<=200 for x in groups[choice]))
h.save(h.OUT/'CALIBRATION-GATE-V4-FINAL.json',gate)
final=dict(selected,options=options,calibration_gate='CALIBRATION-GATE-V4-FINAL.json',
    calibration_target_reached=gate['target_reached'],refresh_calibration=dict(interval_ms=choice,rank={str(k):rank(k) for k in groups}),
    scope=selected['scope']+' Static read-only bank; external writes require reconsidering refresh visibility.')
h.save(h.OUT/'selected-profile-v4-final.json',final)
h.save(h.OUT/'best-config-v4-final.json',h.configuration(collection,readonly=True,**options))
