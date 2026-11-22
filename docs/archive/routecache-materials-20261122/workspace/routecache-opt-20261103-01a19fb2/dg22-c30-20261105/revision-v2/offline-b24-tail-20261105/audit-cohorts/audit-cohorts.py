"""Offline fixed-input tail cohorts. Never opens workload or raw SSE bodies."""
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
import sys

HERE=Path(__file__).resolve().parent
REV=HERE.parent.parent
BASE=REV.parent.parent
REPORT=REV/'postprocess-recovery-01'
CAMPAIGN=BASE/'dg30v2'
SOURCES={}
OUT=HERE


def read_bytes(path):
    path=Path(path)
    if not path.exists():path=Path(str(path)+'.gz')
    raw=path.read_bytes();SOURCES[str(path.relative_to(BASE))]=hashlib.sha256(raw).hexdigest()
    return gzip.decompress(raw) if path.suffix=='.gz' else raw


def read_json(path):return json.loads(read_bytes(path))
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def quantile(values,p):
    values=sorted(values)
    if not values:return None
    i=(len(values)-1)*p;lo=math.floor(i);hi=math.ceil(i)
    return values[lo]+(values[hi]-values[lo])*(i-lo)


def distribution(values):
    known=[v for v in values if isinstance(v,(int,float)) and math.isfinite(v)]
    return {'known':len(known),'missing':len(values)-len(known),'mean':statistics.fmean(known) if known else None,
            'p50':quantile(known,.5),'p99':quantile(known,.99),'min':min(known) if known else None,'max':max(known) if known else None}


def index(rows,key):
    result=collections.defaultdict(list)
    for row in rows:result[row.get(key)].append(row)
    return result


def unique(rows,key):
    result=index(rows,key)
    duplicates={str(k):len(v) for k,v in result.items() if k is None or len(v)!=1}
    return {k:v[0] for k,v in result.items() if k is not None and len(v)==1},duplicates


def bucket(value,bounds):
    if value is None:return 'UNKNOWN'
    low=0
    for high in bounds:
        if value<=high:return f'{low}-{high}'
        low=high+1
    return f'{low}+'


def load_arm(arm):
    request_rows=list(csv.DictReader(io.StringIO(read_bytes(REPORT/f'arm-{arm:02d}/requests.csv').decode('utf-8-sig'))))
    trace=[json.loads(line) for line in read_bytes(CAMPAIGN/f'a{arm:02d}/batches/c030-gateway/artifacts/profile_export.jsonl').splitlines()]
    trace_by,duplicate_trace=unique([{'client_uuid':r['metadata']['x_request_id'],'record':r} for r in trace],'client_uuid')
    stages=[json.loads(line) for line in read_bytes(REPORT/f'arm-{arm:02d}/request-stage-index.jsonl.gz').splitlines()]
    stage_by,duplicate_stage=unique(stages,'request_id')
    cost=read_json(CAMPAIGN/f'a{arm:02d}/batches/c030-gateway/backend-cost-verification.json')
    cost_by,duplicate_cost=unique(cost['requests'],'request_id')
    result=[]
    for row in request_rows:
        native=trace_by[row['client_uuid']]['record'];metadata=native['metadata'];metrics=native['metrics']
        assert metadata['conversation_id']==row['label_id']
        ttft=metrics['time_to_first_token']['value']
        assert math.isclose(ttft,float(row['ttft_ms']),rel_tol=1e-12,abs_tol=1e-9)
        physical=cost_by[row['response_request_id']]
        assert physical['is_prime'] is False and physical['Do_calls']==1
        direct=physical['raw_stage_records'];assert len(direct)==1
        direct=direct[0];assert direct['status']=='completed'
        assert direct['request_id']==row['response_request_id'] and direct['backend_id']==row['backend_id']
        assert math.isclose(direct['queue_wall_ms'],float(row['backend_queue_ms']),abs_tol=1e-9)
        assert math.isclose(direct['prefill_wall_ms'],float(row['backend_prefill_ms']),abs_tol=1e-9)
        assert direct['output_work_units']==int(row['output_Mock_units'])
        stage=stage_by[row['response_request_id']]
        record={'arm':arm,'input_id':row['label_id'],'cohort':row['cohort'],'intent_id':row['intent_id'],
                'client_uuid':row['client_uuid'],'response_request_id':row['response_request_id'],
                'text_sha256':row['text_sha256'],'backend_id':row['backend_id'],'ttft_ms':ttft,
                'backend_queue_ms':direct['queue_wall_ms'],'backend_prefill_ms':direct['prefill_wall_ms'],
                'backend_first_content_elapsed_ms':direct.get('first_content_elapsed_ms'),
                'selection_to_first_visible_body_ms':stage.get('selection_to_first_visible_body_ms'),
                'gateway_before_first_dispatch_ms':stage.get('gateway_before_first_dispatch_ms'),
                'gateway_selection_ms':stage.get('gateway_selection_ms'),
                'input_native_sequence_tokens':metrics.get('input_sequence_length',{}).get('value'),
                'output_native_sequence_tokens':metrics.get('output_sequence_length',{}).get('value'),
                'output_Mock_work_units':direct['output_work_units'],
                'native_start_perf_ns':int(row['start_perf_ns'])}
        result.append(record)
    for ordinal,row in enumerate(sorted(result,key=lambda r:(r['native_start_perf_ns'],r['input_id'])),1):
        row['start_ordinal']=ordinal;row['ordinal_quartile']=min(4,math.ceil(ordinal/len(result)*4))
    by,duplicates=unique(result,'input_id')
    assert not duplicate_trace and not duplicate_stage and not duplicate_cost
    return result,by,{'duplicate_input_ids':duplicates,'duplicate_client_UUIDs':duplicate_trace,
                     'duplicate_stage_response_ids':duplicate_stage,'duplicate_cost_response_ids':duplicate_cost}


FIELDS=('backend_id','ttft_ms','backend_queue_ms','backend_prefill_ms','backend_first_content_elapsed_ms',
        'selection_to_first_visible_body_ms','gateway_before_first_dispatch_ms','gateway_selection_ms',
        'input_native_sequence_tokens','output_native_sequence_tokens','output_Mock_work_units','start_ordinal','ordinal_quartile')


def pair_row(source,target,tail_rank=None):
    result={'input_id':source['input_id'],'cohort':source['cohort'],'source_arm':source['arm'],
            'target_arm':4 if source['arm']==1 else 1,'source_tail_rank':tail_rank,
            'counterpart_status':'MISSING' if target is None else 'MATCHED_UNIQUE'}
    for key in FIELDS:
        result['source_'+key]=source.get(key)
        result['target_'+key]=target.get(key) if target else None
        if key.endswith('_ms'):
            a,b=source.get(key),target.get(key) if target else None
            result['target_minus_source_'+key]=b-a if a is not None and b is not None else None
    if target:
        result['input_text_sha_equal']=source['text_sha256']==target['text_sha256']
        result['output_work_equal']=source['output_Mock_work_units']==target['output_Mock_work_units']
        result['input_native_length_equal']=source['input_native_sequence_tokens']==target['input_native_sequence_tokens']
    return result


def cohort(source,other,count):
    worst=sorted(source,key=lambda r:(-r['ttft_ms'],r['input_id']))[:count]
    pairs=[pair_row(row,other.get(row['input_id']),i) for i,row in enumerate(worst,1)]
    matched=[r for r in pairs if r['counterpart_status']=='MATCHED_UNIQUE']
    summary={'source_N':len(source),'tail_N':count,'matched_N':len(matched),'missing_input_ids':[r['input_id'] for r in pairs if r['counterpart_status']=='MISSING'],
             'source_node_counts':dict(collections.Counter(r['source_backend_id'] for r in pairs)),
             'counterpart_node_counts':dict(collections.Counter(r['target_backend_id'] for r in matched)),
             'source_TTFT_ms':distribution([r['source_ttft_ms'] for r in pairs]),
             'counterpart_TTFT_ms_matched_only':distribution([r['target_ttft_ms'] for r in matched]),
             'paired_TTFT_delta_ms_target_minus_source':distribution([r['target_minus_source_ttft_ms'] for r in matched])}
    return worst,pairs,summary


def paired_summary(rows):
    result={'N':len(rows)}
    for key in ('ttft_ms','backend_queue_ms','backend_prefill_ms','backend_first_content_elapsed_ms','selection_to_first_visible_body_ms'):
        for side in ('source','target','target_minus_source'):
            result[side+'_'+key]=distribution([r[side+'_'+key] for r in rows])
    return result


def write_csv(name,rows):
    path=OUT/name
    fields=list(dict.fromkeys(key for row in rows for key in row))
    with path.open('x',encoding='utf-8-sig',newline='') as handle:
        writer=csv.DictWriter(handle,fieldnames=fields or ['none']);writer.writeheader();writer.writerows(rows)


def validation_fixture():
    rows=[{'input_id':'one','cohort':'NEW','ttft_ms':9,'backend_id':'mock-b','arm':1},
          {'input_id':'two','cohort':'REPEAT','ttft_ms':8,'backend_id':'mock-a','arm':1}]
    by,duplicate=unique([{'input_id':'one'},{'input_id':'one'},{'input_id':'three'}],'input_id')
    assert duplicate=={'one':2} and 'one' not in by
    tail,pairs,summary=cohort(rows,{},2)
    assert summary['matched_N']==0 and summary['missing_input_ids']==['one','two']
    assert all(r['counterpart_status']=='MISSING' and r['target_ttft_ms'] is None for r in pairs)
    assert quantile([1,2,3],.5)==2 and distribution([None])['mean'] is None
    return {'duplicate_IDs_not_merged':True,'missing_counterparts_not_zero':True,'tail_sorted_by_TTFT':True,'quantile_linear_fixture':True}


def main():
    global OUT
    parser=argparse.ArgumentParser();parser.add_argument('--output-dir',type=Path,default=HERE);args=parser.parse_args()
    OUT=args.output_dir.resolve()
    if not OUT.is_relative_to(HERE):raise ValueError('Only this new audit directory may receive analysis output')
    OUT.mkdir(parents=True,exist_ok=True)
    ledger=BASE/'load-ledger.jsonl';ledger_before=sha(ledger)
    for name in ('ANALYSIS.md','SUPPLEMENT.md','verdict.json','evidence-index.json'):
        read_bytes(REPORT/name)
    independent=read_json(REV/'independent-native-review.json');assert independent['report_verdict_audit']['whole_candidate_comparison_passed'] is False
    a,by_a,dup_a=load_arm(1);b,by_b,dup_b=load_arm(4)
    assert (len(a),len(b))==(1279,1346)
    ta,pa,sa=cohort(a,by_b,math.ceil(len(a)*.01));tb,pb,sb=cohort(b,by_a,math.ceil(len(b)*.01))
    ids_a,ids_b=set(by_a),set(by_b);common=sorted(ids_a&ids_b,key=lambda key:by_a[key]['start_ordinal'])
    pairs=[pair_row(by_a[key],by_b[key]) for key in common]
    assert all(row['input_text_sha_equal'] and row['output_work_equal'] for row in pairs)
    groups=collections.defaultdict(list)
    for row in pairs:
        dimensions={'ALL':'ALL','cohort':row['cohort'],
                    'node_transition':row['source_backend_id']+'->'+row['target_backend_id'],
                    'input_length':bucket(row['source_input_native_sequence_tokens'],[16,24,32,128]),
                    'output_work':bucket(row['source_output_Mock_work_units'],[32,48,64,80]),
                    'a01_ordinal_quartile':str(row['source_ordinal_quartile'])}
        dimensions['joint_cohort_node_length_work']='|'.join(dimensions[k] for k in ('cohort','node_transition','input_length','output_work'))
        for dimension,value in dimensions.items():groups[dimension,value].append(row)
    group_rows=[]
    for (dimension,value),rows in sorted(groups.items()):
        summary=paired_summary(rows)
        flat={'dimension':dimension,'stratum':value,'N':len(rows)}
        for key,value_ in summary.items():
            if isinstance(value_,dict):flat.update({key+'_'+stat:value for stat,value in value_.items()})
        group_rows.append(flat)
    set_a={r['input_id'] for r in ta};set_b={r['input_id'] for r in tb}
    result={'schema':'B24_offline_bidirectional_tail_cohort_audit_v1','scope':'diagnostic_only_no_original_gate_or_denominator_change',
            'source_denominators':{'a01':1279,'a04':1346},'duplicates':{'a01':dup_a,'a04':dup_b},
            'a01_worst13_to_a04':sa,'a04_worst14_to_a01':sb,
            'tail_cohort_intersection':{'count':len(set_a&set_b),'input_ids':sorted(set_a&set_b),
                                        'a01_tail_not_a04_tail':sorted(set_a-set_b),'a04_tail_not_a01_tail':sorted(set_b-set_a)},
            'all_input_join':{'common_unique_inputs':len(common),'only_a01':sorted(ids_a-ids_b),'only_a04':sorted(ids_b-ids_a),
                             'common_fraction_a01':len(common)/len(a),'common_fraction_a04':len(common)/len(b)},
            'all_common_input_pairs':paired_summary(pairs),'validation':validation_fixture(),
            'original_verdict_unchanged':read_json(REPORT/'verdict.json')['recommendation'],
            'limitations':['Tail membership selected after observing each arm; diagnostic only.',
                          'Different dispatch and closed-loop occupancy remain confounded; paired input is not causal control.',
                          'Native input/output token counts are AIPerf metric units; Mock output work units are separate.',
                          'First-content timing is directly reported for the same request, not a difference of aggregate P99s.',
                          'Internal client waiting and precise complete remote lifetime remain UNKNOWN.',
                          'S1 and decode guard effects are not separated by this experiment.'],
            'prompt_bodies_loaded':False,'source_files_relative_to_experiment_root_sha256':SOURCES,
            'ledger_sha256_before':ledger_before,'new_load_seconds':0,'source_or_runner_changes':False}
    write_csv('a01-worst13-to-a04.csv',pa);write_csv('a04-worst14-to-a01.csv',pb)
    write_csv('all-common-input-pairs.csv',pairs);write_csv('common-input-strata.csv',group_rows)
    missing=[{'direction':'a01->a04','input_id':key} for key in sorted(ids_a-ids_b)]+[{'direction':'a04->a01','input_id':key} for key in sorted(ids_b-ids_a)]
    write_csv('missing-counterparts.csv',missing)
    assert sha(ledger)==ledger_before
    with (OUT/'audit.json').open('x',encoding='utf-8') as handle:json.dump(result,handle,ensure_ascii=True,indent=2);handle.write('\n')
    text=['# B24 双向尾样本与共同输入审计','',
          f'仅离线诊断。原始分母 A01=1279、A04=1346，原裁决保持 B24；未发压。共同固定输入 {len(common)}，重复输入 ID：A01 {len(dup_a["duplicate_input_ids"])}、A04 {len(dup_b["duplicate_input_ids"])}。','',
          '|方向|尾样本/原分母|另一臂唯一匹配|源节点|另一臂节点|源 TTFT均值 ms|另一臂 TTFT均值 ms（仅匹配）|','|---|---|---:|---|---|---:|---:|']
    for label,s in [('A01最慢13→A04',sa),('A04最慢14→A01',sb)]:
        text.append(f'|{label}|{s["tail_N"]}/{s["source_N"]}|{s["matched_N"]}|{s["source_node_counts"]}|{s["counterpart_node_counts"]}|{s["source_TTFT_ms"]["mean"]:.6f}|{s["counterpart_TTFT_ms_matched_only"]["mean"]}|')
    text+=['',f'两臂各自尾样本固定输入交集 {len(set_a&set_b)}；该交集不代表全部请求分布。',
           f'A01→A04缺失：{sa["missing_input_ids"]}；A04→A01缺失：{sb["missing_input_ids"]}。',
           f'全体共同输入配对 A04−A01 TTFT 均值 {result["all_common_input_pairs"]["target_minus_source_ttft_ms"]["mean"]:.6f} ms；这是同输入观察差，不能隔离节点、占用、闭环时序的因果贡献。','',
           '固定 input_id 使用原生 metadata.conversation_id 并核 label_id；不使用响应 ID 或动态请求 ID 作为跨臂输入身份。CSV 逐条保留两臂节点、TTFT、直接后端 queue/prefill/首正文、选点→首正文、输入长度、输出 Mock 工作量与实际开始 ordinal。',
           '完整共同输入分层含 NEW/REPEAT、节点转移、固定长度桶、输出工作量桶、A01 开始 ordinal 四分位及联合层。缺失填空，重复不合并，未覆盖输入单列。','',
           '原验收仍使用1279/1346全部请求；共同前缀和尾组仅作诊断，不替换分母、不改阈值、不挽救9.0187%>5%的基线噪声失败。阶段为同请求直接边界，不相减总体P99。主机可用内存不等于归属RSS；精确远端生命周期/客户端内部等待未知；S1与guard未分离。',
           '来源相对路径与SHA见 audit.json；窄验证涵盖重复ID拒绝、缺失保留、TTFT排序与插值分位数。未读取工作负载或SSE正文。','']
    with (OUT/'AUDIT.md').open('x',encoding='utf-8') as handle:handle.write('\n'.join(text))
    print(json.dumps({'a01_tail':sa,'a04_tail':sb,'common_N':len(common),'tail_intersection':len(set_a&set_b),'ledger_unchanged':True},ensure_ascii=True))


if __name__=='__main__':main()
