"""Reuse the preserved direct arm and enable gateway observations explicitly."""

import json
import os
from pathlib import Path
import sys
import tarfile
import time

from run_replica_ab import ReplicaTrial, tune


class ReplicaResume(ReplicaTrial):
    def prepare(self, params, proof):
        folder, runner = super().prepare(params, proof)
        entry = folder/'run.py'
        replace = self.suite.replace_once
        env = '    env={k:v for k,v in os.environ.items() if not k.startswith("ROUTECACHE_")}'
        source = replace(entry.read_text(encoding='utf-8'), env,
            env+'\n    env.update({key:os.environ[key] for key in replica_env_keys})')
        source = replace(source, '    ready(gateway+"/readyz",g)',
                         '    ready(gateway+"/readyz",g)\n    certify_replica_runtime(g,folder)')
        source = replace(source, '        snapshot(folder,"before",hosts)',
                         '        certify_route_canary(folder)\n        snapshot(folder,"before",hosts)')
        keys = ('ROUTECACHE_REPLICA_TRIAL','ROUTECACHE_REPLICA_CURVES')

        def certify_runtime(gateway, work):
            env = (Path('/proc')/str(gateway.pid)/'environ').read_bytes().split(b'\x00')
            assert all(f'{k}={os.environ[k]}'.encode() in env for k in keys)
            self.suite.save(work/'replica-runtime.safe.json', {'pid':gateway.pid,
                'mode':os.environ[keys[0]], 'curve_sha256':tune.digest(self.curves)})

        def certify_canary(work):
            receipt = tune.read(work/'replica-runtime.safe.json')
            for line in (work/'gateway.log').open(encoding='utf-8'):
                if not line.startswith('{'):
                    continue
                row = json.loads(line)
                observed = row.get('replica_trial_route')
                if observed and observed.get('selected') and len(observed.get('backends', [])) == 4:
                    assert observed['mode'] == receipt['mode']
                    self.suite.save(work/'replica-runtime.safe.json', {**receipt, 'canary_trace':True})
                    return
            raise RuntimeError('gateway warm-up did not produce a four-replica route trace')

        saved = {name:getattr(runner,name) for name in ('reranker_command','slot_context',
            'warm_semantic_dependencies','oldest_first_call','oldest_first_assert','rank_clock',
            'certify_embedding_binary','certify_embedding_argv')}
        entry.write_text(source,encoding='utf-8')
        exec(compile(source,str(entry),'exec'),runner.__dict__)
        runner.__dict__.update(saved, replica_env_keys=keys, certify_replica_runtime=certify_runtime,
                               certify_route_canary=certify_canary)
        return folder,runner

    def resume(self, source):
        earlier = tune.read(source/'execution.safe.json')
        assert earlier['status'] == 'failed' and earlier['failure_type'] == 'AssertionError'
        assert earlier['workload'] == self.manifest and earlier['origin_start'] == self.origins
        assert earlier['experiment_gateway_sha256'] == tune.digest(self.binary)
        saved = tune.read(source/'results.safe.json')
        reference = saved['arms']['direct']
        assert reference['validated'] and reference['quality'] and reference['scheduled_seconds'] == 600
        direct = source/'direct-requests.safe.jsonl.gz'
        self.result.update(arms={'direct':reference}, paired={}, route_audit={}, unrun={})
        self.ledgers['direct'] = {r['session']:r for r in tune.records(direct)}
        self.state.update(direct_reference={'receipt_sha256':tune.digest(source/'execution.safe.json'),
            'ledger_sha256':tune.digest(direct), 'count':len(self.ledgers['direct']),
            'run_ownership':str(source)}, failure_recovery='fixture dropped test environment; control trace recaptured')
        with self.base.job_lock():
            self.guard()
            self.state['status'] = 'running'
            self.publish()
            self.gateway('control')
            assert self.result['arms']['control']['validated']
            observed = self.audit('control','direct')
            self.result['route_audit']['control'] = observed
            self.result['paired']['control'] = self.compare('control')
            self.publish()
            print('CONTROL_ROUTE_EVIDENCE',json.dumps(observed,separators=(',',':')),flush=True)
            for mode, field in (('score','tail_shadow_faster_admissible'),('headroom','tail_queue_entry_measured_headroom')):
                if not observed[field]:
                    self.result['unrun'][mode] = f'no supported opportunity in the control tail: {field}'
                    self.publish()
                    continue
                self.gateway(mode)
                self.result['route_audit'][mode] = self.audit(mode,'direct')
                self.result['paired'][mode] = self.compare(mode)
                self.publish()
            self.guard()
            self.state.update(status='finished',finished_unix=time.time(),loopback_ports_clean=True,
                              engine_identity_preserved=True)
            self.publish()


if __name__ == '__main__':
    out, binary, curves = (Path(x).resolve(strict=True) for x in sys.argv[1:])
    assert out == Path('/dev/shm/routecache-first-token-ab-20261120-f19e/resume')
    try:
        trial = ReplicaResume(out,binary,curves)
        trial.resume(out.with_name('measure'))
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
    print('REPLICA_SERIES_RECOVERED_FINISHED',flush=True)
