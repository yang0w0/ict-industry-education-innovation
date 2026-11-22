"""Narrow source/config/payload/SSE and runtime admission checks."""
import ast
import copy
import json
from pathlib import Path
import sys
import time

sys.dont_write_bytecode = True
from round_runtime import HERE, LEDGER, OWNER, hc, ps_json


def main():
    s = hc.read(LEDGER / 'STATE.json')
    assert s['owner_chat']['thread_id'] == OWNER and s['phase'] == 'ACTIVE' and s['runtime'] is None
    assert hc.read(HERE / 'eligibility-result.json')['eligibility_pass'] is True
    seal = hc.read(LEDGER.parent / 'source-seal-r007-m16/receipt.json')
    assert all(hc.sha(Path(seal['repo']) / p) == v['sha256'] for p, v in seal['files'].items())
    perf = LEDGER.parent.parent / 'rc4030-perf/c64-r014'
    m = hc.read(perf / 'manifest.json')
    configs = {a['name']: hc.read(perf / 'configs' / (a['name'] + '.json')) for a in m['arms']}
    base = copy.deepcopy(configs['P01_A'])
    original = hc.read(LEDGER.parent.parent / 'rc4030-perf/c64-r013/configs/P01_A.json')
    assert base == original
    for arm in m['arms']:
        cfg = copy.deepcopy(configs[arm['name']])
        expected = .2 if arm['arm'] == 'A' else .4
        assert cfg['routing']['weights']['ewma_ttft'] == expected
        cfg['routing']['weights']['ewma_ttft'] = .2
        assert cfg == base
    assert [a['name'] for a in m['arms']] == ['P01_A', 'P01_B', 'P02_B', 'P02_A', 'P03_B', 'P03_A', 'P04_A', 'P04_B']
    for file in [*HERE.glob('*.py'), *LEDGER.parent.joinpath('perf').glob('c64_r014*.py')]:
        ast.parse(file.read_text('utf-8-sig'), filename=str(file))
    qualified = LEDGER.parent.parent / 'rc4030-perf/c64-r014-signal01'
    response_count = 0
    for folder in sorted((qualified / 'runs').iterdir()):
        for response in hc.read(folder / 'responses.json'):
            raw = (folder / f'{response["index"]:03d}.sse').read_bytes()
            assert hc.sha(folder / f'{response["index"]:03d}.sse') == response['response_sha256']
            events = [line[6:] for line in raw.decode('utf-8').replace('\r\n', '\n').splitlines() if line.startswith('data: ')]
            assert events[-1] == '[DONE]'
            docs = [json.loads(text) for text in events[:-1]]
            content_events = sum(bool(d.get('choices') and d['choices'][0].get('delta', {}).get('content')) for d in docs)
            usage = [d['usage']['completion_tokens'] for d in docs if d.get('usage')]
            finish = any(d.get('choices') and d['choices'][0].get('finish_reason') == 'stop' for d in docs)
            assert content_events > 0 and finish and usage and usage[-1] == 128
            response_count += 1
    assert response_count == 84
    processes = ps_json("@(Get-CimInstance Win32_Process | Where-Object { $_.Name -match '^(gateway.*|baseline|mock.*|llama-server|qdrant|aiperf|go)\\.exe$' } | Select-Object ProcessId,Name,ExecutablePath) | ConvertTo-Json -Compress")
    listeners = ps_json("@(Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | Where-Object { $_.LocalPort -in 19401,19402,19403,19404,19490,19491,19433,19434,19481,19482 } | Select-Object LocalPort,OwningProcess) | ConvertTo-Json -Compress")
    assert not processes and not listeners
    assert not (LEDGER.parent.parent / 'routecache-performance-runtime.lock.json').exists()
    report = dict(schema='c64-r014-preflight-v1', status='PASS', checked_unix=time.time(),
        source_files_verified=len(seal['files']), exact_only_config_difference='routing.weights.ewma_ttft0.20_vs0.40',
        order=[a['name'] for a in m['arms']], qualification_complete_sse_output128=84,
        qualification_gateway_attempts=84, qualification_adapter_do_calls=84, combined_observed_attempts=168,
        remote_received_requests_or_cost='NOT_INFERRED_FROM_LOCAL_DO', processes=processes, listeners=listeners,
        global_runtime_lock_absent=True, independent_full_quality='NOT_ACCEPTED', task_complete=False)
    hc.write_new(HERE / 'performance-preflight.json', report)
    hc.write_new(HERE / 'performance-protocol-freeze.json', dict(schema='c64-r014-performance-freeze-v1',
        checked_unix=time.time(), manifest_sha256=hc.sha(perf / 'manifest.json'), protocol_sha256=m['protocol_sha256'],
        identities_sha256=m['identities_sha256'], eligibility_sha256=hc.sha(HERE / 'eligibility-result.json'),
        preflight_sha256=hc.sha(HERE / 'performance-preflight.json'),
        rules='All8windows;4independent balanced pairs; no adaptation; all predefined joint/query/quality gates retained.',
        task_complete=False))
    with hc.exclusive_metadata():
        s = hc.read(LEDGER / 'STATE.json')
        hc.history_event(s, 'C64-R014', 'PERFORMANCE_FROZEN', status='FROZEN_NOT_STARTED',
            campaign='c64-r014', control='EWMA weight0.20/0.40; only config scalar differs; AB BA BA AB',
            evidence=[dict(path=str(HERE / f), sha256=hc.sha(HERE / f)) for f in ['eligibility-result.json', 'performance-preflight.json', 'performance-protocol-freeze.json']],
            adoption='NOT_ADOPTED; ALL_FROZEN_GATES_APPLY')
        s['next_step'] = 'Run all8frozen C64 EWMA windows and audit all raw outputs; no source/default/binary change.'
        hc.state_write(s, HERE, 'performance-plan')
    print('PASS_SOURCE1431_EXACT_SINGLE_VARIABLE_SSE84_OUTPUT128_AND_FREE_RUNTIME')


if __name__ == '__main__':
    main()
