"""Compare one C64 gateway window with the verified full-on rewrite reference."""

import json
from pathlib import Path
import sys
import tarfile
import time


BASE = Path('/dev/shm/routecache-exact-rewrite-ab-20261120-r1')
PREVIOUS = BASE/'resume'
OUT = Path('/dev/shm/routecache-queue-wakeup-20261120/measure')
AGE50 = OUT.with_name('measure-age50')
sys.path.insert(0,str(BASE))
from run_exact_rewrite_ab_resume import RewriteTrial, tune


class QueueWakeTrial(RewriteTrial):
    def __init__(self,out,binary):
        super().__init__(out,binary)
        previous = tune.read(PREVIOUS/'execution.safe.json')
        assert previous['status']=='finished' and previous['engine_identity_preserved']
        assert previous['origin_start']==self.origins and previous['workload']==self.manifest
        assert all(a['config_sha256']==tune.digest(self.config) for a in previous['arms'])
        routing = tune.read(self.config)['routing']
        assert routing['max_concurrency_per_instance']==16 and routing['admission']['default']['max_waiting_requests']==9
        self.state['gateway_features']['pending_slot_wake'] = True
        if out==AGE50:
            self.state['gateway_features']['pending_slot_wake_min_wait_ms'] = 50
        self.state['reference'] = {'receipt_sha256':tune.digest(PREVIOUS/'execution.safe.json'),
            'gateway_binary_sha256':previous['experiment_gateway_sha256'],'root':str(PREVIOUS)}
        original = self.analysis.gateway_phases

        def collect(path):
            phases = original(path)
            with path.open(encoding='utf-8') as source:
                for line in source:
                    if not line.startswith('{'):
                        continue
                    row = json.loads(line)
                    rid = row.get('request_id')
                    if row.get('msg')!='request' or rid not in phases:
                        continue
                    if row.get('queue_pending_slot_wake'):
                        phases[rid]['queue_pending_slot_wake'] = True
                    if row.get('queue_redispatch_attempts') is not None:
                        phases[rid]['queue_redispatch_attempts'] = row['queue_redispatch_attempts']
            return phases

        self.analysis.gateway_phases = collect

    def prepare(self,params,proof):
        folder,runner = super().prepare(params,proof)
        entry = folder/'run.py'
        replace = self.suite.replace_once
        env = '    env["ROUTECACHE_EXACT_REWRITE"]="1"'
        source = replace(entry.read_text(encoding='utf-8'),env,env+'\n    env["ROUTECACHE_PENDING_SLOT_WAKE"]="1"')
        keep = {name:getattr(runner,name) for name in ('reranker_command','slot_context',
            'warm_semantic_dependencies','oldest_first_call','oldest_first_assert','rank_clock',
            'certify_embedding_binary','certify_embedding_argv','certify_rewrite_runtime','certify_rewrite_canary')}
        verify_rewrite = keep['certify_rewrite_runtime']

        def certify_runtime(process):
            verify_rewrite(process)
            env = (Path('/proc')/str(process.pid)/'environ').read_bytes().split(b'\x00')
            assert b'ROUTECACHE_PENDING_SLOT_WAKE=1' in env
            self.state['queue_wake_env_verified']=True
            self.publish()

        entry.write_text(source,encoding='utf-8')
        exec(compile(source,str(entry),'exec'),runner.__dict__)
        keep['certify_rewrite_runtime'] = certify_runtime
        runner.__dict__.update(keep)
        return folder,runner

    def run(self):
        reference = tune.read(PREVIOUS/'results.safe.json')
        previous = reference['arms']['gateway']
        direct = reference['arms']['direct']
        assert previous['validated'] and previous['quality'] and direct['validated'] and direct['quality']
        ledger_paths = (PREVIOUS/'gateway-requests.safe.jsonl.gz',BASE/'measure/direct-requests.safe.jsonl.gz')
        for path in ledger_paths:
            self.state['reference'][path.name]=tune.digest(path)
        before, d = ({r['session']:r for r in tune.records(path)} for path in ledger_paths)
        assert len(before)==previous['completed'] and len(d)==direct['completed']
        with self.base.job_lock():
            self.guard()
            self.state['status']='running'
            self.publish()
            self.arm('candidate',600,self.binary)
            g = self.ledgers['candidate']
            candidate = self.result['arms']['candidate']
            related = tune.paired(before,g,self.analysis.stats)
            compared = self.analysis.compare((d,direct),(g,candidate))
            common = {k for k in before.keys() & g.keys() if before[k]['origin'] and g[k]['origin']
                      and before[k]['complete'] and g[k]['complete']}

            def queue_stats(rows):
                values = [r.get('queue_wait_ms') or 0 for r in rows if r['origin']]
                return {'all_origins_ms':self.analysis.stats(values),
                        'queued_ms':self.analysis.stats(v for v in values if v>0),
                        'queued_over_50':sum(v>50 for v in values)}

            wake_rows = [r for r in g.values() if r.get('queue_pending_slot_wake')]
            assert all(r['origin'] for r in wake_rows)
            self.result['reference_arms'] = {'gateway':previous,'direct':direct}
            self.result['gateway_same_input'] = related
            self.result['against_direct'] = compared
            self.result['queue'] = {'previous_full':queue_stats(before.values()),'candidate_full':queue_stats(g.values()),
                                    'previous_matched':queue_stats(before[k] for k in common),
                                    'candidate_matched':queue_stats(g[k] for k in common),
                                    'pending_slot_wake_requests':len(wake_rows),
                                    'candidate_rewrites':sum(bool(r.get('request_rewrite')) for r in g.values())}
            self.guard()
            self.state.update(status='finished',finished_unix=time.time(),loopback_ports_clean=True,
                              engine_identity_preserved=True)
            self.publish()


if __name__=='__main__':
    out,binary = (Path(arg).resolve(strict=True) for arg in sys.argv[1:])
    assert out in (OUT,AGE50)
    try:
        trial = QueueWakeTrial(out,binary)
        trial.run()
    except BaseException as err:
        if 'trial' in locals():
            trial.state.update(status='failed',failure_type=type(err).__name__,finished_unix=time.time())
            trial.publish()
        raise
    finally:
        with tarfile.open(out/'results-evidence.safe.tar.gz','x:gz',compresslevel=3) as bundle:
            for path in sorted(out.glob('*.safe.*')):
                if path.name!= 'results-evidence.safe.tar.gz' and path.suffix in ('.json','.gz'):
                    bundle.add(path,arcname=path.name)
    print('PENDING_SLOT_WAKE_WINDOW_FINISHED',flush=True)
