"""Finish seven cells after preserving two session-limited short attempts."""
import json
import traceback

from runner import ROOT, run_arm, save, sha, utc
from native_stack import NativeStack


def main():
    protocol = ROOT / 'protocol-continuation.json'
    if protocol.exists():
        raise RuntimeError('continuation already reserved')
    cases = [(512, 'l3')] + [(c, arm) for c in (1024, 2048, 4096) for arm in ('baseline', 'l3')]
    save(protocol, {'at_utc': utc(), 'schema': 'aiperf_session_cap_correction_v1',
         'cause': '--conversation-num also set profiling.sessions=14400, ending two runs before60s',
         'correction': 'replace --conversation-num14400 with --num-dataset-entries14400; dataset unchanged; no profiling session cap',
         'retained_attempts': ['attempts/c0512-l3', 'attempts/c1024-baseline'],
         'controlled_stop': 'pre-created c1024-l3 directory guard deliberately stopped dispatch; owned services closed normally',
         'unchanged_valid_cells': 17, 'remaining_cases': cases,
         'original_protocol': 'protocol.json', 'original_runner': 'attempts/initial-runner.py',
         'new_script_sha256': {name: sha(ROOT / name) for name in ('runner.py', 'native_stack.py', 'continue_sweep.py')}})
    state = {'state': 'starting', 'started_at_utc': utc(), 'completed_windows': 17, 'expected_windows': 24,
             'continuation': True, 'preserved_short_attempts': 2}
    save(ROOT / 'checkpoint.json', state)
    stack = None
    try:
        existing = list((ROOT / 'batches').glob('*/window.json'))
        if len(existing) != 17 or any(json.loads(p.read_text(encoding='utf-8'))['state'] != 'complete' for p in existing):
            raise RuntimeError('expected exactly17 complete retained cells')
        stack = NativeStack(ROOT, capacity=512, base_name='native-stack-continuation')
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
