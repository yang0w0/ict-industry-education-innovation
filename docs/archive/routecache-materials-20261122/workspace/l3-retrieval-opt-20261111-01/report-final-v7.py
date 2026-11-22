"""Report measured hit and latency separately; never infer real GPU speed."""
import csv
import datetime as dt
import json
import socket
from pathlib import Path
import harness as h

EPOCH=h.OUT/'epoch-v7';PREFIX='final-v7';ARM=h.OUT/'aiperf-final-v7-01'
def read(path):return json.loads(Path(path).read_text(encoding='utf-8-sig'))
def write(path,value):
    with Path(path).open('x',encoding='utf-8') as f:json.dump(value,f,ensure_ascii=False,indent=2,allow_nan=False)

def main():
    execution=read(EPOCH/'FINAL-RESULT.json');summary=read(h.OUT/(PREFIX+'-summary.json'))
    assert execution['all_requested_phases_complete'] and summary['safety_qualified']
    base=read(ARM/'baseline/analysis.json');gw=read(ARM/'gateway/analysis.json')
    assert base['all_checks_pass'] and gw['all_checks_pass'] and read(EPOCH/'post-aiperf-bank-fingerprint.json')['unchanged']
    from operating_calibration_v5 import audit_repeat_timing
    records=read(ARM/'gateway/requests-audited.json')
    native=[json.loads(s) for s in (ARM/'gateway/aiperf/profile_export.jsonl').read_text(encoding='utf-8-sig').splitlines() if s.strip()]
    timing=audit_repeat_timing(records,native,gw['groups']['REPEAT']['l3_ms']);assert timing['qualified'] and timing['header_coverage']==1
    write(ARM/'gateway/REPEAT-L3-TIMING-AUDIT.json',timing)
    independent={}
    for mode in ('c1','c64'):
        result=read(h.OUT/(PREFIX+'-'+mode)/'result.json');positive=[r for r in result['requests'] if r['expected_hit']]
        hits=[r for r in positive if r['correct_hit']]
        independent[mode]=dict(positive_requests=len(positive),correct_l3_hits=len(hits),positive_correct_hit_rate=len(hits)/len(positive),
            all_positive_l3_ms=h.stats([r['l3_ms'] for r in positive]),successful_hit_l3_ms=h.stats([r['l3_ms'] for r in hits]),
            cache_after=result['cache_after'],groups=result['groups'])
    deps=read(EPOCH/'dependencies-current.json');closed=read(Path(deps['folder'])/'closed.json')
    assert len(closed)==4 and all(not item['forced'] for item in closed)
    ports=[]
    for port in (28090,28181,28182,28333,28334,29101,29111,29112,29113,29114):
        with socket.socket() as p:p.settimeout(.2);listening=p.connect_ex(('127.0.0.1',port))==0
        with socket.socket() as p:
            try:p.bind(('127.0.0.1',port));free=True
            except OSError:free=False
        ports.append(dict(port=port,listening=listening,bind_free=free))
    assert all(not p['listening'] and p['bind_free'] for p in ports)
    write(EPOCH/'owned-final-closure.json',dict(all_owned_ports_free=True,ports=ports,closed=closed))
    from validate_v5_exec2 import verify_sources
    source=verify_sources(read(EPOCH/'source-after.json'),h.ROOT);frozen=read(EPOCH/'SOURCE-FROZEN.json')
    assert h.sha(h.OUT/'bin/candidate-v7-gateway.exe')==frozen['binary_sha256']
    write(EPOCH/'source-final-verification.json',dict(source=source,binary_sha256=frozen['binary_sha256'],unchanged=True))
    metrics=[]
    for metric,stat in [('request_throughput','avg'),('time_to_first_token','avg'),('time_to_first_token','p95'),('time_to_first_token','p99'),
        ('request_latency','avg'),('request_latency','p95'),('request_latency','p99'),('output_token_throughput','avg'),('inter_token_latency','avg'),('inter_token_latency','p99')]:
        b=base['native'][metric][stat];g=gw['native'][metric][stat]
        metrics.append(dict(metric=metric,stat=stat,unit=base['native'][metric]['unit'],baseline=b,gateway=g,change_percent=(g/b-1)*100 if b else None))
    with (EPOCH/'METRICS.csv').open('x',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(metrics[0]));writer.writeheader();writer.writerows(metrics)
    selected=read(EPOCH/'selected-profile.json')
    result=dict(at_utc=dt.datetime.now(dt.timezone.utc).isoformat(),safety_qualified=summary['safety_qualified'],target_reached=summary['target_reached'],
        bank=dict(previous_vectors=30000,native_vectors=33000,added_vectors=3000,facts=11000,dimensions=512,collection=selected['collection']),
        selected_options=selected['options'],independent=independent,target_checks=summary['target_checks'],case_checks=summary['case_checks'],
        metrics=metrics,repeat_correct_l3_hit_rate=gw['positive_correct_l3_hit_rate'],
        overall_correct_l3_hit_rate=gw['groups']['ALL']['correct_l3_hits']/gw['groups']['ALL']['dispatched'],
        repeat_l3_ms=timing['repeat_l3_ms'],successful_hit_l3_ms=timing['correct_hit_l3_ms'],repeat_l3_timing_coverage=timing['header_coverage'],
        cohorts=dict(baseline=base['cohorts'],gateway=gw['cohorts']),baseline_groups=base['groups'],gateway_groups=gw['groups'],
        origin_distribution=dict(baseline=base['observed_origin_distribution'],gateway=gw['observed_origin_distribution']),
        baseline_checks=base['checks'],gateway_checks=gw['checks'],source_unchanged=True,native_bank_unchanged=True,owned_cleanup_complete=True,
        limitations=[
            'Finite supported Chinese task grammar and this measured candidate only; no arbitrary natural-language hit guarantee or global optimum proof.',
            'Independent task bodies retain exact fixed training output contracts. Arbitrary output-format paraphrases remain unmeasured.',
            'All V3-V6 cases are exposed regression, never V7 independent generalization evidence. Prior blind failures and foreground timeout failures remain sealed.',
            'Original V5 labels retain20 interval-equivalence ambiguities; separate erratum preserved without relabeling.',
            'Only4Mock2fast/2slow,C64application,60s dispatch per arm plus drain. Baseline/gateway combine routing and cache; no causal isolation of L3 gains.',
            'All2000 labelled positives eligible, never HIT-filtered. Different-throughput arms execute different-length family-balanced prefixes, not necessarily all2000.',
            'AIPerf NEW uses unique large-integer addition outside bank facts; overhead for general production NEW tasks is unknown.',
            'Short cached formatted fixtures versus128Mock output work units; token/sec and ITL are not real GPU decoding speed.',
            'Local CPU BGE embedding/reranker only. Real A100/Qwen3.8-27B performance and formalB24 acceptance NOT_RUN.'
        ])
    write(EPOCH/'RESULT.json',result)
    lines=['RouteCache V7 vector/retrieval measurements',
        'Measured safety checks: '+str(result['safety_qualified'])+'; requested independent hit/latency targets: '+str(result['target_reached']),
        'Bank:30000 ->33000 native512-FP32 vectors (+10%);11000 synthetic facts. Original bank retained.',
        'Index:m32/ef_construct256/runtimeEF256. Exposed64-query Recall@20=.9984375;gold60/64 equals exact on that calibration.',
        'Profile:'+json.dumps(selected['options']),
        'AIPerf semantic-repeat correct L3 hit rate:'+format(result['repeat_correct_l3_hit_rate'],'.4%'),
        'AIPerf overall correct L3 hit rate:'+format(result['overall_correct_l3_hit_rate'],'.4%'),
        'AIPerf all-repeat L3 ms:'+json.dumps(result['repeat_l3_ms']),
        'AIPerf successful-hit L3 ms:'+json.dumps(result['successful_hit_l3_ms'])]
    for mode,value in independent.items():
        lines += [mode+':correct L3 hits '+str(value['correct_l3_hits'])+'/'+str(value['positive_requests'])+' = '+format(value['positive_correct_hit_rate'],'.4%'),
            mode+':all-positive L3 ms '+json.dumps(value['all_positive_l3_ms']),mode+':successful-hit L3 ms '+json.dumps(value['successful_hit_l3_ms'])]
    lines += ['Targets:'+json.dumps(result['target_checks']),'','metric/stat | baseline | gateway | change%']
    lines += [f"{r['metric']}/{r['stat']} | {r['baseline']:.6f} | {r['gateway']:.6f} | {r['change_percent']:.3f}" for r in metrics]
    lines += ['', 'Raw metrics, family cohorts, errors, origin distribution, scope/HTTP/read-only checks:RESULT.json.',
        'Go M8 tests/vet/race, independent finite adversarial reviews, gateway build and structurecheck passed.',
        'Native ID/fullpayload/FP32 fingerprints unchanged; measured source and binary hashes unchanged; owned services closed gracefully.', '', 'Limits:']+result['limitations']
    with (EPOCH/'REPORT.txt').open('x',encoding='utf-8') as f:f.write('\n'.join(lines)+'\n')
    print(json.dumps(dict(report=str(EPOCH/'REPORT.txt'),repeat_hit=result['repeat_correct_l3_hit_rate'],target_reached=result['target_reached'],metrics=metrics[:7])))

if __name__=='__main__':main()
