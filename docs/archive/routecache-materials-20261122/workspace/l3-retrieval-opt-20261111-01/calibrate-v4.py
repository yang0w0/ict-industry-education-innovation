"""Tune only on exposed V3 cases; fresh-v4 reserved queries remain unread."""
from collections import defaultdict
import datetime as dt
import hashlib
import json
import time
import harness as h
import aiperf_compare as a
from experiment import run

COLLECTION='opt_n11000_v4'
PREFIX='calibration-v4'

def check(value, serial=False):
    result=value['groups']['ALL'];l3=value['cache_after']['semantic_l3']
    assert not result['wrong_hits'] and not result['errors'],'quality failed; preserve results and stop'
    assert not l3['failures'],'dependency failures cannot qualify settings'
    assert not any(r['cache_status'] in ('HIT','MERGED') for r in value['requests']
                   if not r['expected_hit']),'calibration negatives must never be reused'
    if serial:
        assert not l3['timeouts']
        assert not any(l3['skips'].get(k,0) for k in ('budget','busy','breaker_open','repeat_miss'))

def robust_choice(items):
    grouped=defaultdict(list)
    for item in items:grouped[item['options']['rerank_candidates']].append(item)
    # Prefer best worst-round recall; equal quality chooses smaller candidate cost.
    return min(grouped,key=lambda n:(-min(x['result']['positive_hit_rate'] for x in grouped[n]),n))

def p95(item):
    value=item['result']['positive_l3_ms']['p95']
    return float('inf') if value is None else value

def main():
    global COLLECTION
    frozen=json.loads((h.OUT/'V4-SOURCE-FROZEN.json').read_text())
    vector_selection=json.loads((h.OUT/'v4-33k/selection.json').read_text())
    COLLECTION=vector_selection['collection']
    assert COLLECTION in ('opt_n11000_v4','opt_n11000_v4_hnsw32') and vector_selection['quality_gate_passed']
    assert vector_selection['mean_recall_at20']>=.99
    assert vector_selection['hnsw_ef']==256,'gold-coverage amendment must be reflected before calibration'
    assert h.sha(h.OUT/'bin/candidate-gateway.exe')==frozen['binary_sha256']
    assert h.count(COLLECTION)==33000
    known={r['intent_id'] for r in h.lines(h.OUT/'corpus-1k/anchors.jsonl')}
    rows=[r for name in ('heldout-queries.jsonl','adversarial-same-numbers.jsonl')
          for r in h.lines(h.OUT/'corpus-10k'/name) if r['intent_id'] not in known]
    assert len(rows)==16400
    groups=defaultdict(list)
    for row in rows:groups[(row['family'],row['kind'])].append(row)
    screen=[]
    for key in sorted(groups):
        group=sorted(groups[key],key=lambda r:r['record_id'])
        screen.extend(group[(i*len(group))//10] for i in range(10))
    assert len(screen)==400
    base={'score.threshold':.7,'score.margin':.06,'max_concurrent_queries':16,
          'acquire_timeout_ms':50,'execution_core':'legacy','overlap_upstream':False,
          'vector_store.hnsw_ef':vector_selection['hnsw_ef']}
    protocol=dict(at_utc=dt.datetime.now(dt.timezone.utc).isoformat(),collection=COLLECTION,
        source_freeze_sha256=h.sha(h.OUT/'V4-SOURCE-FROZEN.json'),binary_sha256=frozen['binary_sha256'],
        exposed_regression_requests=len(rows),stratified_screen_requests=len(screen),
        order=[2,4,8,8,4,2],selection='max worst-round recall, ties prefer smaller rerank cost',
        fixed_threshold=.7,fixed_margin=.06,fresh_reserved_queries_read=0,
        vector_selection_sha256=h.sha(h.OUT/'v4-33k/selection.json'),
        target=dict(positive_correct_hit_rate=.9,positive_l3_p95_ms=100,positive_l3_p99_ms=200),
        scope='Bounded synthetic calibration; no universal optimum or real A100/Qwen performance claim.')
    assert not (h.OUT/(PREFIX+'-protocol.json')).exists()
    h.save(h.OUT/(PREFIX+'-protocol.json'),protocol)
    screens=[]
    for index,count in enumerate(protocol['order']):
        options=dict(base,rerank_candidates=count)
        value=run(f'{PREFIX}-rerank{count}-{index+1}',COLLECTION,screen,**options)
        check(value,serial=True)
        screens.append(dict(options=options,result=value['groups']['ALL']))
        h.save(h.OUT/(PREFIX+'-screens.json'),screens)
    rerank=robust_choice(screens);options=dict(base,rerank_candidates=rerank)
    quality=run(PREFIX+'-full-quality',COLLECTION,rows,**options)
    h.save(h.OUT/(PREFIX+'-quality.json'),dict(options=options,full=quality['groups']['ALL'],all=screens,
        binary_sha256=h.sha(h.OUT/'bin/candidate-gateway.exe'),cache=quality['cache_after']))
    check(quality,serial=True)
    positive=defaultdict(list)
    for row in rows:
        if row.get('expected_l3_hit'):positive[row['family']].append(row)
    for family in positive:positive[family]=sorted(positive[family],key=lambda r:(r['intent_id'],r['record_id']))[:20]
    probe=[]
    for i in range(20):
        for family in sorted(positive):
            number=len(probe)//2;left=910000000+number;right=710000000+number
            prompt=f'请计算整数{left}与{right}的和，只返回精确整数结果。'
            request=dict(model=h.MODEL,messages=[dict(role='user',content=prompt)],stream=True,max_tokens=128,temperature=0)
            new=dict(record_id=f'cal-v4-new-{number:05}',intent_id=f'cal-v4-new-{number:05}',family='new_arithmetic',
                kind='new',tenant_id='test-retrieval',expected_l3_hit=False,expected_answer=str(left+right),prompt=prompt,request=request,
                prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest())
            probe.extend((new,positive[family][i]))
    with (h.OUT/(PREFIX+'-pool-queries.jsonl')).open('x',encoding='utf-8') as file:
        for row in probe:file.write(json.dumps(row,ensure_ascii=False)+'\n')
    matrix=[]
    def cases():
        for pool,wait in ((4,2),(8,25),(16,50),(32,100)):yield pool,wait,'staged',f'pool{pool}'
        best=max(matrix,key=lambda x:(x['result']['positive_hit_rate'],-p95(x)))
        for core in ('legacy','staged'):
            yield best['options']['max_concurrent_queries'],best['options']['acquire_timeout_ms'],core,'repeat-'+core
    for pool,wait,core,label in cases():
        case=PREFIX+'-'+label;folder=h.OUT/case;folder.mkdir();cluster=a.Cluster(folder)
        selected=dict(options,max_concurrent_queries=pool,acquire_timeout_ms=wait,execution_core=core)
        try:
            cluster.start()
            with h.Gateway(case+'/instance',a.make_config(COLLECTION,selected,'gateway')) as gateway:
                gateway.wait_index(33000);initial=cluster.status();start=time.monotonic()
                value=h.evaluate(gateway,probe,64);value.update(elapsed_seconds=time.monotonic()-start,options=selected,
                    cache_after=gateway.stats(),initial_status=initial,final_status=cluster.status())
                value['rps']=len(probe)/value['elapsed_seconds'];h.save(folder/'result.json',value)
                check(value)
                assert value['cache_after']['semantic_l3']['stores']==0 and not any(value['cache_after']['layer_hits'].values())
                assert h.count(COLLECTION)==33000
                item=dict(options=selected,result=value['groups']['ALL'],rps=value['rps'],
                    client_http_inflight_peak=value['client_http_inflight_peak'],skips=value['cache_after']['semantic_l3']['skips'])
                matrix.append(item);h.save(h.OUT/(PREFIX+'-pool-matrix.json'),matrix)
                print(json.dumps(item,ensure_ascii=True),flush=True)
        finally:cluster.close()
    target=[x for x in matrix if x['result']['positive_hit_rate']>=.9
            and x['result']['positive_l3_timing_coverage']==1
            and x['result']['positive_l3_ms']['p95']<=100 and x['result']['positive_l3_ms']['p99']<=200]
    best=min(target,key=p95) if target else max(matrix,key=lambda x:(x['result']['positive_hit_rate'],-p95(x)))
    runtime=run(PREFIX+'-selected-c1-smoke',COLLECTION,screen,**best['options'])
    check(runtime,serial=True)
    h.save(h.OUT/(PREFIX+'-selected-c1-smoke.json'),dict(options=best['options'],result=runtime['groups']['ALL'],
        cache=runtime['cache_after'],scope='400 exposed stratified requests; selected runtime smoke, not full legacy qualification'))
    gate=dict(safety_qualified=True,target_reached=bool(target),quality_file=PREFIX+'-quality.json',
        quality_sha256=h.sha(h.OUT/(PREFIX+'-quality.json')),matrix_file=PREFIX+'-pool-matrix.json',
        matrix_sha256=h.sha(h.OUT/(PREFIX+'-pool-matrix.json')),binary_sha256=h.sha(h.OUT/'bin/candidate-gateway.exe'),
        safety_mode='16400 exposed C1 legacy non-overlap; selected runtime separately checked on 400 and independent C64',
        selected_c1_smoke_sha256=h.sha(h.OUT/(PREFIX+'-selected-c1-smoke.json')))
    h.save(h.OUT/'CALIBRATION-GATE-V4.json',gate)
    selection=dict(collection=COLLECTION,options=best['options'],candidate_binary_sha256=gate['binary_sha256'],
        calibration_gate='CALIBRATION-GATE-V4.json',calibration_target_reached=bool(target),calibration=best,
        full_c1_quality=quality['groups']['ALL'],scope=protocol['scope'])
    h.save(h.OUT/'selected-profile-v4.json',selection)
    h.save(h.OUT/'best-config-v4.json',h.configuration(COLLECTION,readonly=True,**selection['options']))

if __name__=='__main__':main()
