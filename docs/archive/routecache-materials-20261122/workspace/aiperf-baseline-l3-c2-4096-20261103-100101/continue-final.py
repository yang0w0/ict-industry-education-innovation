"""Resume remaining cells with bounded client export-heartbeat allowance."""
import json
import traceback

from runner import ROOT, run_arm, save, sha, utc
from native_stack import NativeStack


def main():
    protocol = ROOT / 'protocol-final.json'
    if protocol.exists():
        raise RuntimeError('final continuation already reserved')
    cases = [(512, 'l3')] + [(c, arm) for c in (1024, 2048, 4096) for arm in ('baseline', 'l3')]
    save(protocol, {'at_utc': utc(), 'schema': 'aiperf_export_heartbeat_allowance_v1',
         'preceding_protocol': 'protocol-continuation.json',
         'retained_export_failure': 'attempts/c0512-l3-heartbeat',
         'observed_failure': '107145 complete requests,59.98s,0 request errors; required record processor marked failed during raw export due missed heartbeats; AIPerf exit1',
         'client_changes': {'heartbeat_interval_s': 5, 'heartbeat_missed_threshold': 24,
                            'heartbeat_suspicion_s': 120, 'request_ceiling': 2000000,
                            'arm_artifact_limit_bytes': 4*1024**3, 'whole_artifact_limit_bytes': 32*1024**3},
         'benchmark_unchanged': 'same60s fixed-seed dataset, server capacity, latency curve, priming, streaming and token usage',
         'remaining_cases': cases, 'retained_valid_cells': 17,
         'new_script_sha256': {name: sha(ROOT / name) for name in ('runner.py', 'native_stack.py', 'continue_final.py')}})
    state = {'state': 'starting', 'started_at_utc': utc(), 'completed_windows': 17, 'expected_windows': 24,
             'continuation': 'final', 'preserved_short_attempts': 2, 'preserved_export_failure_attempts': 1}
    save(ROOT / 'checkpoint.json', state)
    stack = None
    try:
        existing = list((ROOT / 'batches').glob('*/window.json'))
        if len(existing) != 17 or any(json.loads(p.read_text(encoding='utf-8'))['state'] != 'complete' for p in existing):
            raise RuntimeError('expected exactly17 complete retained cells')
        stack = NativeStack(ROOT, capacity=512, base_name='native-stack-final')
        stack.start_dependencies()
        for c, arm in cases:
            run_arm(stack, c, arm, ROOT / 'inputs.jsonl', 14400, state)
            state['completed_windows'] += 1
            save(ROOT / 'checkpoint.json', state)
        state.update(state='complete', finished_at_utc=utc())
        with (ROOT / 'campaign-results.jsonl').open('w', encoding='utf-8') as stream:
            for p in sorted((ROOT / 'batches').glob('*/window.json')):
                stream.write(json.dumps(json.loads(p.read_text(encoding='utf-8')), ensure_ascii=False) + '\n')
    except Exception as exc:
        state.update(state='incomplete', failure=repr(exc), traceback=traceback.format_exc())
        print(json.dumps({'event': 'continuation_error', 'error': repr(exc)}), flush=True)
    finally:
        try:
            if stack is not None:
                stack.close()
            state['cleanup'] = 'owned service processes exited; semantic drain unverified'
        except Exception as exc:
            state.update(state='incomplete', cleanup_failure=repr(exc))
        state['finished_at_utc'] = utc()
        save(ROOT / 'checkpoint.json', state)
    return 0 if state['state'] == 'complete' else 1


if __name__ == '__main__':
    raise SystemExit(main())
