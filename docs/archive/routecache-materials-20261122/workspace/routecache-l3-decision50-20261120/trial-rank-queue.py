"""Validate an isolated scheduler change against the instrumented control."""

from argparse import ArgumentParser
from pathlib import Path
import tarfile
import time

from trial_rank_loop import RankLoopTrial, tune
from trial_model_admission import matching_hits
from trial_rank_vector import load_ledger


VARIANTS = {
    'rank-queue':'rerank bounded queue active',
    'rank-idle-cache':'memoryless encoder skips idle prompt snapshots',
}


class SchedulerTrial(RankLoopTrial):
    def prepare(self, params, proof):
        folder, runner = super().prepare(params, proof)
        verify = runner.oldest_first_assert

        def verify_loaded(pid, log):
            verify(pid,log)
            proof['scheduler_probe_log'] = str(log)

        runner.oldest_first_assert = verify_loaded
        return folder,runner


def main(binary,lib,checksum,label):
    scope = Path('/dev/shm')/f'routecache-decision50-6edb-{label}'
    prior = scope.with_name('routecache-decision50-6edb-rank-loop')
    assert scope.resolve(strict=True) == scope and prior.is_dir() and tune.digest(lib) == checksum
    assert tune.read(prior/'execution.safe.json')['status'] == 'finished'
    before = load_ledger(prior/'rank-loop-requests.safe.jsonl.gz')
    historical = load_ledger(tune.PATCHED/'c64-g-requests.safe.jsonl.gz')
    trial = SchedulerTrial(scope)
    trial.state['reference_patch_sha256'] = trial.patch.SCHEDULER_SHA
    trial.patch.SCHEDULER,trial.patch.SCHEDULER_SHA = lib,checksum
    trial.state.update(arm_binary_sha256={},patch_sha256=checksum)
    try:
        with trial.base.job_lock():
            trial.state.update(status='running',diagnostic_only=True)
            trial.publish()
            trial.arm(label,180,binary)
            trial.guard()
        proof = trial.state['arms'][0]['bge']['activation']
        log = Path(proof.pop('scheduler_probe_log'))
        assert VARIANTS[label] in log.read_text(encoding='utf-8'), 'scheduler variant was not used'
        proof['scheduler_variant_active'] = label
        trial.summarize(label)
        now = trial.ledgers[label]
        trial.result['same_input_hits'] = matching_hits(before,now)
        trial.result['oldest_first_hits'] = matching_hits(historical,now)
        trial.result['same_input_performance'] = tune.paired(before,now,trial.analysis.stats)
        trial.state.update(status='finished',finished_unix=time.time(),loopback_ports_clean=True,
                           engine_identity_preserved=True)
        trial.publish()
        print('RANK_SCHEDULER_SCREEN_FINISHED',label,flush=True)
    except BaseException as error:
        trial.state.update(status='failed',failure_type=type(error).__name__,finished_unix=time.time())
        trial.publish()
        raise
    finally:
        with tarfile.open(scope/'evidence.safe.tar.gz','x:gz',compresslevel=3) as archive:
            for name in ('execution.safe.json','results.safe.json','rank-loop.safe.json',f'{label}-requests.safe.jsonl.gz'):
                file = scope/name
                if file.is_file():
                    archive.add(file,arcname=name)


if __name__ == '__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('binary',type=Path)
    cli.add_argument('library',type=Path)
    cli.add_argument('sha256')
    cli.add_argument('--variant',choices=VARIANTS,default='rank-queue')
    args = cli.parse_args()
    main(args.binary.resolve(strict=True),args.library.resolve(strict=True),args.sha256,args.variant)
