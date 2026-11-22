"""Narrow independent arithmetic/source review; no native load, fixtures or inventory."""
from collections import Counter
import csv
from datetime import datetime,timezone,timedelta
import gzip
import hashlib
import json
import math
from pathlib import Path
import statistics
import aiperf.common.logging as native_logging

BASE=Path(__file__).resolve().parent
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def read(p):return json.loads(Path(p).read_text('utf-8'))
def linear99(xs):
    values=sorted(xs);index=(len(values)-1)*99/100;lo=int(index);weight=index-lo
    return values[lo] if not weight else values[lo]*(1-weight)+values[lo+1]*weight
def wall(s):
    value=datetime.strptime(s,'%Y-%m-%d %H:%M:%S.%f').replace(tzinfo=timezone(timedelta(hours=8)))
    delta=value-datetime(1970,1,1,tzinfo=timezone.utc)
    return (delta.days*86400+delta.seconds)*10**9+value.microsecond*1000


def main():
    source=BASE/'source-counter-sampling-audit-v1.json';report=read(source)
    assert sha(source)=='52e1fb945572ca8b921e251775b84b0b5dc902b9a992e51d915338366d062861'
    freeze=read(BASE/'source-counter-sampling-audit-v1-freeze.json')
    assert sha(BASE/'source-counter-sampling-audit-v1.md')==freeze['md_sha256']
    assert sha(BASE/'source-counter-sampling-audit-v1.py')==freeze['source_sha256']
    for name,digest in report['source_sha256'].items():assert sha(Path(name))==digest
    provenance=read(BASE/'r004-mock-feasibility-audit.json')['provenance']
    assert sha(Path(provenance['source']))=='249dee8be2ee35164b4bfc9c1d87998e48dff118de201095ffa28a7a2411ddaa'
    assert sha(Path(provenance['binary']))=='9ae942ffad5c35d32fde7824b6c379d620fa81cbf55a8da7135c5845134ce1b7'
    assert sha(Path(provenance['source_manifest']))==provenance['source_manifest_sha256']
    assert sha(Path(provenance['release_manifest']))==provenance['release_manifest_sha256']
    text=Path(provenance['source']).read_text('utf-8')
    for literal in ('inflight := e.inflight.Add(1)','defer e.inflight.Add(-1)','inflight := e.inflight.Load()',
                    'e.rejected.Add(1)','e.failed.Add(1)','e.completed.Add(1)','stage.Status = "cancelled_or_incomplete"'):
        assert literal in text
    assert sha(Path(native_logging.__file__))==freeze['native_file_formatter_source_sha256']
    assert '%(asctime)s.%(msecs)03d - %(name)s - %(levelname)s - %(message)s' in Path(native_logging.__file__).read_text('utf-8')
    ledger=sha(BASE/'load-ledger.jsonl');sampling=[];projection=[];decomposition=[]
    for arm in report['arms']:
        batch=BASE/arm['root']/f"batches/c{arm['C']:03d}-{arm['role']}"
        resources=[json.loads(line) for line in (batch/'resources.jsonl').read_text('utf-8').splitlines()]
        taps=list((batch/'artifacts/native-phase-log-v1').glob('*.jsonl'));assert len(taps)==1
        events=[json.loads(line) for line in taps[0].read_text('utf-8').splitlines()]
        lines=(batch/'artifacts/logs/aiperf.log').read_text('utf-8').splitlines();times={}
        for event in events:
            matches=[line for line in lines if line.endswith(' - PhaseRunner - NOTICE - '+event['msg'])]
            assert len(matches)==1;times[event['event']]=wall(matches[0][:23])
        assert times==arm['phase_local_log_created_wall_ns_under_UTC8_assumption']
        valid=[];invalid=[]
        for i,row in enumerate(resources):
            a,z=row.get('mock_poll_begin_unix_ns'),row.get('mock_poll_end_unix_ns')
            values=[row.get(k) for k in ('mock_running','mock_completed_total','mock_failed_total','mock_rejected_total')]
            if row.get('mock_poll_http_status')==200 and type(a) is int and type(z) is int and a<=z and all(type(x) in (int,float) and math.isfinite(x) and x>=0 for x in values):
                valid.append((i,a,z,values))
            else:invalid.append(i)
        assert len(valid)==arm['valid_counter_poll_samples'] and invalid==arm['invalid_or_missing_sample_indices']
        selected=[r for r in valid if times['started']<=r[1] and r[2]<=times['sending_complete']]
        observed=arm['send60_phase'];gauges=[r[3][0] for r in selected]
        distribution={str(k):v for k,v in Counter(gauges).items()}
        assert len(selected)==observed['fully_enclosed_polls'] and distribution==observed['wholeI_sample_distribution']
        assert math.isclose(statistics.fmean(gauges),observed['wholeI_point_sample_summary']['arithmetic_sample_mean'],abs_tol=1e-12)
        mids=[(r[1]+r[2])//2 for r in selected];gaps=[(b-a)/1e9 for a,b in zip(mids,mids[1:])]
        assert min(gaps)==observed['midpoint_gap_seconds']['min'] and max(gaps)==observed['midpoint_gap_seconds']['max']
        assert sorted(gaps)[len(gaps)//2]==observed['midpoint_gap_seconds']['median']
        last=valid[-1][3];generated=read(batch/'matrix-integrity-verification.json')['strict_result']['counts']['backend_generation_diagnostic_requests']
        assert last==[0.0,float(generated+4),0.0,0.0]
        sampling.append({'root':arm['root'],'C':arm['C'],'role':arm['role'],'selected_polls':len(selected),
            'wholeI_sample_mean':statistics.fmean(gauges),'gap_min_seconds':min(gaps),'gap_max_seconds':max(gaps),
            'author_upper_middle_gap_median_seconds':observed['midpoint_gap_seconds']['median'],
            'conventional_gap_median_seconds':statistics.median(gaps),'continuous_time_mean_and_exact_arrival_rate':None})
    for expected in report['fixed_NEW_conditional_projections']:
        root=BASE/expected['root'];C=expected['C'];labels=[json.loads(line) for line in (root/f'data/c{C:03d}/labels.jsonl').read_text('utf-8').splitlines()]
        arm_values={};native={}
        for role in ('direct','gateway'):
            batch=root/f'batches/c{C:03d}-{role}';gate=read(batch/'matrix-integrity-verification.json');values={}
            with gzip.open(batch/'artifacts/profile_export.jsonl.gz','rt',encoding='utf-8') as stream:
                for line in stream:
                    row=json.loads(line);meta=row['metadata'];ordinal=meta['session_num']
                    assert type(ordinal) is int and ordinal not in values and 0<=ordinal<gate['issued_count']
                    assert meta['conversation_id']==labels[ordinal]['session_id'] and meta['was_cancelled'] is False
                    metric=row['metrics']['time_to_first_token'];assert metric['unit']=='ms'
                    value=metric['value'];assert type(value) in (int,float) and math.isfinite(value) and value>=0
                    values[ordinal]=value
            assert set(values)==set(range(gate['issued_count']))
            native[role]=read(batch/'artifacts/profile_export_aiperf.json')['time_to_first_token']['p99']
            assert abs(linear99(list(values.values()))-native[role])<1e-6
            arm_values[role]=values
        projected=linear99([value if labels[i]['cohort']=='NEW' else 0.0 for i,value in arm_values['gateway'].items()])
        assert abs(projected-expected['fixed_NEW_actual_TTFT_REPEATS_instant0_conditional_ALL_P99_ms'])<1e-6
        assert abs(native['direct']/2-expected['same_pair_direct_half_target_ms'])<1e-6
        projection.append({'C':C,'conditional_fixed_NEW_ALL_P99_ms':projected,'same_pair_direct_half_ms':native['direct']/2,
            'native_linear_P99_reproduced_both_arms':True,'universal_policy_impossibility':False})
        with (root/f'report-c{C:03d}/O-requests.csv').open(encoding='utf-8-sig',newline='') as stream:csvrows=list(csv.DictReader(stream))
        assert len(csvrows)==len(arm_values['gateway'])
        groups={path:[row for row in csvrows if row['path']==path] for path in ('MISS','L3')}
        assert sum(map(len,groups.values()))==len(csvrows)
        tpot={path:[float(row['tpot_ms_per_Mock_unit']) for row in entries] for path,entries in groups.items()}
        assert all(math.isfinite(x) and x>=0 for values in tpot.values() for x in values)
        assert all(row['content_events']=='1' and int(row['last_content_perf_ns'])>0 and float(row['tpot_ms_per_Mock_unit'])==0 for row in groups['L3'])
        miss_mean=statistics.fmean(tpot['MISS']);all_mean=statistics.fmean(tpot['MISS']+tpot['L3'])
        weighted=(sum(tpot['MISS'])+sum(tpot['L3']))/len(csvrows)
        actual=read(root/f'report-c{C:03d}/pair-summary.json')['comparisons']['whole_TPOT_mean']['O']
        assert math.isclose(all_mean,weighted,abs_tol=1e-11) and math.isclose(all_mean,actual,abs_tol=1e-11)
        decomposition.append({'C':C,'all_requests':len(csvrows),'MISS_requests':len(tpot['MISS']),'L3_requests':len(tpot['L3']),
            'MISS_request_mean_ms_per_Mock_unit':miss_mean,'L3_request_mean_ms_per_Mock_unit':statistics.fmean(tpot['L3']),
            'weighted_ALL_mean_ms_per_Mock_unit':weighted,'reported_ALL_mean_ms_per_Mock_unit':actual,
            'zero_hit_rule':'Observed complete one-content replay with present last-content timing; missing timing never filled0.'})
    for name,digest in report['source_sha256'].items():assert sha(Path(name))==digest
    assert sha(BASE/'load-ledger.jsonl')==ledger
    result={'accepted':True,'scope':'independent_source_counter_point_sampling_and_conditional_projection_arithmetic_only',
        'reviewed_json_sha256':sha(source),'reviewed_md_sha256':sha(BASE/'source-counter-sampling-audit-v1.md'),
        'reviewed_script_sha256':freeze['source_sha256'],'review_script_sha256':sha(Path(__file__)),
        'Mock_source_sha256':provenance['source_sha256'],'Mock_binary_sha256':provenance['binary_sha256'],
        'source_binding_boundary':provenance['boundary'],'lifecycle_semantics_independently_checked':True,
        'sampling':sampling,'conditional_NEW_projections':projection,'exact_same_O_TPOT_decomposition':decomposition,
        'qualifications':['Gauge wholeI includesqueue/prefill/decode/finalization until deferred handler release. It is not active decode or maxInflight1024 saturation.',
            'Completed precedes release; pre-entry failed/rejected overlap/cancelled-without-terminal and separate atomic reads invalidate exact interval-arrival equations.',
            'Unique native formatter wall matches assume UTC+08, same host epoch/no clock jump; cross-process skew and wall-clock steps remain unmeasured.',
            'Source summary calls the upper middle value median for even sample counts; both that author statistic and conventional median are recorded. This does not affect native P99 or primary TPOT.',
            'Point sample arithmetic means are not time means; gaps leave wholeI peaks/continuity and exact arrival rate unknown.',
            'REPEAT zeroing holds measured NEW trajectories fixed; closed-loop refill can alter them. This is not a universal limit or official aggregation/acceptance.'],
        'original_files_and_ledger_unchanged':True,'new_native_fixture_inventory_or_load':False,'formal_or_performance_qualification':False}
    target=BASE/'independent-source-counter-projection-v1.json'
    with target.open('x',encoding='utf-8') as stream:json.dump(result,stream,ensure_ascii=False,indent=2);stream.write('\n')
    print(json.dumps({'accepted':True,'review_sha256':sha(target),'sampling_windows':len(sampling),'projection':projection,'TPOT':decomposition}))


if __name__=='__main__':main()
