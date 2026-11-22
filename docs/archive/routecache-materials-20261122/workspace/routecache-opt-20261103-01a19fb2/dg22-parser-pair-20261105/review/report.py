"""Existing native O/P/P/O data only; full-cache arm formulas are reused.

No workload, cache, gateway, metric or ledger mutation is available here.
"""
from pathlib import Path
from collections import Counter
import argparse
import csv
import hashlib
import importlib.util
import json
import math
import sys

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
TASK=HERE.parent
BASE=TASK.parent
ORDER=('O','P','P','O')
PAIRS=((1,2),(4,3))


def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec)
    sys.modules[name]=m;spec.loader.exec_module(m);return m


def payload_sha(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()).hexdigest()


def finite(v):return type(v) in (float,int) and math.isfinite(v)


def binary_identity(core,plan,protocol,root,configuration):
    registered=plan.get('parser_gateway_binaries',{}).get(configuration,{})
    selected=protocol.get('candidate',{})
    if not registered.get('path') or not registered.get('sha256'):
        return {'passed':False,'reason':'Missing frozen parser_gateway_binaries O/P identity'}
    asset_path=core.choose(root/'c030/nt/asset-verification.json')
    life_path=core.choose(root/'c030/nt/lifecycle.jsonl')
    if not asset_path.exists() or not life_path.exists():return {'passed':False,'reason':'Missing actual gateway asset/lifecycle evidence'}
    asset=core.read(asset_path).get('assets',{}).get('gateway',{})
    prepared=[r for r in core.lines(life_path) if r.get('event')=='PROCESS_PREPARED' and r.get('name')=='gateway']
    expected=Path(registered['path']).resolve()
    passed=(selected.get('sha256')==registered['sha256'] and bool(selected.get('path')) and
            Path(selected['path']).resolve()==expected and asset.get('match') is True and
            asset.get('sha256')==asset.get('expected_sha256')==registered['sha256'] and
            bool(asset.get('path')) and Path(asset['path']).resolve()==expected and
            len(prepared)==1 and bool(prepared[0].get('argv')) and Path(prepared[0]['argv'][0]).resolve()==expected and
            core.digest(expected)==registered['sha256'])
    return {'passed':passed,'configuration':configuration,'registered':registered,'actual_gateway_asset':asset,
            'actual_gateway_prepare_events':prepared,'actual_selected_point_ID_scope':'unchanged native trace gate; missing selected point IDs remain null'}


def csv_write(path,rows,fields=None):
    fields=fields or list(dict.fromkeys(k for row in rows for k in row)) or ['empty']
    with path.open('w',encoding='utf-8-sig',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=fields);writer.writeheader();writer.writerows(rows)


def joined_request_rows(core,adapter,out,arm,campaign,index,inputs):
    with (out/'requests.csv').open(encoding='utf-8-sig',newline='') as stream:rows=list(csv.DictReader(stream))
    batch=Path(arm['batch'])
    trace={}
    for r in core.lines(batch/'artifacts/profile_export.jsonl'):
        meta=r.get('metadata') or {}
        if meta.get('benchmark_phase','profiling')!='profiling':continue
        uid=meta.get('x_request_id')
        if not uid or uid in trace:raise ValueError('Missing/duplicate native client identity')
        trace[uid]=r
    provenance=list(core.lines(out/'HIT-provenance.jsonl.gz'))
    by_server={r['request_id']:r for r in provenance}
    if len(by_server)!=len(provenance):raise ValueError('Duplicate actual HIT proof')
    labels=set();result=[];joins=True
    for row in rows:
        label=row['label_id'];uid=row['client_uuid'];rid=row['response_request_id']
        if label in labels:raise ValueError('Duplicate issued fixed input identity')
        labels.add(label)
        if label not in inputs:raise ValueError('Issued input missing from frozen workload')
        record=trace.get(uid);value=adapter.verifier.native.native_value(record or {},'time_to_first_token')
        joins=joins and record is not None and (record.get('metadata') or {}).get('conversation_id')==label and finite(value)
        proof=by_server.get(rid)
        if row['cache_status']=='HIT' and proof is None:raise ValueError('Actual HIT missing its proof row')
        result.append({**row,'arm':index,'parser_configuration':ORDER[index-1],
                       'frozen_payload_sha256':payload_sha(inputs[label]),'native_TTFT_ms':value,
                       'first_body_TTFT_ms':float(row['ttft_ms']),
                       'delivery_TPOT_ms_per_Mock_unit':float(row['tpot_ms_per_Mock_unit']),
                       'provenance_verdict':proof.get('verdict') if proof else 'NOT_A_HIT',
                       'correct_HIT':bool(proof and proof.get('verdict')=='SAFE_REPLAY' and proof.get('Do_zero') is True),
                       'actual_Do_calls':proof.get('Do_calls') if proof else None})
    joins=joins and len(trace)==len(rows) and {r['client_uuid'] for r in rows}==set(trace)
    cost={r['request_id']:r for r in core.read(batch/'backend-cost-verification.json')['requests'] if not r.get('is_prime')}
    joins=joins and len(cost)==len(rows) and set(cost)=={r['response_request_id'] for r in rows}
    for row in result:row['actual_Do_calls']=cost.get(row['response_request_id'],{}).get('Do_calls')
    csv_write(out/'requests-with-native-and-proof.csv',result)
    known=sum(r['correct_HIT'] for r in result);hits=sum(r['cache_status']=='HIT' for r in result)
    arm['actual_correct_HIT']={'verified':known,'labelled_HIT':hits,'UNKNOWN_or_incorrect':hits-known,
                              'all_issued_denominator':arm['completion_counts']['issued'],
                              'rate_all_issued':known/arm['completion_counts']['issued'] if arm['completion_counts']['issued'] else 0,
                              'scope':'All actual HITs independently proved;169/297 controlled IDs are not this numerator.'}
    arm['acceptance_checks']['native_first_body_join_complete']=joins
    return result


def paired_common(output,arms,requests,distribution):
    summaries=[]
    for number,(oi,pi) in enumerate(PAIRS,1):
        if oi not in requests or pi not in requests:
            summaries.append({'pair':number,'O_arm':oi,'P_arm':pi,'status':'NOT_MEASURED'});continue
        old={r['label_id']:r for r in requests[oi]};new={r['label_id']:r for r in requests[pi]}
        common=[];excluded=[]
        for label in sorted(set(old)|set(new)):
            o,p=old.get(label),new.get(label)
            if o is None or p is None:
                excluded.append({'label_id':label,'reason':'issued_only_in_O' if p is None else 'issued_only_in_P',
                                 'O_response_request_id':o['response_request_id'] if o else '',
                                 'P_response_request_id':p['response_request_id'] if p else ''});continue
            fields=('text_sha256','cohort','frozen_payload_sha256')
            if any(o[k]!=p[k] for k in fields):
                excluded.append({'label_id':label,'reason':'same_ID_payload_or_cohort_mismatch',
                                 'O_response_request_id':o['response_request_id'],'P_response_request_id':p['response_request_id']});continue
            row={'label_id':label,'cohort':o['cohort'],'text_sha256':o['text_sha256'],
                 'frozen_payload_sha256':o['frozen_payload_sha256']}
            for prefix,source in (('O',o),('P',p)):
                for key in ('response_request_id','cache_status','layer','provenance_verdict','correct_HIT','actual_Do_calls',
                            'native_TTFT_ms','first_body_TTFT_ms','delivery_TPOT_ms_per_Mock_unit'):
                    row[prefix+'_'+key]=source[key]
            row['correct_HIT_delta']=int(p['correct_HIT'])-int(o['correct_HIT'])
            for key in ('native_TTFT_ms','first_body_TTFT_ms','delivery_TPOT_ms_per_Mock_unit'):
                row['P_minus_O_'+key]=p[key]-o[key] if finite(o[key]) and finite(p[key]) else None
            common.append(row)
        csv_write(output/f'pair-{number}-common-issued.csv',common)
        csv_write(output/f'pair-{number}-unmatched-issued.csv',excluded)
        summary={'pair':number,'O_arm':oi,'P_arm':pi,'O_full_issued':len(old),'P_full_issued':len(new),
                 'common_issued_identical_input_denominator':len(common),'unmatched_union_count':len(excluded),
                 'status':'DIAGNOSTIC_ONLY','matching':'fixed label_id + exact frozen payload SHA256 + text SHA256 + cohort; no UUID/request-ID/fuzzy matching',
                 'full_population_never_truncated':True,
                 'correct_HIT_transitions':dict(Counter(str(r['O_correct_HIT'])+'->'+str(r['P_correct_HIT']) for r in common)),
                 'net_correct_HIT_increase':sum(r['correct_HIT_delta'] for r in common),
                 'O_correct_HIT':sum(r['O_correct_HIT'] for r in common),'P_correct_HIT':sum(r['P_correct_HIT'] for r in common),
                 'paired_delta_distributions':{k:distribution([r['P_minus_O_'+k] for r in common]) for k in
                                               ('native_TTFT_ms','first_body_TTFT_ms','delivery_TPOT_ms_per_Mock_unit')},
                 'limitation':'Same issued input does not imply the same cache history/queue/guard state; this subset is not the formal all-request estimator.'}
        summaries.append(summary)
    return summaries


def generate(plan_path,output):
    plan_path=Path(plan_path).resolve();output=Path(output).resolve()
    if not output.is_relative_to(TASK) or output.exists():raise ValueError('Fresh output directory under the new pair task required')
    adapter=load('_parser_pair_existing_native_full_report',BASE/'dg22-cache-c30-followup-20261105/reporting/report.py')
    core=adapter.core;plan=core.read(plan_path)
    if tuple(plan.get('order',()))!=ORDER:raise ValueError('Only original/patched/patched/original is allowed')
    if plan.get('concurrency')!=30 or plan.get('workers')!=4 or plan.get('record_processors')!=2 or plan.get('issue_seconds')!=60:
        raise ValueError('Original native C30/w4/RP2/60s contract required')
    bindings=plan.get('files',{})
    frozen_issues=[str(p) for p,digest in bindings.items() if not Path(p).exists() or core.digest(Path(p))!=digest]
    if frozen_issues:raise ValueError('Frozen report/runtime input changed: '+repr(frozen_issues))
    campaign=Path(plan['campaign_root']);adapter.ACTIVE_PLAN=plan
    inputs={}
    datafile=core.choose(campaign/'data/requests.jsonl')
    for record in core.lines(datafile) if datafile.exists() else ():
        if record['session_id'] in inputs:raise ValueError('Duplicate fixed workload identity')
        inputs[record['session_id']]=record['payload']
    output.mkdir(parents=True);tables=core.previous.native_tables(output,campaign)
    arms=[];request_rows={};evidence=[]
    for index,configuration in enumerate(ORDER,1):
        # Explicit D selects DG22 + FULL cache in the retained implementation.
        # O/P labels are assigned only after that actual branch has completed.
        arm=core.report_arm(index,'D',plan,campaign,output,tables)
        if arm is None:
            evidence.append({'arm':index,'configuration':configuration,'status':'NOT_MEASURED_OR_NOT_CLOSED'});continue
        out=output/f'arm-{index:02d}';target=out/'HIT-provenance.jsonl.gz'
        if not target.exists():
            if arm['HIT_provenance']['HIT_count']!=0:raise ValueError('Nonempty HIT evidence cannot be fabricated')
            core.jsonl(target,[])
        actual=core.read(Path(arm['batch'])/'configuration-verification.json')
        cfg=actual.get('normalized_config',{});protocol=core.read(campaign/f'a{index:02d}/protocol.json')
        expected_normalized=plan.get('normalized_config_sha256_by_configuration',{}).get(configuration)
        full=(actual.get('passed') is True and cfg.get('cache',{}).get('enabled') is True and
              cfg.get('cache',{}).get('l3',{}).get('enabled') is True and cfg['cache']['l3'].get('mode')=='enforce' and
              cfg['cache']['l3'].get('score',{}).get('threshold')==.55 and cfg['cache']['l3']['score'].get('margin')==.05 and
              isinstance(expected_normalized,str) and actual.get('normalized_sha256')==expected_normalized and
              cfg.get('routing',{}).get('decode_guard',{}).get('enabled') is True and
              protocol.get('runtime_variant')=='DG22' and protocol.get('cache_enabled') is True and
              protocol.get('L3_enabled') is True and protocol.get('routing')=='dynamic')
        arm.update(configuration=configuration,parser_variant='original' if configuration=='O' else 'retained_patch',variant='DG22',cache_enabled=full)
        arm['acceptance_checks']['explicit_DG22_full_cache']=full
        arm['parser_binary_identity']=binary_identity(core,plan,protocol,campaign/f'a{index:02d}',configuration)
        arm['acceptance_checks']['parser_binary_identity_bound']=arm['parser_binary_identity']['passed']
        arm['acceptance_checks']['frozen_inputs_match']=bool(bindings) and not frozen_issues
        arm['acceptance_checks']['request_equal_TPOT_reconstructed']=arm['TPOT_partition_check'].get('passed') is True
        request_rows[index]=joined_request_rows(core,adapter,out,arm,campaign,index,inputs)
        arm['first_body_TTFT_ms']=tables.distribution([r['first_body_TTFT_ms'] for r in request_rows[index]])
        layers={r['layer'] for r in request_rows[index]}
        arm['cache_layer_groups']={layer:{'requests':len(part),
          'correct_HIT':sum(r['correct_HIT'] for r in part),
          'first_body_TTFT_ms':tables.distribution([r['first_body_TTFT_ms'] for r in part]),
          'delivery_TPOT_ms_per_Mock_unit':tables.distribution([r['delivery_TPOT_ms_per_Mock_unit'] for r in part])}
          for layer in sorted(layers) for part in [[r for r in request_rows[index] if r['layer']==layer]]}
        arm['metric_definitions']={'native_TTFT':'Original AIPerf time_to_first_token exported aggregate, unchanged.',
          'first_body_TTFT':'Raw first nonempty SSE delta/message content minus request start; derived nearest-rank quantiles.',
          'all_mean_TPOT':'Request-equal arithmetic mean of (last nonempty body-first nonempty body)/(completion Mock units-1). Complete one-body replay can be zero.',
          'not_equivalent':'last SSE/DONE/request_latency is not last body; Mock work units are not real model tokens.'}
        core.save(out/'summary.json',arm);arms.append(arm)
        batch=Path(arm['batch'])
        paths=[batch/'launch.json',batch/'window.json',Path(arm['source_native_json']),Path(arm['source_native_csv']),
               Path(arm['raw_requests']),Path(arm['raw_HTTP_trace']),Path(arm['request_csv']),Path(arm['verification']),
               batch/'backend-cost-verification.json',batch/'native/gateway.stdout.log',target,out/'requests-with-native-and-proof.csv']
        evidence.append({'arm':index,'configuration':configuration,'status':'CLOSED','files':[
            {'path':str(core.choose(p)),'sha256':core.digest(p),'bytes':core.choose(p).stat().st_size} for p in paths]})
    common=paired_common(output,{a['index']:a for a in arms},request_rows,tables.distribution)
    summary={'schema':'DG22_full_cache_original_retained_parser_patch_native_pair_v1','plan':str(plan_path),
             'plan_sha256':core.digest(plan_path),'campaign_root':str(campaign),'order':ORDER,'arms':arms,
             'common_issued_diagnostics':common,'full_request_population_preserved':True,
             'controlled_functional_result':'318/544 and169/297 are separate prior functionality evidence, never this performance denominator.',
             'new_business_requests':0,'data_mutation':False}
    core.save(output/'SUMMARY.json',summary);core.save(output/'evidence-index.json',evidence)
    evaluator=load('_parser_pair_independent_evaluator',HERE/'evaluate.py');verdict=evaluator.evaluate(summary)
    core.save(output/'verdict.json',verdict)
    keyrows=[]
    for a in arms:
        keyrows.append({'arm':a['index'],'configuration':a['configuration'],'issued':a['completion_counts']['issued'],
            'native_TTFT_P99_ms':a['native_TTFT_ms']['p99'],'first_body_TTFT_P99_ms':a['first_body_TTFT_ms']['p99'],
            'all_mean_TPOT_ms':a['groups']['ALL']['delivery_TPOT_ms_per_Mock_unit']['avg'],
            'correct_HIT':a['actual_correct_HIT']['verified'],'correct_HIT_rate':a['actual_correct_HIT']['rate_all_issued'],
            'HIT_UNKNOWN_or_incorrect':a['actual_correct_HIT']['UNKNOWN_or_incorrect'],
            'RPS':a['native_request_throughput']['avg'],'gateway_CPU_per_success':a['gateway_cpu_seconds_per_success'],
            'gateway_peak_RSS_bytes':a['gateway_peak_rss_bytes']})
    csv_write(output/'key-metrics.csv',keyrows)
    display=lambda v:'UNKNOWN' if v is None else f'{v:.6f}' if type(v) is float else str(v)
    markdown=['# 原解析／现有补丁 O/P/P/O 原生对照','',
      '仅复算本轮完整原生请求。全部配置为 DG22＋完整缓存；受控318/544恢复不作性能分母。','',
      '|臂|配置|issued|正确HIT|原生TTFT P99 ms|首正文P99 ms|全请求平均TPOT ms/Mock单位|RPS|',
      '|---|---|---:|---:|---:|---:|---:|---:|']
    for row in keyrows:
        markdown.append('|'+ '|'.join(display(row[k]) for k in ('arm','configuration','issued','correct_HIT',
          'native_TTFT_P99_ms','first_body_TTFT_P99_ms','all_mean_TPOT_ms','RPS'))+'|')
    markdown += ['',f"O基线原生P99波动：{display(verdict['original_P99_noise_fraction'])}（门≤0.05）。",
      '每对分别裁决；UNKNOWN、噪声或资源门失败均不能判收益通过。共同issued子集仅诊断，未截齐全请求。',
      '原生TTFT来自AIPerf原聚合；首正文从原始SSE非空content重算。完整单帧回放的交付TPOT可为0，不代表后端生成加速。',
      '[全部指标、分组与资源](SUMMARY.json) · [逐对裁决](verdict.json) · [原始证据、CLI、CSV、JSON](evidence-index.json) · [关键指标](key-metrics.csv)']
    (output/'REPORT.md').write_text('\n'.join(markdown)+'\n','utf-8')
    return summary,verdict


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--output-dir',type=Path,required=True);args=parser.parse_args()
    summary,verdict=generate(args.plan,args.output_dir)
    print(json.dumps({'reported_arms':len(summary['arms']),'new_business_requests':0,
                      'both_pairs_valid':verdict['both_pairs_valid'],'output':str(args.output_dir)}))


if __name__=='__main__':main()
