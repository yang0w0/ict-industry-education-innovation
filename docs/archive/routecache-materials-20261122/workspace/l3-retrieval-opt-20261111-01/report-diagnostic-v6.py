"""Report completed diagnostic measurements without promoting failed qualification."""
import csv
import datetime as dt
import importlib.util
import json
import socket
from pathlib import Path
import harness as h

EPOCH=h.OUT/'epoch-v6-diagnostic'
PREFIX='final-v6-diagnostic'
ARM=h.OUT/'aiperf-final-v6-diagnostic-ports2'
def read(path):return json.loads(Path(path).read_text(encoding='utf-8-sig'))
def main():
    result=read(EPOCH/'FINAL-RESULT.json');summary=read(h.OUT/(PREFIX+'-summary.json'))
    assert result['all_requested_phases_complete'] and result['diagnostic_only'] and not result['qualification_pass']
    assert summary['hard_safety_pass'] and not summary['qualification_pass']
    base=read(ARM/'baseline/analysis.json');gw=read(ARM/'gateway/analysis.json')
    assert base['all_checks_pass'] and gw['all_checks_pass']
    assert read(EPOCH/'post-aiperf-bank-fingerprint.json')['unchanged']
    import operating_calibration_v5 as calibration
    records=read(ARM/'gateway/requests-audited.json')
    native=[json.loads(line) for line in (ARM/'gateway/aiperf/profile_export.jsonl').read_text(encoding='utf-8-sig').splitlines() if line.strip()]
    timing=calibration.audit_repeat_timing(records,native,gw['groups']['REPEAT']['l3_ms'])
    assert timing['qualified'] and timing['header_coverage']==1
    h.save(ARM/'gateway/REPEAT-L3-TIMING-AUDIT.json',timing)
    deps=read(EPOCH/'dependencies-current.json');folder=Path(deps['folder']);closed=read(folder/'closed.json')
    assert len(closed)==4 and all(not value['forced'] for value in closed)
    ports=[]
    for port in (28090,28181,28182,28333,28334,29101,29111,29112,29113,29114):
        with socket.socket() as probe:
            probe.settimeout(.2);listening=probe.connect_ex(('127.0.0.1',port))==0
        with socket.socket() as probe:
            try:probe.bind(('127.0.0.1',port));free=True
            except OSError:free=False
        ports.append(dict(port=port,listening=listening,bind_free=free))
    assert all(not value['listening'] and value['bind_free'] for value in ports)
    h.save(EPOCH/'owned-final-closure.json',dict(all_owned_ports_free=True,ports=ports,closed=closed))
    spec=importlib.util.spec_from_file_location('final_diagnostic_verification',h.OUT/'validate_diagnostic_v6.py')
    validator=importlib.util.module_from_spec(spec);spec.loader.exec_module(validator)
    source=validator.verify_sources(read(h.OUT/'epoch-v6/source-after.json'),h.ROOT)
    frozen=read(h.OUT/'epoch-v6/SOURCE-FROZEN.json')
    assert h.sha(h.OUT/'bin/candidate-v6-gateway.exe')==frozen['binary_sha256']
    h.save(EPOCH/'source-final-verification.json',dict(source=source,binary_sha256=frozen['binary_sha256'],unchanged=True))
    rows=[]
    for metric,stat in [('request_throughput','avg'),('time_to_first_token','avg'),('time_to_first_token','p95'),
        ('time_to_first_token','p99'),('request_latency','avg'),('request_latency','p95'),('request_latency','p99'),
        ('output_token_throughput','avg'),('inter_token_latency','avg'),('inter_token_latency','p99')]:
        b=base['native'][metric][stat];g=gw['native'][metric][stat]
        rows.append(dict(metric=metric,stat=stat,unit=base['native'][metric]['unit'],baseline=b,gateway=g,
            change_percent=(g/b-1)*100 if b else None))
    with (EPOCH/'METRICS.csv').open('x',encoding='utf-8-sig',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    selected=read(EPOCH/'selected-profile.json');status=read(EPOCH/'QUALIFICATION-STATUS.json')
    assert status['status']=='NOT_QUALIFIED' and not status['qualification_pass']
    comparison=dict(at_utc=dt.datetime.now(dt.timezone.utc).isoformat(),diagnostic_only=True,qualification_pass=False,
        hard_safety_pass=True,known_qualification_status='NOT_QUALIFIED',
        bank=dict(previous_vectors=30000,native_vectors=33000,added_vectors=3000,facts=11000,dimensions=512),
        selected_options=selected['options'],metrics=rows,independent_groups=summary['independent_case_groups'],
        observed_target_checks=summary['observed_target_checks'],current_case_availability=summary['current_case_availability'],
        repeat_correct_l3_hit_rate=gw['positive_correct_l3_hit_rate'],
        overall_correct_l3_hit_rate=gw['groups']['ALL']['correct_l3_hits']/gw['groups']['ALL']['dispatched'],
        repeat_l3_ms=timing['repeat_l3_ms'],repeat_l3_timing_coverage=timing['header_coverage'],
        successful_hit_l3_ms=timing['correct_hit_l3_ms'],
        cohorts=dict(baseline=base['cohorts'],gateway=gw['cohorts']),
        baseline_groups=base['groups'],gateway_groups=gw['groups'],
        origin_distribution=dict(baseline=base['observed_origin_distribution'],gateway=gw['observed_origin_distribution']),
        baseline_checks=base['checks'],gateway_checks=gw['checks'],source_unchanged=True,native_bank_unchanged=True,owned_cleanup_complete=True,
        limitations=['DIAGNOSTIC ONLY. Known strict C1 qualification failed with1 foreground timeout warm-on and3 warm-off; no cache wrong answer or HTTP error in either24400-case run.',
            'A separate observer-enabled24400-case diagnostic had0 timeouts. It did not establish a cause or fix, and did not turn failed qualification into PASS.',
            'Finite grammar/adversarial review does not guarantee arbitrary natural-language equivalence or future hit rate. This is a tested candidate, not a global optimum.',
            'Independent positive questions use new task bodies with the exact fixed training output contract; arbitrary new formatting language is unmeasured.',
            'The original exposed V5 dataset has20 interval-equivalence ambiguities (current answer unknown11/valid9); all24400 declared labels were retained, with separate erratum.',
            'AIPerf C64 application concurrency,60s dispatch per arm plus drain,2fast/2slow fresh Mock nodes; baseline/gateway compare routing and cache together.',
            'Prepared2000-positive pool is not HIT-filtered. Different-throughput arms execute different-length family-balanced prefixes; not all2000 necessarily execute in60s.',
            'AIPerf NEW is unique large-integer addition outside bank inputs; general production-new workload overhead is unknown.',
            'Cached seed replies are short formatted fixtures; origin Mock uses128 output work units. Mixed token/sec and ITL do not measure real GPU decoding.',
            'This independent V6 run produced0 positive L3 hits; all-repeat low L3 times are early rejections. They are not successful search latency; adaptive routing, not L3 reuse, supplied the observed end-to-end gains.',
            'Local CPU BGE embedding/reranker and Mock origins only. Real A100/Qwen3.8-27B performance and formal B24 acceptance are NOT_RUN.'])
    h.save(EPOCH/'RESULT.json',comparison)
    lines=['RouteCache vector/retrieval diagnostic results',
        'Qualification: NOT_QUALIFIED. Known foreground dependency timeouts remain unresolved; no acceptance or guarantee.',
        'Bank:30000 ->33000 distinct native512-FP32 vectors (+10%);11000 synthetic facts; original bank retained.',
        'Index:m32/ef_construct256/runtimeEF256. Exposed64-query Recall@20=.9984375;gold60/64 equals exact search on that calibration.',
        'Selected runtime: '+json.dumps(selected['options'],ensure_ascii=True),
        'AIPerf correct semantic-repeat L3 hit rate: '+format(comparison['repeat_correct_l3_hit_rate'],'.4%'),
        'AIPerf correct overall L3 hit rate: '+format(comparison['overall_correct_l3_hit_rate'],'.4%'),
        'All-repeat L3 timing(ms): '+json.dumps(comparison['repeat_l3_ms']),
        'Successful-hit L3 timing(ms): '+json.dumps(comparison['successful_hit_l3_ms']),
        'Observed independent targets: '+json.dumps(comparison['observed_target_checks']),
        'Current case availability: '+json.dumps(comparison['current_case_availability']),
        '', 'metric/stat | baseline | gateway | change%']
    lines += [f"{row['metric']}/{row['stat']} | {row['baseline']:.6f} | {row['gateway']:.6f} | {row['change_percent']:.3f}" for row in rows]
    lines += ['', 'Independent C1/C64/fence/revision groups, cohorts and origin split: RESULT.json.',
        'V6 full M8 tests/vet/race, independent safety review, gateway build and structurecheck passed.',
        'Native ID/fullpayload/FP32 fingerprints match before/after validation and after AIPerf; all measured source/binary hashes unchanged.',
        'All owned services closed gracefully and all owned ports free.', '', 'Limitations:']+comparison['limitations']
    with (EPOCH/'REPORT.txt').open('x',encoding='utf-8') as stream:stream.write('\n'.join(lines)+'\n')
    print(json.dumps(dict(report=str(EPOCH/'REPORT.txt'),repeat_hit=comparison['repeat_correct_l3_hit_rate'],qualification_pass=False,metrics=rows[:7])))

if __name__=='__main__':main()
