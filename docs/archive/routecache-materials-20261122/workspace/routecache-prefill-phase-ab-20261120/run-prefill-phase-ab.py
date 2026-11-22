"""Run the phase-timing scoring arm on the frozen C64 workload."""

from collections import Counter
from pathlib import Path
import json
import sys
import tarfile
import time


ROOT = Path('/dev/shm/routecache-prefill-phase-ab-20261120')
PRIOR_TRIAL = ROOT.with_name('routecache-queue-wakeup-20261120')
WORK_TRIAL = ROOT.with_name('routecache-prefill-work-ab-20261120')
MODE = 'prefill_phase'
sys.path.insert(0, str(PRIOR_TRIAL))
from run_queue_wakeup import QueueWakeTrial, RewriteTrial, tune


class PrefillPhaseTrial(QueueWakeTrial):
    def __init__(self, out, binary, curves, model):
        super().__init__(out, binary)
        self.curves = curves
        self.model = model
        fitted = tune.read(model)
        self.risk_ms, self.min_gap_ms = fitted['risk_ms'], fitted['min_gap_ms']
        self.state['gateway_features'].pop('pending_slot_wake')
        self.state['gateway_features']['replica_trial'] = MODE
        self.state['prefill_curves_sha256'] = tune.digest(curves)
        self.state['phase_model_sha256'] = tune.digest(model)
        self.state['phase_fit_sha256'] = tune.digest(ROOT / 'phase-fit.safe.json')

    def prepare(self, params, proof):
        folder, runner = RewriteTrial.prepare(self, params, proof)
        entry = folder / 'run.py'
        env = '    env["ROUTECACHE_EXACT_REWRITE"]="1"'
        source = self.suite.replace_once(entry.read_text(encoding='utf-8'), env,
            env + f'\n    env["ROUTECACHE_REPLICA_TRIAL"]={MODE!r}'
                + f'\n    env["ROUTECACHE_REPLICA_CURVES"]={str(self.curves)!r}'
                + f'\n    env["ROUTECACHE_REPLICA_PHASE_MODEL"]={str(self.model)!r}')
        keep = {name: getattr(runner, name) for name in ('reranker_command', 'slot_context',
            'warm_semantic_dependencies', 'oldest_first_call', 'oldest_first_assert', 'rank_clock',
            'certify_embedding_binary', 'certify_embedding_argv', 'certify_rewrite_runtime', 'certify_rewrite_canary')}
        def certify_runtime(process):
            env = (Path('/proc') / str(process.pid) / 'environ').read_bytes().split(b'\x00')
            assert b'ROUTECACHE_EXACT_REWRITE=1' in env
            assert f'ROUTECACHE_REPLICA_TRIAL={MODE}'.encode() in env
            assert f'ROUTECACHE_REPLICA_CURVES={self.curves}'.encode() in env
            assert f'ROUTECACHE_REPLICA_PHASE_MODEL={self.model}'.encode() in env
            assert b'ROUTECACHE_PENDING_SLOT_WAKE=1' not in env
            assert self.state['prefill_curves_sha256'] == tune.digest(self.curves)
            assert self.state['phase_model_sha256'] == tune.digest(self.model)
            self.state['prefill_phase_env_verified'] = True
            self.publish()
            print('prefill phase mode verified', flush=True)

        entry.write_text(source, encoding='utf-8')
        exec(compile(source, str(entry), 'exec'), runner.__dict__)
        keep['certify_rewrite_runtime'] = certify_runtime
        runner.__dict__.update(keep)
        return folder, runner

    def arm(self, name, seconds, binary):
        super().arm(name, seconds, binary)
        job = next(job for job in self.state['arms'] if job['name'] == name)
        folder = self.out / 'work' / job['folder']
        ledger = self.ledgers[name]
        origins = {sid for sid, row in ledger.items() if row['origin']}
        tail_threshold = self.result['arms'][name]['ttft_ms']['p99']
        by_request = {}
        with (folder / 'aiperf' / 'profile_export.jsonl').open(encoding='utf-8') as source:
            for row in map(json.loads, source):
                meta = row['metadata']
                sid = meta['conversation_id']
                if meta.get('benchmark_phase') != 'profiling' or sid not in origins:
                    continue
                headers = {key.lower(): value for key, value in row['trace_data']['response_headers'].items()}
                req = headers['x-request-id']
                assert req not in by_request
                by_request[req] = sid
        count = Counter()
        errors = {'phase': [], 'binned': [], 'phase_tail': [], 'binned_tail': []}
        seen = set()
        with (folder / 'gateway.log').open(encoding='utf-8') as source:
            for line in source:
                if not line.startswith('{'):
                    continue
                row = json.loads(line)
                sid = by_request.get(row.get('request_id'))
                if sid is None or row.get('msg') != 'request':
                    continue
                assert sid not in seen
                seen.add(sid)
                trace = row['replica_trial_route']
                assert trace['mode'] == MODE and trace['selected'] == row['backend_id']
                assert 1 <= trace['granted_inflight'] <= 16 and 1 <= trace['granted_pending_first_token'] <= 9
                assert not trace['extra_pending_granted'] and not row.get('queue_pending_slot_wake')
                candidates = {backend['backend']: backend for backend in trace['backends']}
                assert len(candidates) == 4
                count['positive_prompt_work_observations'] += any(b.get('pending_prompt_work_tokens', 0) > 0 for b in candidates.values())
                count['multiple_eligible'] += sum(b['eligible'] for b in candidates.values()) > 1
                chosen = candidates[trace['selected']]
                if chosen.get('phase_fitted') and chosen.get('binned_p50_ms', 0) > 0:
                    actual = ledger[sid]['upstream_first_visible_ttft_ms']
                    phase_error = abs(actual - chosen['curve_p50_ms'])
                    binned_error = abs(actual - chosen['binned_p50_ms'])
                    errors['phase'].append(phase_error)
                    errors['binned'].append(binned_error)
                    if ledger[sid]['ttft_ms'] >= tail_threshold:
                        errors['phase_tail'].append(phase_error)
                        errors['binned_tail'].append(binned_error)
                faster = trace.get('faster_eligible_peer')
                if faster:
                    peer = candidates[faster]
                    base = candidates[trace['standard_preferred']]
                    assert peer['eligible'] and peer['phase_fitted'] and base['phase_fitted']
                    assert base['curve_p75_ms'] >= self.risk_ms and base['curve_p50_ms'] - peer['curve_p75_ms'] >= self.min_gap_ms
                    assert peer['curve_mean_tpot_ms'] <= base['curve_mean_tpot_ms'] + 2
                    count['faster_peer'] += 1
                    count['applied_faster_peer'] += trace['selected'] == faster
        assert seen == origins and count['positive_prompt_work_observations'] > 0 and errors['phase']
        self.result['prefill_phase_route'] = {'origin_rows': len(seen), **count,
            'abs_prediction_errors_ms': {key: self.analysis.stats(values) for key, values in errors.items()}}
        print('PREFILL_PHASE_AUDIT', json.dumps(self.result['prefill_phase_route'], separators=(',', ':')), flush=True)


if __name__ == '__main__':
    out, binary, curves, model = (Path(arg).resolve(strict=True) for arg in sys.argv[1:])
    assert out == ROOT / 'measure' and curves == WORK_TRIAL / 'prefill-curves.safe.json'
    assert model == ROOT / 'phase-model.safe.json'
    try:
        trial = PrefillPhaseTrial(out, binary, curves, model)
        trial.run()
    except BaseException as error:
        if 'trial' in locals():
            trial.state.update(status='failed', failure_type=type(error).__name__, finished_unix=time.time())
            trial.publish()
        raise
    finally:
        with tarfile.open(out / 'results-evidence.safe.tar.gz', 'x:gz', compresslevel=3) as bundle:
            for path in sorted(out.glob('*.safe.*')):
                if path.name != 'results-evidence.safe.tar.gz' and path.suffix in ('.json', '.gz'):
                    bundle.add(path, arcname=path.name)
    print('PREFILL_PHASE_WINDOW_FINISHED', flush=True)
