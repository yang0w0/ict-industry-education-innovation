"""Complete initial32/steady denominators and sample-limited correct-hit quantiles."""
import math
from protocol import require,full_request_tpot

def quantile(values,p):
    if not values:return None
    values=sorted(values);at=(len(values)-1)*p;a=math.floor(at);b=math.ceil(at)
    return values[a]+(values[b]-values[a])*(at-a)

def partition_metrics(rows):
    require(len({x['sequence'] for x in rows})==len(rows),'duplicate input sequence in one arm')
    for x in rows:
        reused=x['cache_status'] in ('HIT','MERGED')
        correct=x['success'] and x['cache_status']=='HIT' and x['cache_layer']=='L3' and x['cohort']=='REPEAT' and x['answer']==x['gold_answer']
        wrong=reused and (x['cohort']=='NEW' or x['answer']!=x['gold_answer'])
        require(x['correct_l3_hit']==correct and x['wrong_reuse']==wrong,'audited correctness flags disagree with complete answer/cohort/layer')
    result={}
    for name,group in (('ALL',rows),('INITIAL32',[x for x in rows if x['sequence']<32]),
            ('STEADY',[x for x in rows if x['sequence']>=32])):
        success=[x for x in group if x['success']]
        repeat=[x for x in group if x['cohort']=='REPEAT']
        hits=[x for x in group if x['correct_l3_hit']]
        def hit_quantiles(field):
            values=[x[field] for x in hits if x.get(field) is not None]
            return {'observed':len(values),'expected_correct_hits':len(hits),
                'min':min(values) if values else None,'max':max(values) if values else None,
                'quantiles':{f'p{p}':{'minimum_n':n,'value_ms':quantile(values,p/100) if len(values)>=n and len(values)==len(hits) else None,
                    'status':'OBSERVED_DESCRIPTIVE' if len(values)>=n and len(values)==len(hits) else 'UNKNOWN_INSUFFICIENT_OR_MISSING'}
                    for p,n in ((10,10),(50,2),(90,10),(95,20),(99,100))}}
        result[name]={'requests_started':len(group),'success_complete':len(success),
            'HTTP_failures':sum(not x['success'] for x in group),'cancelled':sum(bool(x.get('cancelled')) for x in group),
            'REPEAT_all':len(repeat),'NEW_all':sum(x['cohort']=='NEW' for x in group),
            'correct_L3_hits':len(hits),'correct_L3_hit_rate_over_all_REPEAT':len(hits)/len(repeat) if repeat else None,
            'wrong_reuse':sum(x['wrong_reuse'] for x in group),
            'NEW_reuse':sum(x['cohort']=='NEW' and x['cache_status'] in ('HIT','MERGED') for x in group),
            'cohort_final_delivery_counts':{cohort+'/'+status:sum(x['cohort']==cohort and (x['cache_status'] in ('HIT','MERGED'))==(status=='HIT') for x in group)
                for cohort in ('NEW','REPEAT') for status in ('HIT','MISS')},
            'client_TTFT_P99_ms':quantile([x['native_ttft_ms'] for x in success],.99),
            'correct_hit_TTFT_ms':hit_quantiles('native_ttft_ms'),'correct_hit_L3_ms':hit_quantiles('l3_ms'),
            'receive_full_request_TPOT':full_request_tpot(group,'receive_tpot_ms'),
            'server_full_request_TPOT':full_request_tpot(group,'mock_decode_wall_per_work_unit_ms')}
    return {'partitions':result,'split':'Original frozen input sequence0..31 vs >=32, every dispatched audited business row; not a claim of equal elapsed windows.',
        'correct_hit_quantile_rule':'Fixed min n p10/p90=10,p50=2,p95=20,p99=100; insufficient/missing=>UNKNOWN. Descriptive only, no confidence interval claim.',
        'retrieved_anchor_and_first_proven_rejection':'UNKNOWN unless actual per-request stage evidence exists; final MISS cannot identify rejection stage or full-bank recall.',
        'diagnostic_OFF':'Private per-stage absence expected, not dropped0 or proof no candidate.'}
