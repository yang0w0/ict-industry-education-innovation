"""Find where the steady-state GPU4 scheduler loses wall time."""

import json
from pathlib import Path
import sys
import time

from trial_model_admission import Trial, tune


class RankLoopTrial(Trial):
    def prepare(self, params, proof):
        folder, runner = super().prepare(params, proof)
        entry = folder/'run.py'
        source = self.suite.replace_once(entry.read_text(encoding='utf-8'),
            '    x=start("reranker",patched_argv,cuda_env,cwd=patched_cwd)',
            '    x=start("reranker",patched_argv,cuda_env|{"RC_RANK_LOOP_FILE":str(folder/"rank-loop.tsv")},cwd=patched_cwd)')
        source = self.suite.replace_once(source,
            '        snapshot(folder,"before",hosts)',
            '        rank_clock(folder)\n        snapshot(folder,"before",hosts)')

        def rank_clock(path):
            before, wall, after = time.monotonic_ns(), time.time_ns(), time.monotonic_ns()
            self.suite.save(path/'rank-loop-clock.json',{'unix':wall,'mono':(before+after)//2,'bracket':after-before})

        hooks = {k:getattr(runner,k) for k in ('reranker_command','slot_context','warm_semantic_dependencies',
                                               'oldest_first_call','oldest_first_assert')}
        entry.write_text(source,encoding='utf-8')
        exec(compile(source,str(entry),'exec'),runner.__dict__)
        runner.__dict__.update(hooks,rank_clock=rank_clock)
        return folder, runner

    def summarize(self, label):
        folder = self.work/next(arm['folder'] for arm in self.state['arms'] if arm['name']==label)
        clock = tune.read(folder/'rank-loop-clock.json')
        assert clock['bracket'] < 1_000_000
        offset = clock['mono']-clock['unix']
        rows = self.ledgers[label].values()
        start,end = min(r['start'] for r in rows)+offset,max(r['end'] for r in rows)+offset
        windows = {str(i):[] for i in (1,2,3)}
        previous = None
        with (folder/'rank-loop.tsv').open(encoding='ascii') as stream:
            for line in stream:
                count,tokens,left,*values = map(int,line.split())
                enter, posted, planned, decode, returned, done = zip(values[::2],values[1::2])
                if tokens and start <= enter[0] < end:
                    assert count > 0 and enter[0] <= posted[0] <= planned[0] <= decode[0] <= returned[0] <= done[0]
                    phases = {'wakeup_to_prepare':(enter,posted),'build_batch':(posted,planned),
                              'prepare_decode':(planned,decode),'decode_and_sync':(decode,returned),
                              'publish_output':(returned,done)}
                    if previous and previous[0]:
                        phases['queue_between_with_running_slots'] = (previous[1],enter)
                    window = str(min(3,(enter[0]-start)//60_000_000_000+1))
                    windows[window].append({k:((b[0]-a[0])/1e6,(b[1]-a[1])/1e6) for k,(a,b) in phases.items()})
                previous = left,done
        compare = {}
        for window,batches in windows.items():
            assert batches
            phases = sorted({name for row in batches for name in row})
            compare[window] = {name:{'wall_ms':self.analysis.stats(row[name][0] for row in batches if name in row),
                                     'thread_running_ms':self.analysis.stats(row[name][1] for row in batches if name in row)}
                               for name in phases}
        self.suite.save(self.out/'rank-loop.safe.json',compare)


def main(binary,lib,sha):
    out = Path('/dev/shm/routecache-decision50-6edb-rank-loop').resolve(strict=True)
    assert out == Path('/dev/shm/routecache-decision50-6edb-rank-loop')
    assert tune.digest(lib) == sha
    trial = RankLoopTrial(out)
    trial.state['reference_patch_sha256'] = trial.patch.SCHEDULER_SHA
    trial.patch.SCHEDULER,trial.patch.SCHEDULER_SHA = lib,sha
    trial.state.update(arm_binary_sha256={},patch_sha256=sha)
    try:
        with trial.base.job_lock():
            trial.state.update(status='running',diagnostic_only=True)
            trial.publish()
            trial.arm('rank-loop',180,binary)
            trial.guard()
        trial.summarize('rank-loop')
        trial.state.update(status='finished',finished_unix=time.time())
        trial.publish()
        print('RANK_LOOP_TRACED',flush=True)
    except BaseException as exc:
        trial.state.update(status='failed',failure_type=type(exc).__name__,finished_unix=time.time())
        trial.publish()
        raise


if __name__ == '__main__':
    main(Path(sys.argv[1]).resolve(strict=True),Path(sys.argv[2]).resolve(strict=True),sys.argv[3])
