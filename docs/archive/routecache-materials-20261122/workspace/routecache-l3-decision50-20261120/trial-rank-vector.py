"""Compare full-fidelity L3 scheduling and transport changes under C64."""

from argparse import ArgumentParser
from pathlib import Path
import tarfile
import time

from profile_vector_live import summarize_vector
from trial_model_admission import Trial, matching_hits, tune


TMP = Path('/dev/shm')
PREFIX = 'routecache-decision50-6edb-'
DIRECT_SHA = 'fed9714ab9a775cae07837587fca02ac06f0870dc49bde2ecaff3c57dda34489'


class RankVectorTrial(Trial):
    def prepare(self, params, proof):
        folder, runner = super().prepare(params, proof)
        if self.patch.SCHEDULER_SHA == DIRECT_SHA:
            verify = runner.oldest_first_assert

            def verify_direct(pid, log):
                verify(pid, log)
                assert 'rerank direct decode active' in log.read_text(encoding='utf-8')
                proof['rank_direct_decode_active'] = True

            runner.oldest_first_assert = verify_direct
        return folder, runner


def load_ledger(file):
    rows = list(tune.records(file))
    by_input = {r['session']:r for r in rows}
    assert len(by_input) == len(rows)
    return by_input


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('mode', choices=('vector-identity','rank-direct'))
    cli.add_argument('binary', type=Path)
    cli.add_argument('--scheduler', type=Path)
    args = cli.parse_args()
    label = args.mode
    out = (TMP/(PREFIX+label)).resolve(strict=True)
    assert out.parent == TMP and out.name == PREFIX+label
    trial = RankVectorTrial(out)
    trial.state['arm_binary_sha256'] = {}
    if label == 'rank-direct':
        lib = args.scheduler.resolve(strict=True)
        assert tune.digest(lib) == DIRECT_SHA
        trial.state['reference_patch_sha256'] = trial.patch.SCHEDULER_SHA
        trial.patch.SCHEDULER, trial.patch.SCHEDULER_SHA = lib, DIRECT_SHA
        trial.state['patch_sha256'] = DIRECT_SHA
    else:
        assert args.scheduler is None
    parent = {'vector-identity':'vector-live','rank-direct':'vector-identity'}[label]
    assert tune.read(TMP/(PREFIX+parent)/'execution.safe.json')['status'] == 'finished'
    parent_rows = load_ledger(TMP/(PREFIX+parent)/f'{parent}-requests.safe.jsonl.gz')
    historical = load_ledger(tune.PATCHED/'c64-g-requests.safe.jsonl.gz')
    try:
        with trial.base.job_lock():
            trial.state.update(status='running', diagnostic_only=True, comparison_label=parent)
            trial.publish()
            trial.arm(label,120,args.binary.resolve(strict=True))
            trial.guard()
        summarize_vector(trial,label)
        candidate = trial.ledgers[label]
        trial.result['same_input_hits'] = matching_hits(parent_rows,candidate)
        trial.result['oldest_first_hits'] = matching_hits(historical,candidate)
        trial.result['same_input_performance'] = tune.paired(parent_rows,candidate,trial.analysis.stats)
        trial.state.update(status='finished',finished_unix=time.time(),loopback_ports_clean=True,
                           engine_identity_preserved=True)
        trial.publish()
        print('CANDIDATE_SCREEN_FINISHED',label,flush=True)
    except BaseException as exc:
        trial.state.update(status='failed',failure_type=type(exc).__name__,finished_unix=time.time())
        trial.publish()
        raise
    finally:
        with tarfile.open(out/'evidence.safe.tar.gz','x:gz',compresslevel=3) as archive:
            for name in ('execution.safe.json','results.safe.json','live-vector.safe.json',f'{label}-requests.safe.jsonl.gz'):
                file = out/name
                if file.is_file():
                    archive.add(file,arcname=name)


if __name__ == '__main__':
    main()
