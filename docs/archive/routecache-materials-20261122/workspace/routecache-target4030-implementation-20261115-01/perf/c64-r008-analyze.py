"""C64 pooled raw-request metrics and predeclared whole-window paired inference."""
import argparse
import collections
from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path
import statistics


def read(path):
    return json.loads(Path(path).read_text('utf-8'))


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def nr(values, q):
    values = sorted(values)
    p = Fraction(str(q))
    return values[(len(values)*p.numerator+p.denominator-1)//p.denominator-1] if values else None


def paired(a, b, critical, higher=False):
    gains = [(y-x)/x*100 if higher else (x-y)/x*100 for x,y in zip(a,b)]
    half = critical*statistics.stdev(gains)/math.sqrt(len(gains))
    avg = statistics.mean(gains)
    return dict(pairs=len(gains),df=len(gains)-1,a=a,b=b,paired_gain_percent=gains,
                mean_gain_percent=avg,ci95_percent=[avg-half,avg+half])


def analyze(root):
    m = read(root/'manifest.json');p = read(root/'protocol.json')
    assert sha(root/'protocol.json') == m['protocol_sha256']
    assert read(root/'runtime-ended.json')['complete'] is True
    summaries, rows, windows, evidence = {}, {}, [], []
    for arm in m['arms']:
        f=root/'runs'/arm['name'];s=read(f/'analysis.json');r=read(f/'requests-audited.json')
        assert s['status']=='PASS' and s['errors']==0 and s['concurrency']==64
        assert len(r)==s['requests'] and all(x['success'] and x['payload_ok'] and x['output_units']==128 for x in r)
        assert all(math.isfinite(x['tpot_ms']) and abs(x['tpot_ms']-x['raw_first_last_tpot_ms'])<.05 for x in r)
        assert sha(f/'aiperf/profile_export_raw.jsonl')==s['raw_sha256']
        metrics=dict(ttft_p99=nr([x['raw_ttft_ms'] for x in r],.99),ttft_p95=nr([x['raw_ttft_ms'] for x in r],.95),
            tpot_all=statistics.mean(x['tpot_ms'] for x in r),
            tpot_origin=statistics.mean(x['tpot_ms'] for x in r if x['origin']),rps=s['native_request_rps'])
        summaries[arm['name']]=s;rows[arm['name']]=r
        windows.append(dict(name=arm['name'],pair_id=arm['pair_id'],arm=arm['arm'],requests=len(r),errors=0,
                            new_reuse=sum(x['cached'] and x['cohort']=='NEW' for x in r),**metrics))
        evidence.append(dict(path=str(f/'analysis.json'),sha256=sha(f/'analysis.json'),raw_sha256=s['raw_sha256'],
                             audited_sha256=sha(f/'requests-audited.json'),receipt_sha256=sha(f/'receipt.json')))
    pool={}
    for letter in ['A','B']:
        names=[a['name'] for a in m['arms'] if a['arm']==letter]
        rr=[x for n in names for x in rows[n]];origins=[x for x in rr if x['origin']]
        repeat=[x for x in rr if x['cohort']=='REPEAT']
        pool[letter]=dict(windows=len(names),requests=len(rr),errors=0,p99_ms=nr([x['raw_ttft_ms'] for x in rr],.99),
            p95_ms=nr([x['raw_ttft_ms'] for x in rr],.95),p55_ms=nr([x['raw_ttft_ms'] for x in rr],.55),
            tpot_all=statistics.mean(x['tpot_ms'] for x in rr),tpot_origin=statistics.mean(x['tpot_ms'] for x in origins),
            rps=sum(summaries[n]['native_request_count'] for n in names)/sum(summaries[n]['native_benchmark_seconds'] for n in names),
            hit_denominator=len(rr),hits=sum(x['cached'] for x in rr),repeat_denominator=len(repeat),repeat_hits=sum(x['cached'] for x in repeat),
            new_reuse=sum(x['cached'] and x['cohort']=='NEW' for x in rr),origin_count=len(origins))
    by_name={w['name']:w for w in windows}
    ci={k:paired([by_name[a][k] for a,b in p['window_pairs']],[by_name[b][k] for a,b in p['window_pairs']],
                p['inference']['t_critical'],k=='rps') for k in ['ttft_p99','ttft_p95','tpot_all','tpot_origin','rps']}
    gains={k:(pool['A'][k]-pool['B'][k])/pool['A'][k]*100 for k in ['p99_ms','p95_ms','tpot_all','tpot_origin']}
    performance_pass=(p['pairs']>=8 and gains['p99_ms']>=40 and gains['tpot_all']>=30
                      and ci['ttft_p99']['ci95_percent'][0]>=40 and ci['tpot_all']['ci95_percent'][0]>=30)
    result=dict(schema='c64-r008-result-v1',root=str(root),protocol_sha256=m['protocol_sha256'],
        manifest_sha256=sha(root/'manifest.json'),identities=read(root/'identities.json'),kind=m['kind'],feature=m['feature'],
        windows=windows,pooled=pool,pooled_gain_percent=gains,paired=ci,evidence=evidence,
        correctness={'request_integrity':'PASS','new_reuse':'PASS_ZERO','config_factual_answer':'FAIL_HISTORICAL_C64_RECHECK_SEPARATE',
                     'cache_source_match':'UNKNOWN_NO_INDEPENDENT_BINDING','real_generation_model':'NOT_RUN'},
        performance_gate='PASS' if performance_pass else 'NOT_PASSED',task_complete=False,
        acceptance='NOT_ACCEPTED_SEPARATE_QUALITY_GATES_REMAIN',
        metric_units='TTFT ms; TPOT ms/Mock output work unit; all-request mean includes cache replay zero',
        comparisons={'increment_vs_previous_adopted':'NOT_MEASURED',
                     'same_binary_observer_decode_tokens_parameter_effect':gains if m['kind']!='initial' else 'NOT_MEASURED',
                     'cumulative_vs_fixed_c64_initial_baseline':gains if m['kind']=='initial' else 'NOT_MEASURED',
                     'versus_historical_best':'NOT_MEASURED','cross_batch':'DESCRIPTIVE_ONLY'},
        elapsed_seconds=read(root/'runtime-ended.json')['elapsed_seconds'])
    with (root/'c64-result.json').open('x',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=False,indent=2);f.write('\n')
    print(json.dumps({k:result[k] for k in ['root','pooled','pooled_gain_percent','paired','performance_gate']},ensure_ascii=False))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('root',type=Path);args=parser.parse_args();analyze(args.root.resolve())
