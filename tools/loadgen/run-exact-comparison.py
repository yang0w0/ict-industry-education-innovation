"""Matched 5000 RPS exact-cache experiment; no L3 dependencies or nonce injection."""
import argparse
import csv
import datetime
import hashlib
import json
import os
from pathlib import Path
import socket
import statistics
import subprocess
import time
import urllib.request

import yaml

REPO = Path(__file__).resolve().parents[2]
OLD = REPO / 'tmp/global-5000-20261009'


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def http(url, key=None, method=None):
    headers = {'Authorization': 'Bearer ' + key} if key else {}
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers, method=method), timeout=5) as response:
        return json.load(response)


def quantile(values, p):
    values = sorted(values)
    pos = (len(values) - 1) * p
    low = int(pos)
    return values[low] + (values[min(low + 1, len(values) - 1)] - values[low]) * (pos - low)


def analyze(path):
    rows = list(csv.DictReader(path.open(encoding='utf-8-sig', newline='')))
    measured = [r for r in rows if r['warmup'].lower() != 'true']
    ok = [r for r in measured if r['status_code'] == '200' and not r['error'] and r['response_complete'] == 'true']
    result = {'planned': len(measured), 'success': len(ok), 'failed': len(measured) - len(ok)}
    result['cache'] = {status: sum(r['cache_status'] == status for r in ok) for status in sorted({r['cache_status'] for r in ok})}
    result['warm_failed'] = sum(r['status_code'] != '200' or bool(r['error']) or r['response_complete'] != 'true' for r in rows if r['warmup'] == 'true')
    result['other_cache_hits'] = sum(r['kind'] == 'new' and r['cache_status'] in ('HIT', 'MERGED') for r in ok)
    result['answer_hash'] = hashlib.sha256(''.join(r['answer_fingerprint'] for r in ok).encode()).hexdigest()
    anchors = {}
    repeated_mismatches = 0
    for row in rows:
        if row['kind'] == 'repeat' and row['status_code'] == '200' and not row['error']:
            topic = ((int(row['trace_index']) - 1) // 2) % 16
            prior = anchors.setdefault(topic, row['answer_fingerprint'])
            repeated_mismatches += prior != row['answer_fingerprint']
    result['repeat_answer_mismatches'] = repeated_mismatches
    clock = lambda r, field='started_at': datetime.datetime.fromisoformat(r[field]).timestamp()
    start = min(clock(r, 'scheduled_at') for r in measured if r['scheduled_at'])
    seconds = json.loads((path.parent.parent / 'plan.json').read_text(encoding='utf-8'))['seconds']
    bins = [0] * seconds
    for row in ok:
        finished = clock(row) + int(row['total_elapsed_ns']) / 1e9
        index = int(finished - start)
        if 0 <= index < len(bins):
            bins[index] += 1
    interior = bins[5:-5]
    result['success_completion_rps_steady'] = {'bins': interior, 'mean': statistics.mean(interior), 'min': min(interior)} if interior else None
    manifest = json.loads(Path(str(path) + '.manifest.json').read_text(encoding='utf-8'))
    result['input_hash'] = manifest['replayed_records_sha256']
    result['miss_cohort_hash'] = hashlib.sha256(','.join(r['trace_index'] for r in ok if r['kind'] == 'new').encode()).hexdigest()
    for name, field, select in [
        ('ttft_ms', 'first_visible_content_ttft_ms', lambda r: True),
        ('client_tpot_ms', 'client_tpot_valid_ms', lambda r: r['kind'] == 'new' and r['client_tpot_state'] == 'valid'),
        ('miss_mock_tpot_ms', 'mock_decode_valid_ms_per_work_unit', lambda r: r['kind'] == 'new' and r['generation_state'] == 'valid'),
        ('dispatch_lag_ms', 'dispatch_lag_ms', lambda r: True),
    ]:
        values = [float(r[field]) for r in ok if select(r) and r[field]]
        result[name] = {'n': len(values), 'mean': statistics.mean(values), 'p50': quantile(values, .5), 'p99': quantile(values, .99)} if values else {'n': 0}
    result['output_invalid'] = sum(r['output_units_valid'] != 'true' or r['completion_tokens'] != '32' for r in ok)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--seconds', type=int, default=60)
    parser.add_argument('--rounds', type=int, default=3)
    parser.add_argument('--gateway', type=Path, default=REPO / 'tmp/exact-5000-20261010/gateway.exe')
    parser.add_argument('--loadgen', type=Path, default=REPO / 'tmp/exact-5000-20261010/loadgen.exe')
    parser.add_argument('--fleet', required=True)
    parser.add_argument('--profile', choices=['current', 'tpot'], default='current')
    parser.add_argument('--nodes', type=int, choices=[16, 32], default=32)
    parser.add_argument('--admission', type=int, default=40)
    parser.add_argument('--upstream-conns', type=int, default=0)
    parser.add_argument('--concurrency', type=int, default=2048)
    parser.add_argument('--connection-warm', type=int, default=2048)
    args = parser.parse_args()
    if min(args.seconds, args.rounds) <= 0:
        parser.error('positive duration and rounds required')
    if not 1 <= args.admission <= 512 or not 0 <= args.upstream_conns <= 1024 or not 1 <= args.concurrency <= 8192 or not 0 <= args.connection_warm <= min(4096, args.concurrency):
        parser.error('invalid bounded connection/admission parameters')
    for name in ('out', 'gateway', 'loadgen'):
        value = getattr(args, name)
        setattr(args, name, value if value.is_absolute() else REPO / value)
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    cfg = yaml.safe_load((OLD / 'config-grok-frozen.yaml').read_text(encoding='utf-8-sig'))
    cfg['server']['listen'] = '127.0.0.1:18098'
    cfg['logging']['access_log'] = False
    cfg['cache']['l3']['enabled'] = False
    cfg['cache']['l1']['ttl_seconds'] = 600
    cfg['routing']['max_concurrency_per_instance'] = args.admission
    cfg['upstream']['max_conns_per_host'] = args.upstream_conns or args.admission + 8
    cfg['upstream']['max_idle_conns_per_host'] = args.upstream_conns or args.admission + 8
    if args.profile == 'tpot':
        cfg['routing']['weights'] = dict(gpu=.025, concurrency=.25, ewma_ttft=.02, queue=.005, context_mismatch=0, prefix_affinity=0, tpot=.70, decode_queue=0, decode_tokens=0, long_request=0)
        cfg['routing']['tpot_normalize_ms'] = 5
        cfg['routing']['tie_epsilon'] = .002
    cfg['models'] = [cfg['models'][0]]
    cfg['models'][0].update(name='mock', backend_model='mock', cache_revision='exact-5000-v1')
    cfg['models'][0]['endpoints'] = [dict(id=f'mock-{i:02d}', url=f'http://127.0.0.1:{22000+i}', weight=1) for i in range(1, args.nodes+1)]
    trace = out / 'trace.jsonl'
    topics = ['医保报销', '高铁退票', '劳动合同', '公积金提取', '护照办理', '垃圾分类', '家庭火灾逃生', '急救呼叫', '租房交接', '失业保险', '养老保险', '个人信息保护', '食品保存', '儿童乘车', '发票报销', '银行卡挂失']
    system = '你是专业助理。请准确回答用户的问题，保持简洁；涉及算术时给出乘法结果。' * 40
    warm = 1600
    with trace.open('x', encoding='utf-8') as f:
        for i in range(warm + 5000 * args.seconds):
            repeated = i % 4 in (0, 3)
            prompt = f'请说明{topics[(i//2)%len(topics)]}的三个注意事项。' if repeated else f'一道独立算术题：仓库每天发出 {100000+i} 件商品，每件收入 {70000+i} 元，合计收入多少元？请写出乘法结果。'
            at = i * 10 if i < warm else warm * 10 + (i - warm) // 5
            f.write(json.dumps(dict(i=i+1, at_ms=at, kind='repeat' if repeated else 'new', prompt=prompt, system=system, max_tokens=32, stream=True, warmup=i<warm), ensure_ascii=False) + '\n')
    fleet = (OLD / args.fleet).resolve(strict=True)
    if OLD.resolve() not in fleet.parents:
        raise ValueError('fleet must be inside the existing experiment directory')
    owners = json.loads((fleet / 'owned-processes.json').read_text(encoding='utf-8-sig'))
    plan = dict(rps=5000, seconds=args.seconds, rounds=args.rounds, warm_count=warm, warm_rps=100, concurrency=args.concurrency, connection_warm=args.connection_warm, nodes=args.nodes, admission=args.admission, upstream_conns=cfg['upstream']['max_conns_per_host'], profile=args.profile, repeat_share=.5, repeat_pool=len(topics), exact_repeat=True, other='unique arithmetic questions with a reusable common system prefix', l3=False, backend='unchanged per-node frozen Grok curve; same selected pool on both faces', trace_sha256=sha(trace), gateway_sha256=sha(args.gateway), loadgen_sha256=sha(args.loadgen), order=[['baseline','optimized'] if i%2==0 else ['optimized','baseline'] for i in range(args.rounds)], metrics='client TTFT and client TPOT; generation TPOT separately excludes HIT/MERGED; means and P99 both retained')
    save(out / 'plan.json', plan)
    results = []
    for round_index, order in enumerate(plan['order']):
        for side in order:
            label = f'r{round_index+1}-{side}'
            case = out / label
            case.mkdir()
            subprocess.run(['pwsh','-NoProfile','-File',str(OLD/'owned-fleet.ps1'),'-Action','Check','-FleetDirectory',args.fleet], check=True, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
            before = [http(f'http://127.0.0.1:{r["port"]}/admin/status') for r in owners]
            if any(r['inflight'] for r in before):
                raise RuntimeError('fleet has active traffic')
            save(case / 'backend-before.json', before)
            for owner in owners:
                http(f'http://127.0.0.1:{owner["port"]}/admin/reset', method='POST')
            with socket.socket() as sock:
                sock.bind(('127.0.0.1', 18098))
            face = json.loads(json.dumps(cfg))
            face['cache']['enabled'] = side == 'optimized'
            face['prefix']['enabled'] = side == 'optimized'
            config = case / 'config.yaml'
            config.write_text(yaml.safe_dump(face, allow_unicode=True, sort_keys=False), encoding='utf-8')
            command = [str(args.gateway.resolve()),'-config',str(config),'-routing','dynamic' if side == 'optimized' else 'round_robin']
            print(label, flush=True)
            with (case/'gateway.out.log').open('x') as stdout, (case/'gateway.err.log').open('x') as stderr:
                gateway = subprocess.Popen(command, cwd=REPO, stdout=stdout, stderr=stderr, creationflags=subprocess.CREATE_NO_WINDOW)
                try:
                    deadline = time.monotonic()+30
                    while True:
                        if gateway.poll() is not None:
                            raise RuntimeError('gateway exited before readiness')
                        try:
                            http('http://127.0.0.1:18098/readyz')
                            break
                        except OSError:
                            if time.monotonic()>deadline:
                                raise
                            time.sleep(.1)
                    csvpath = case/'load.csv'
                    command = [str(args.loadgen.resolve()),'-url','http://127.0.0.1:18098','-model','mock','-trace',str(trace),'-csv',str(csvpath),'-out-dir',str(case),'-concurrency',str(args.concurrency),'-connection-warm',str(args.connection_warm),'-request-timeout','15s','-trace-timeout','5m','-quiet']
                    with (case/'load.log').open('x') as log:
                        subprocess.run(command, cwd=REPO, stdout=log, stderr=subprocess.STDOUT, check=True, creationflags=subprocess.CREATE_NO_WINDOW)
                    try:
                        save(case/'cache.json', http('http://127.0.0.1:18098/debug/cache', cfg['auth']['api_keys'][0]))
                    except OSError as error:
                        save(case/'cache.json', {'observation_error': str(error)})
                    save(case/'backend-after.json', [http(f'http://127.0.0.1:{r["port"]}/admin/status') for r in owners])
                finally:
                    gateway.terminate()
                    gateway.wait(timeout=15)
                    save(case/'cleanup.json', dict(pid=gateway.pid, exit_code=gateway.returncode, owned_process_handle=True))
            result = dict(round=round_index+1, side=side, **analyze(csvpath))
            summary = json.loads((case/'load_summary.json').read_text(encoding='utf-8'))
            result['offered_rps'] = summary['offered_rate']
            # Native trace QPS is dispatch rate, even when requests fail.
            result['success_rps_start_window'] = summary['offered_rate'] * result['success'] / result['planned']
            results.append(result)
            save(out/'results.json', results)
            print(json.dumps(result), flush=True)
    comparisons = []
    for i in range(args.rounds):
        faces = {r['side']:r for r in results if r['round']==i+1}
        a,b = faces['baseline'],faces['optimized']
        valid = a['failed']==b['failed']==a['output_invalid']==b['output_invalid']==a['warm_failed']==b['warm_failed']==b['other_cache_hits']==b['repeat_answer_mismatches']==0 and a['input_hash']==b['input_hash'] and a['miss_cohort_hash']==b['miss_cohort_hash'] and min(a['offered_rps'],b['offered_rps'])>=4950 and max(a['dispatch_lag_ms']['p99'],b['dispatch_lag_ms']['p99'])<=10 and a['success_completion_rps_steady'] is not None and b['success_completion_rps_steady'] is not None and min(a['success_completion_rps_steady']['mean'],b['success_completion_rps_steady']['mean'])>=4950
        gains = {name:{stat:100*(1-b[name][stat]/a[name][stat]) for stat in ('mean','p99')} for name in ('ttft_ms','client_tpot_ms','miss_mock_tpot_ms')}
        comparisons.append(dict(round=i+1, valid=valid, gains=gains, dual_50_mean_and_p99=valid and all(gain[stat]>=50 for gain in gains.values() for stat in ('mean','p99'))))
    save(out/'comparison.json', comparisons)
    print(json.dumps(comparisons), flush=True)


if __name__ == '__main__':
    main()
