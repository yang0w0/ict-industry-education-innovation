"""Measure queued tenth-request admission with fresh native vLLM headroom."""

from pathlib import Path
import sys
import tarfile
import time

from resume_replica_ab import ReplicaResume, tune


class NativeHeadroom(ReplicaResume):
    def prepare(self, params, proof):
        folder, runner = super().prepare(params, proof)
        verify_argv = runner.certify_embedding_argv

        def verify_ready_argv(process):
            runner.ready('http://127.0.0.1:19484/health', process)
            verify_argv(process)

        runner.certify_embedding_argv = verify_ready_argv
        return folder, runner

    def run(self, source):
        earlier = tune.read(source/'execution.safe.json')
        assert earlier['status'] in ('finished', 'failed')
        assert earlier['workload'] == self.manifest and earlier['origin_start'] == self.origins
        paired = tune.read(source/'results.safe.json')
        direct = source.with_name('measure')/'direct-requests.safe.jsonl.gz'
        control = source/'control-requests.safe.jsonl.gz'
        assert tune.digest(direct) == earlier['direct_reference']['ledger_sha256']
        for mode, ledger in (('direct', direct), ('control', control)):
            arm = paired['arms'][mode]
            assert arm['validated'] and arm['quality'] and arm['scheduled_seconds'] == 600
            self.ledgers[mode] = {r['session']:r for r in tune.records(ledger)}
            assert len(self.ledgers[mode]) == arm['completed']
        self.result.update(arms={mode:paired['arms'][mode] for mode in ('direct','control')},
                           paired={}, route_audit={}, unrun={})
        self.state['references'] = {'direct_ledger_sha256':tune.digest(direct),
            'control_ledger_sha256':tune.digest(control), 'control_receipt_sha256':tune.digest(source/'execution.safe.json'),
            'control_gateway_sha256':earlier['experiment_gateway_sha256']}
        self.state['native_headroom'] = {'native_waiting':0, 'max_steady_step_tokens':1024,
            'min_recent_steps':8, 'max_metric_age_s':2, 'total_limit':16, 'pending_limit_when_eligible':10}
        with self.base.job_lock():
            self.guard()
            self.state['status'] = 'running'
            self.publish()
            self.gateway('headroom')
            observed = self.audit('headroom','direct')
            rows = self.ledgers['headroom'].values()
            grants = [r['replica_trial_route'] for r in rows
                      if (r.get('replica_trial_route') or {}).get('extra_pending_granted')]
            for grant in grants:
                b = next(b for b in grant['backends'] if b['backend'] == grant['selected'])
                assert b['extra_prefill_eligible'] and b['native_small_step_delta'] >= 8
            observed['native_qualified_grants'] = len(grants)
            assert len(grants) == observed['counts'].get('extra_pending_granted',0)
            values = self.compare('headroom')
            values['candidate_exercised'] = bool(grants)
            values['accepted'] = values['accepted'] and values['candidate_exercised']
            self.result['route_audit']['headroom'] = observed
            self.result['paired']['headroom'] = values
            self.publish()
            self.guard()
            self.state.update(status='finished', finished_unix=time.time(), loopback_ports_clean=True,
                              engine_identity_preserved=True)
            self.publish()


if __name__ == '__main__':
    out, binary, curves = (Path(x).resolve(strict=True) for x in sys.argv[1:])
    assert out == Path('/dev/shm/routecache-first-token-ab-20261120-f19e/headroom-native-r2')
    try:
        trial = NativeHeadroom(out,binary,curves)
        trial.run(out.with_name('resume'))
    except BaseException as err:
        if 'trial' in locals():
            trial.state.update(status='failed',failure_type=type(err).__name__,finished_unix=time.time())
            trial.publish()
        raise
    finally:
        with tarfile.open(out/'results-evidence.safe.tar.gz','x:gz',compresslevel=3) as bundle:
            for f in sorted(out.glob('*.safe.*')):
                if f.name != 'results-evidence.safe.tar.gz' and f.suffix in ('.json','.gz'):
                    bundle.add(f,arcname=f.name)
    print('NATIVE_HEADROOM_FINISHED', flush=True)
