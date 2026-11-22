"""Read-only per-backend audit of every declared C64 window; writes a new receipt."""
import argparse
import collections
import hashlib
import json
from pathlib import Path
import statistics


def read(path):
    return json.loads(Path(path).read_text('utf-8'))


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def nr(values, percentile):
    return sorted(values)[(len(values) * percentile + 99) // 100 - 1] if values else None


def mean(values):
    return statistics.mean(values) if values else None


def backend_id(row):
    value = row['backend']
    return {f'127.0.0.1:{19400+i}':f'mock-{i}' for i in range(1,5)}.get(value,value)


def group(rows):
    return dict(requests=len(rows), p99_ms=nr([x['raw_ttft_ms'] for x in rows], 99),
        p95_ms=nr([x['raw_ttft_ms'] for x in rows], 95),
        tpot=mean([x['tpot_ms'] for x in rows]),
        queue_wall_ms=mean([x['mock_queue_ms'] for x in rows if x.get('mock_queue_ms') is not None]),
        prefill_wall_ms=mean([x['mock_prefill_ms'] for x in rows if x.get('mock_prefill_ms') is not None]),
        decode_wall_ms=mean([x['mock_decode_ms'] for x in rows if x.get('mock_decode_ms') is not None]))


def window(root, arm):
    folder = root / 'runs' / arm['name']
    rows = read(folder / 'requests-audited.json')
    summary = read(folder / 'analysis.json')
    assert summary['status'] == 'PASS' and len(rows) == summary['requests']
    origin = [x for x in rows if x['origin']]
    assert all(backend_id(x) in ['mock-1','mock-2','mock-3','mock-4'] for x in origin)
    cutoff = nr([x['raw_ttft_ms'] for x in rows], 99)
    nodes = {}
    samples = [json.loads(x) for x in (folder / 'telemetry.jsonl').read_text('utf-8').splitlines()]
    for backend in ['mock-1', 'mock-2', 'mock-3', 'mock-4']:
        selected = [x for x in origin if backend_id(x) == backend]
        ss = [n for s in samples for n in s['nodes'] if n['node_id'] == backend]
        nodes[backend] = dict(group(selected), origin_share=len(selected)/len(origin),
            tail_requests=sum(backend_id(x) == backend and x['raw_ttft_ms'] >= cutoff for x in origin),
            sampled=dict(samples=len(ss), inflight_mean=mean([x['inflight'] for x in ss]),
                inflight_max=max(x['inflight'] for x in ss), waiting_mean=mean([x['waiting'] for x in ss]),
                waiting_max=max(x['waiting'] for x in ss),
                effective_tpot_mean=mean([x['tpot_effective_ms'] for x in ss]),
                effective_tpot_max=max(x['tpot_effective_ms'] for x in ss)))
    cfg = read(root / 'configs' / (arm['name'] + '.json'))
    startup = []
    if arm['mode'] != 'direct':
        for line in (folder / 'gateway.log').read_text('utf-8').splitlines():
            if line.startswith('{'):
                value = json.loads(line)
                if value.get('msg') == 'routing_strategy_mode':
                    startup.append(value)
        assert len(startup) == 1 and startup[0]['strategy'] == cfg['routing']['strategy']
    return dict(name=arm['name'], arm=arm['arm'], pair_id=arm['pair_id'], mode=arm['mode'],
        configured_strategy=cfg['routing']['strategy'], effective_strategy=startup[0]['strategy'] if startup else 'DIRECT_RR',
        routing_startup=startup, requests=len(rows), origin=len(origin), cached=len(rows)-len(origin),
        nodes=nodes, actual_work=dict(observed_do_calls=sum(x.get('do_calls') or 0 for x in rows),
            unknown_do_call_requests=sum(x.get('do_calls') is None for x in rows),
            matched_mock_terminals=sum(x.get('mock_terminal_count') or 0 for x in rows),
            terminal_statuses=dict(collections.Counter(x.get('mock_terminal_status') for x in rows)),
            observed_output_work_units=sum(x.get('mock_output_work_units') or 0 for x in rows),
            unknown_mock_work_requests=sum(x.get('mock_output_work_units') is None for x in rows),
            declared_origin_completion_units=sum(x['output_units'] for x in origin),
            cached_with_do_call=sum(x['cached'] and (x.get('do_calls') or 0)>0 for x in rows),
            observed_origin_output_units=sum(x.get('mock_output_work_units') or 0 for x in origin)),
        evidence={str(folder/f):sha(folder/f) for f in ['analysis.json','requests-audited.json','telemetry.jsonl','receipt.json','processes.json']})


def analyze(roots, output):
    result = dict(schema='c64-r005-backend-evidence-v1', campaigns=[],
        telemetry_scope='Unweighted samples including startup/client shutdown; not continuous queue or full process lifecycle.',
        work_scope='Request-ID matched measured requests only; four primes excluded. Cancelled speculative calls retained.',
        cross_campaign_pooling=False, task_complete=False)
    for root in roots:
        manifest = read(root/'manifest.json')
        windows = [window(root,a) for a in manifest['arms']]
        pooled = {}
        for letter in ['A','B']:
            arms = [a for a in manifest['arms'] if a['arm']==letter]
            rr = [x for a in arms for x in read(root/'runs'/a['name']/'requests-audited.json')]
            origin = [x for x in rr if x['origin']]
            cutoff = nr([x['raw_ttft_ms'] for x in rr],99)
            pooled[letter] = dict(all=group(rr),origin=group(origin),
                backends={b:group([x for x in origin if backend_id(x)==b]) for b in ['mock-1','mock-2','mock-3','mock-4']},
                fast=group([x for x in origin if backend_id(x) in ['mock-1','mock-2']]),
                slow=group([x for x in origin if backend_id(x) in ['mock-3','mock-4']]),
                p99_cutoff_ms=cutoff,tail_backends=dict(collections.Counter(backend_id(x) for x in rr if x['raw_ttft_ms']>=cutoff)))
        result['campaigns'].append(dict(root=str(root),manifest_sha256=sha(root/'manifest.json'),windows=windows,pooled=pooled))
    with output.open('x',encoding='utf-8') as f:
        json.dump(result,f,ensure_ascii=False,indent=2);f.write('\n')
    print(json.dumps(dict(path=str(output),sha256=sha(output),campaigns=[dict(root=c['root'],windows=len(c['windows']),pooled={k:dict(requests=v['all']['requests'],fast_origin=v['fast']['requests'],slow_origin=v['slow']['requests'],fast_tpot=v['fast']['tpot'],slow_tpot=v['slow']['tpot'],tail=v['tail_backends']) for k,v in c['pooled'].items()}) for c in result['campaigns']]),ensure_ascii=False))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True);parser.add_argument('roots',nargs='+',type=Path)
    args=parser.parse_args();analyze(args.roots,args.output)
