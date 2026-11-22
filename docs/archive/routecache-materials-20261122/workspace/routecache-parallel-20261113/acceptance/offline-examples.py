"""Create tiny synthetic six-arm examples and retain expected PASS/FAIL/INVALID receipts."""
import json
from pathlib import Path

import independent_metrics as m


def dump(path, value):
    with path.open('x', encoding='utf8') as stream:
        json.dump(value, stream, indent=2, allow_nan=False)


def build(root):
    root.mkdir()
    def native(name, ttft, tpot):
        sample = root/(name+'-samples.jsonl')
        raw = root/(name+'-raw.jsonl')
        aggregate = root/(name+'-aggregate.json')
        rows = [dict(metadata=dict(x_request_id=f'{name}-{i}', was_cancelled=False),
            trace_data=dict(response_status_code=200, response_headers={}),
            metrics={key: dict(value=value, unit=unit) for key,value,unit in [
                ('time_to_first_token',ttft,'ms'),('inter_token_latency',tpot,'ms'),
                ('request_latency',ttft+2*tpot,'ms'),('decode_duration',2*tpot,'ms'),
                ('output_sequence_length',3,'tokens')]}) for i in range(10)]
        sample.write_text(''.join(json.dumps(x)+'\n' for x in rows), encoding='utf8')
        raw.write_text(''.join(json.dumps(dict(metadata=x['metadata'],status=200))+'\n' for x in rows), encoding='utf8')
        agg = dict(aiperf_version='0.13.0',is_complete=True,was_cancelled=False,error_summary=[],
            request_count=dict(unit='requests',avg=10),completed_request_count=dict(unit='requests',avg=10),
            input_config=dict(phases=[dict(concurrency=32,duration=600,grace_period=120)],
                endpoint=dict(urls=['http://127.0.0.1:1','http://127.0.0.1:2'] if name=='D' else ['http://127.0.0.1:3'])))
        for key,value in [('time_to_first_token',ttft),('inter_token_latency',tpot)]:
            agg[key] = dict(unit='ms',count=10,avg=value,p50=value,p95=value,p99=value)
        dump(aggregate,agg)
        return {key:dict(path=p.name,sha256=m.sha(p)) for key,p in
                [('native_samples',sample),('native_raw',raw),('native_aggregate',aggregate)]}
    data = {name:native(name,t,p) for name,t,p in [('D',100,10),('minimum-G',60,7),('stretch-G',50,6),('bad-G',100,10)]}
    def manifest(g):
        return dict(schema='independent-native-acceptance-v1',synthetic=True,
            note='Known-answer arithmetic only. No services, real independent restarts or authorization.',
            arms=[dict(role=role,invocation_id=f'synthetic-{i}',concurrency=32,dispatch_seconds=600,
                topology='dual_direct' if role=='D' else 'full_gateway',full_cache_enabled=role=='G',
                workload_sha256='a'*64,controller_sha256='b'*64,source_sha256='c'*64,
                backend_sha256='d'*64,binary_sha256='e'*64,config_sha256='f'*64,
                **data['D' if role=='D' else g]) for i,role in enumerate('DGGDDG')])
    examples = [('minimum',manifest('minimum-G'),True,False),('stretch',manifest('stretch-G'),True,True)]
    failed = manifest('stretch-G')
    failed['arms'][2].update(data['bad-G'])
    examples.append(('one-pair-fails',failed,False,False))
    missing = manifest('stretch-G')
    missing['arms'][1].pop('native_raw')
    examples.append(('missing-evidence',missing,None,None))
    mismatch = manifest('stretch-G')
    mismatch['arms'][1]['native_raw'] = dict(path='stretch-G-raw.jsonl',sha256='0'*64)
    examples.append(('inconsistent-sha',mismatch,None,None))
    results = []
    for name,manifest_value,minimum,stretch in examples:
        path = root/(name+'.json')
        dump(path,manifest_value)
        try:
            result = dict(status='VALID_ARITHMETIC',**m.evaluate(path))
        except (m.InvalidEvidence,ValueError,OSError) as error:
            result = dict(status='INVALID_EVIDENCE',error=str(error),formal_acceptance='NOT_EVALUATED')
        expected = result['status']=='INVALID_EVIDENCE' if minimum is None else (
            result.get('all_pairs_minimum')==minimum and result.get('all_pairs_stretch')==stretch)
        m.require(expected, 'offline example did not match known answer: '+name)
        dump(root/(name+'-RESULT.json'),result)
        results.append(dict(case=name,expected_match=expected,status=result['status'],
            all_pairs_minimum=result.get('all_pairs_minimum'),all_pairs_stretch=result.get('all_pairs_stretch')))
    dump(root/'RESULTS.json',dict(synthetic=True,all_expected=True,cases=results))
    return results
