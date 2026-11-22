"""Repeat both4096 arms with a bounded parsed-record callback count."""
import json
import traceback

from runner import ROOT, run_arm, save, sha, utc
from native_stack import NativeStack


def main():
    protocol = ROOT / 'protocol-record-limit.json'
    if protocol.exists():
        raise RuntimeError('record-limit retry already reserved')
    save(protocol, {'at_utc': utc(), 'schema': 'aiperf_record_callback_limit_v1',
         'preceding_protocol': 'protocol-final.json', 'retained_valid_cells': 22,
         'cases': [[4096, 'baseline'], [4096, 'l3']],
         'retained_memory_failure': 'attempts/c4096-l3-memory',
         'retained_superseded_baseline': 'attempts/c4096-baseline-unbounded',
         'failure': 'host available memory3.916GiB crossed controller4GiB floor after56.46s profiling; incomplete attempt retained',
         'client_change': {'AIPERF_ZMQ_PULL_MAX_CONCURRENCY': 1024},
         'boundary': 'limits concurrent parsed callbacks only; installed ZMQ HWM remains0/unlimited, so no claim of bounded end-to-end queue memory; full record reconciliation required',
         'unchanged': '4096closed-loop concurrency,60s,dataset,Mock/Gateway capacity,latency curve,models,priming,raw outputs,4GiB host floor,120s request timeout,420s outer bound',
         'script_sha256': {name: sha(ROOT / name) for name in ('runner.py', 'native_stack.py', 'retry4096.py')}})
    state = {'state': 'starting', 'started_at_utc': utc(), 'completed_windows': 22, 'expected_windows': 24,
             'continuation': 'record_callback_limit', 'preserved_short_attempts': 2,
             'preserved_export_failure_attempts': 1, 'preserved_memory_failures': 1,
             'superseded_valid_baselines': 1}
    save(ROOT / 'checkpoint.json', state)
    stack = None
    try:
        existing = list((ROOT / 'batches').glob('*/window.json'))
        if len(existing) != 22 or any(json.loads(p.read_text(encoding='utf-8'))['state'] != 'complete' for p in existing):
            raise RuntimeError('expected exactly22 complete retained cells')
        stack = NativeStack(ROOT, capacity=4096, base_name='native-stack-recordlimit')
        stack.start_dependencies()
        for arm in ('baseline', 'l3'):
            run_arm(stack, 4096, arm, ROOT / 'inputs.jsonl', 14400, state, pull_max_concurrency=1024)
            state['completed_windows'] += 1
            save(ROOT / 'checkpoint.json', state)
        state.update(state='complete', finished_at_utc=utc())
        with (ROOT / 'campaign-results.jsonl').open('w', encoding='utf-8') as stream:
            for p in sorted((ROOT / 'batches').glob('*/window.json')):
                stream.write(json.dumps(json.loads(p.read_text(encoding='utf-8')), ensure_ascii=False) + '\n')
    except Exception as exc:
        state.update(state='incomplete', failure=repr(exc), traceback=traceback.format_exc())
        print(json.dumps({'event': 'retry_error', 'error': repr(exc)}), flush=True)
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
