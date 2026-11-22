"""Build a compact factual report from completed V6 measurements."""
import csv
import datetime as dt
import json
import socket
from pathlib import Path
import importlib.util
import harness as h

def read(name):return json.loads((h.OUT/name).read_text(encoding='utf-8-sig'))
def main():
    result=read('epoch-v6/FINAL-RESULT.json');assert result['all_requested_phases_complete']
    summary=read('final-v6-summary.json');base=read('aiperf-final-v6-01/baseline/analysis.json');gw=read('aiperf-final-v6-01/gateway/analysis.json')
    assert summary['safety_qualified'] and base['all_checks_pass'] and gw['all_checks_pass']
    assert read('epoch-v6/post-aiperf-bank-fingerprint.json')['unchanged']
    import operating_calibration_v5 as calibration
    records=read('aiperf-final-v6-01/gateway/requests-audited.json')
    native=[json.loads(line) for line in (h.OUT/'aiperf-final-v6-01/gateway/aiperf/profile_export.jsonl').read_text(encoding='utf-8-sig').splitlines() if line.strip()]
    timing=calibration.audit_repeat_timing(records,native,gw['groups']['REPEAT']['l3_ms'])
    assert timing['qualified'] and timing['header_coverage']==1
    h.save(h.OUT/'aiperf-final-v6-01/gateway/REPEAT-L3-TIMING-AUDIT.json',timing)
    deps=read('epoch-v6/dependencies-current.json');folder=Path(deps['folder'])
    closed=json.loads((folder/'closed.json').read_text(encoding='utf-8-sig'))
    assert len(closed)==4 and all(not item['forced'] for item in closed)
    ports=(28090,28181,28182,28333,28334,29101,29111,29112,29113,29114)
    checks=[]
    for port in ports:
        with socket.socket() as probe:
            probe.settimeout(.2);listening=probe.connect_ex(('127.0.0.1',port))==0
        with socket.socket() as probe:
            try:probe.bind(('127.0.0.1',port));bind_free=True
            except OSError:bind_free=False
        checks.append(dict(port=port,listening=listening,bind_free=bind_free))
    assert all(not item['listening'] and item['bind_free'] for item in checks)
    h.save(h.OUT/'epoch-v6/owned-final-closure.json',dict(ports=checks,closed=closed,all_owned_ports_free=True))
    spec=importlib.util.spec_from_file_location('final_verify_v6',h.OUT/'validate_v6.py')
    validator=importlib.util.module_from_spec(spec);spec.loader.exec_module(validator)
    source=validator.verify_sources(read('epoch-v6/source-after.json'),h.ROOT)
    frozen=read('epoch-v6/SOURCE-FROZEN.json')
    assert h.sha(h.OUT/'bin/candidate-v6-gateway.exe')==frozen['binary_sha256']
    h.save(h.OUT/'epoch-v6/source-final-verification.json',dict(source=source,binary_sha256=frozen['binary_sha256'],unchanged=True))
    rows=[]
    for metric,stat in [('request_throughput','avg'),('time_to_first_token','avg'),('time_to_first_token','p95'),
        ('time_to_first_token','p99'),('request_latency','avg'),('request_latency','p95'),('request_latency','p99'),
        ('output_token_throughput','avg'),('inter_token_latency','avg'),('inter_token_latency','p99')]:
        b=base['native'][metric][stat];g=gw['native'][metric][stat]
        rows.append(dict(metric=metric,stat=stat,unit=base['native'][metric]['unit'],baseline=b,gateway=g,change_percent=(g/b-1)*100 if b else None))
    with (h.OUT/'epoch-v6/METRICS.csv').open('x',encoding='utf-8-sig',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    before=read('epoch-v6/source-before.json');after=read('epoch-v6/source-after.json')
    changed=[name for name,value in after.items() if before.get(name)!=value]
    selected=read('epoch-v6/selected-profile-warmoff.json')
    prior_warm_on=read('epoch-v6/v6-cal-FAILED.json')
    assert prior_warm_on['qualification_pass'] is False and prior_warm_on['timeout_cause_proven'] is False
    errata=read('epoch-v6/data-errata/receipt.json')
    assert errata['ambiguous']==20 and errata['confirmed_invalid']==0 and errata['data_changed'] is False
    receipt=dict(at_utc=dt.datetime.now(dt.timezone.utc).isoformat(),collection=summary['collection'],
        native_points=33000,previous_native_points=30000,added_native_vectors=3000,independent_known_facts=11000,vector_dimensions=512,
        selected_options=selected['options'],source_changed_files=changed,metrics=rows,
        prior_warm_on_qualification=dict(file='epoch-v6/v6-cal-FAILED.json',sha256=h.sha(h.OUT/'epoch-v6/v6-cal-FAILED.json'),
            qualified=False,strict_failure=prior_warm_on['strict_failure'],foreground_timeouts=prior_warm_on['foreground_timeouts'],
            timeout_cause_proven=False,warmoff_latency_benefit_proven=False),
        independent_groups=summary['independent_case_groups'],independent_targets=summary['target_checks'],
        independent_target_reached=summary['target_reached'],aiperf_repeat_correct_l3_hit_rate=gw['positive_correct_l3_hit_rate'],
        exposed_calibration_data_errata=dict(file='epoch-v6/data-errata/receipt.json',sha256=h.sha(h.OUT/'epoch-v6/data-errata/receipt.json'),
            complete_task_ambiguous=20,current_answer_unknown=11,current_answer_valid=9,confirmed_invalid=0,declared_labels_retained=True),
        aiperf_overall_correct_l3_hit_rate=gw['groups']['ALL']['correct_l3_hits']/gw['groups']['ALL']['dispatched'],
        aiperf_repeat_l3_timing_coverage=timing['header_coverage'],
        aiperf_repeat_l3_ms=gw['groups']['REPEAT']['l3_ms'],aiperf_baseline_checks=base['checks'],aiperf_gateway_checks=gw['checks'],
        baseline_requests=base['groups']['ALL']['dispatched'],gateway_requests=gw['groups']['ALL']['dispatched'],
        boundaries=['Mock-only local CPU embedding/reranker and simulated backends; real A100/Qwen performance UNKNOWN.',
            'Final V6 profile uses the registered one-flag warmoff child protocol; original warm-on qualification failed and remains preserved. Timeout cause and warmoff latency benefit are not established.',
            'New task bodies under the exact fixed training output schema; arbitrary unseen output-format wording UNKNOWN.',
            'Gateway gains combine adaptive routing with L3; this is not an isolated causal L3 comparison.',
            'Cached fixtures have short formatted answers; origin Mock uses 128 work units. Mixed token/sec and ITL are not real-model decode speed.',
            'Prepared positive pool contains all 2,000 labelled cases without HIT-based filtering; each60s arm executes a different-length family-balanced prefix.',
            'AIPerf NEW requests are unique large-integer additions outside bank inputs; arbitrary production NEW workload overhead remains UNKNOWN.',
            'NEW/HIT or MERGED forbidden; wrong cached answers and scope leaks forbidden.',
            'AIPerf dispatch duration 60s per arm plus drain; application concurrency <=64 is not physical connection concurrency.',
            'No formal B24 acceptance.'],source_unchanged_after_measurement=True,native_bank_unchanged=True,owned_cleanup_complete=True)
    h.save(h.OUT/'epoch-v6/RESULT.json',receipt)
    lines=['RouteCache V6 vector/retrieval optimization',
        'Native bank expanded 30,000 -> 33,000 distinct 512-FP32 BGE vectors (+10%, 1,000 new facts); 11,000 total synthetic facts. Original bank retained. m32, ef_construct256, runtime EF256.',
        'Index selection: exposed 64-case Recall@20 0.9984375; gold-in-Top20 60/64 equal to exact search on that calibration set.',
        'Selected runtime: '+json.dumps(selected['options'],ensure_ascii=True),
        'Independent validation targets reached: '+str(summary['target_reached']),
        'Independent safety qualified: '+str(summary['safety_qualified']),
        'Exposed V5 calibration erratum:20 declared positives have ambiguous complete-task equivalence (current answer unknown11/valid9); all original24400 labels retained. Independent fresh-v6 is separate.',
        'AIPerf: C64, 60s dispatch each baseline/gateway, strict50% semantic-repeat /50% unique NEW, four fresh Mock nodes (2 fast/2 slow).',
        'AIPerf correct repeat L3 hit rate: '+format(gw['positive_correct_l3_hit_rate'],'.4%'),
        'AIPerf correct overall L3 hit rate: '+format(receipt['aiperf_overall_correct_l3_hit_rate'],'.4%'),
        'AIPerf all-repeat L3 timing (ms): '+json.dumps(gw['groups']['REPEAT']['l3_ms']),
        'All baseline/gateway evidence checks: PASS', '',
        'metric/stat | baseline | gateway | change%']
    lines += [f"{row['metric']}/{row['stat']} | {row['baseline']:.6f} | {row['gateway']:.6f} | {row['change_percent']:.3f}" for row in rows]
    lines += ['', 'Independent target checks: '+json.dumps(summary['target_checks']),
        'C1/C64/fence/revision results are in RESULT.json and final-v6-summary.json.',
        'V5 global Go test/vet/build passed. V6 full M8 test/vet/race, gateway build and structurecheck passed; source/binary hashes unchanged.',
        'Native full ID/payload/FP32 export fingerprints match before validation, after validation and after AIPerf.',
        'Original V4/V5 evidence, binaries, exact V5 source archive, native bank snapshot and failed target results preserved.',
        'All owned services closed gracefully; all owned ports free.', '', 'Boundaries:']+receipt['boundaries']
    with (h.OUT/'epoch-v6/REPORT.txt').open('x',encoding='utf-8') as stream:stream.write('\n'.join(lines)+'\n')
    print(json.dumps(dict(report='epoch-v6/REPORT.txt',repeat_hit_rate=gw['positive_correct_l3_hit_rate'],target_reached=summary['target_reached'],metrics=rows[:7])))

if __name__=='__main__':main()
