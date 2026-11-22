"""Repeat the frozen C32/60s cache-off, round-robin baseline once."""
from collections import Counter
import datetime as dt
import json
from pathlib import Path
import shutil
import sys
import traceback

RUN = Path(__file__).resolve().parent
PREVIOUS = RUN.parent / 'aiperf-full-c32-2round-20261113-02'
sys.path.insert(0, str(PREVIOUS))
sys.path.insert(0, str(RUN.parent))
import local_compare as bench
from console_control_v5 import interrupt_owned_console

bench.h.owned.interrupt_owned_console = interrupt_owned_console
bench.REQUIRED_ENVIRONMENT = {
    'GOMAXPROCS': '4',
    'MAAS_GATEWAY_ENABLE_TEST_CACHE_FIXTURE': '0',
    'MAAS_GATEWAY_ENABLE_L3_DIAGNOSTICS': '0',
}


def main():
    if (RUN / 'PROTOCOL.json').exists():
        raise FileExistsError('This measurement directory already has a protocol')
    manifest = bench.read(PREVIOUS / 'r1/manifest.json')
    original = bench.read(PREVIOUS / 'PROTOCOL.json')
    config = bench.read(PREVIOUS / 'r1/baseline/instance/config.json')
    assert config == manifest['configs']['baseline']
    assert bench.sha(bench.GATEWAY) == manifest['gateway_sha256'] == original['binary_sha256']
    assert bench.sha(bench.MOCK) == manifest['mock_sha256']
    assert bench.sha(bench.AIPERF) == manifest['aiperf_executable_sha256']
    assert not config['cache']['enabled'] and not config['cache']['l3']['enabled']
    assert not config['prefix']['enabled']
    assert all(not config['routing'][name]['enabled'] for name in ('output_pools', 'affinity_override', 'decode_guard'))
    bench.free_ports([28090, *bench.PORTS])
    preserved = {
        PREVIOUS / 'PROTOCOL.json': bench.sha(PREVIOUS / 'PROTOCOL.json'),
        PREVIOUS / 'local_compare.py': bench.sha(PREVIOUS / 'local_compare.py'),
        PREVIOUS / 'r1/manifest.json': bench.sha(PREVIOUS / 'r1/manifest.json'),
        PREVIOUS / 'r1/baseline/instance/config.json': bench.sha(PREVIOUS / 'r1/baseline/instance/config.json'),
        bench.GATEWAY: manifest['gateway_sha256'],
        bench.MOCK: manifest['mock_sha256'],
        bench.AIPERF: manifest['aiperf_executable_sha256'],
    }
    for filename, key in (('inputs.jsonl', 'inputs_sha256'), ('labels.jsonl', 'labels_sha256')):
        source = PREVIOUS / 'r1' / filename
        assert bench.sha(source) == manifest[key]
        preserved[source] = manifest[key]
        shutil.copyfile(source, RUN / filename)
    manifest.update(round='baseline_only', configs={'baseline': config})
    bench.save(RUN / 'manifest.json', manifest)
    protocol = dict(
        schema='routecache-baseline-only-c32-60s-v1',
        frozen_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
        reference=str(PREVIOUS),
        mode='same gateway binary, cache/L3/prefix/output pools/affinity/decode guard off, CLI round_robin',
        concurrency=32, dispatch_seconds=60, grace_seconds=120,
        request_pool='unchanged original sequential 50/50 NEW/REPEAT pool',
        required_environment=bench.REQUIRED_ENVIRONMENT,
        dependencies='four freshly started Mock nodes; disabled L3 dependencies are unused',
        runner_sha256=bench.sha(Path(__file__)),
        input_identities={str(path): digest for path, digest in preserved.items()},
    )
    bench.save(RUN / 'PROTOCOL.json', protocol)
    execution = dict(state='RUNNING', started_utc=dt.datetime.now(dt.timezone.utc).isoformat())
    bench.save(RUN / 'execution.json', execution)
    try:
        bench.run_arm(RUN, manifest, 'baseline')
        labels = {row['session_id']: row for row in bench.rows(RUN / 'labels.jsonl')}
        analysis = bench.analyze_arm(RUN, 'baseline', labels)
        closes = {
            str(path.relative_to(RUN)): bench.read(path)
            for path in (RUN / 'baseline').rglob('*closed.json')
        }
        with (RUN / 'baseline/instance/gateway.log').open(encoding='utf-8-sig') as stream:
            log_rows = [json.loads(line) for line in stream if line.startswith('{')]
        logs = [row for row in log_rows if row.get('msg') == 'request']
        checks = dict(
            raw_request_audit_pass=analysis['all_checks_pass'],
            expected_six_owned_processes_closed=len(closes) == 6,
            owned_processes_exit_zero=all(not row['forced'] and row['exit_code'] == 0 for row in closes.values()),
            frozen_inputs_unchanged=all(bench.sha(path) == digest for path, digest in preserved.items()),
            baseline_config_identical=bench.sha(RUN / 'baseline/instance/config.json') == preserved[PREVIOUS / 'r1/baseline/instance/config.json'],
            all_request_logs_present=len(logs) == analysis['groups']['ALL']['dispatched'],
            effective_routing_round_robin=bool(logs) and all(row.get('route_strategy') == 'round_robin' for row in logs),
            semantic_query_unused=all(not row.get('semantic_query_observed') for row in logs),
        )
        bench.free_ports([28090, *bench.PORTS])
        checks['owned_ports_released'] = True
        native = analysis['native']
        summary = dict(
            all_checks_pass=all(checks.values()), checks=checks,
            requests=analysis['groups']['ALL']['dispatched'], errors=analysis['groups']['ALL']['errors'],
            cohorts=analysis['cohorts'], native=native,
            application_concurrency=analysis['http_concurrency'],
            effective_route_counts=dict(Counter(row.get('route_strategy') for row in logs)),
            process_close=closes,
        )
        bench.save(RUN / 'summary.json', summary)
        ttft = native['time_to_first_token']
        report = [
            '# C32 baseline-only, 60-second dispatch', '',
            f"Checks {'PASS' if summary['all_checks_pass'] else 'FAIL'}.", '',
            'Identical baseline configuration and binaries to aiperf-full-c32-2round-20261113-02/r1/baseline.',
            'Same proxy entry with all cache/L3/prefix and routing optimizations disabled, effective round_robin.',
            'Concurrency 32; dispatch 60s; grace up to 120s; fresh four-node Mock cluster; original 50/50 workload.', '',
            '| Metric | Measured |', '|---|---:|',
            *[f"| TTFT {name.upper()} (ms) | {ttft[name]:.3f} |" for name in ('avg', 'p50', 'p95', 'p99')],
            f"| Mean TPOT/ITL, AIPerf (ms) | {native['inter_token_latency']['avg']:.3f} |",
            f"| RPS (requests/s) | {native['request_throughput']['avg']:.3f} |",
            f"| Requests | {summary['requests']} |", f"| HTTP/SSE errors | {summary['errors']} |", '',
            'All latency percentiles and RPS above use the native AIPerf export.',
            'The measurement covers a local Mock service. Results and original raw records are preserved.',
        ]
        (RUN / 'REPORT.md').write_text('\n'.join(report) + '\n', encoding='utf-8')
        if not summary['all_checks_pass']:
            raise RuntimeError('Measurement checks failed: ' + repr({key: value for key, value in checks.items() if not value}))
        execution.update(state='PASS', all_checks_pass=True)
        print(json.dumps(dict(state='PASS', ttft_ms=ttft, rps=native['request_throughput']['avg'], requests=summary['requests'], errors=summary['errors']), ensure_ascii=False), flush=True)
    except BaseException:
        execution.update(state='FAIL', traceback=traceback.format_exc())
        raise
    finally:
        execution['finished_utc'] = dt.datetime.now(dt.timezone.utc).isoformat()
        bench.save(RUN / 'execution.json', execution)


if __name__ == '__main__':
    main()
