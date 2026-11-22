"""Apply the memoryless encoder snapshot fix to CPU embedding and measure lookup CPU stages."""

import json
from argparse import ArgumentParser
from pathlib import Path
import tarfile
import time

from trial_model_admission import matching_hits
from trial_rank_loop import RankLoopTrial, tune
from trial_rank_vector import load_ledger


IDLE_RANK_SHA = '1c0b4304ad4e3bddd2b55185ba7007886c0e72a583281cdf886a65cdb23e01e1'
PHASES = {
    'prepare':('prepared_ns',None),
    'stage1':('planned_ns','prepared_ns'),
    'after_stage1_to_embedding':('embedding_start_ns','planned_ns'),
    'after_embedding_to_vector':('vector_start_ns','embedding_end_ns'),
    'hybrid_and_veto':('rank_start_ns','vector_end_ns'),
    'finalize':('finished_ns','rank_end_ns'),
}


class EncoderTrial(RankLoopTrial):
    def __init__(self, out):
        super().__init__(out)
        collect = self.analysis.gateway_phases

        def with_local_lookup(path):
            records = collect(path)
            with path.open(encoding='utf-8') as log:
                for line in log:
                    if line.startswith('{'):
                        row = json.loads(line)
                        if row.get('msg') == 'request' and row.get('request_id') in records:
                            local = (row.get('semantic_observation') or {}).get('local')
                            if local:
                                records[row['request_id']]['local_lookup'] = local
            return records

        self.analysis.gateway_phases = with_local_lookup

    def prepare(self, params, proof):
        folder, runner = super().prepare(params, proof)
        entry = folder/'run.py'
        original = '    embedding_args=["--host","127.0.0.1","--no-webui","-t","16","-tb","16","-c","4096","-np","16"]'
        dependency = 'cuda_bin' if params.embedding == 'gpu4' else 'llama'
        extra_args = ',"--no-cache-idle-slots"'
        if params.embedding == 'gpu4':
            # The CUDA ownership receipt is emitted at this log level.
            extra_args += ',"-lv","4"'
        source = self.suite.replace_once(entry.read_text(encoding='utf-8'),original,
            f'    certify_embedding_binary({dependency})\n'
            + original[:-1] + extra_args + ']')
        source = self.suite.replace_once(source,
            '    ready(embedding_service+"/health",e)',
            '    ready(embedding_service+"/health",e)\n    certify_embedding_argv(e)')

        def checked_help(binary):
            import subprocess
            help = subprocess.check_output([binary,'--help'],stderr=subprocess.STDOUT,text=True,timeout=20)
            assert '--no-cache-idle-slots' in help
            self.suite.save(folder/'embedding-snapshot-binary.safe.json',{'sha256':tune.digest(binary)})

        def checked_argv(process):
            items = (Path('/proc')/str(process.pid)/'cmdline').read_bytes().split(b'\0')
            assert b'--no-cache-idle-slots' in items and b'--embedding' in items
            path = folder/'embedding-snapshot-binary.safe.json'
            self.suite.save(path,{**tune.read(path),'idle_snapshots_disabled':True})

        keep = {key:getattr(runner,key) for key in ('reranker_command','slot_context','warm_semantic_dependencies',
                                                  'oldest_first_call','oldest_first_assert','rank_clock')}
        entry.write_text(source,encoding='utf-8')
        exec(compile(source,str(entry),'exec'),runner.__dict__)
        runner.__dict__.update(keep,certify_embedding_binary=checked_help,certify_embedding_argv=checked_argv)
        return folder,runner

    def summarize_lookup(self,label):
        folder = self.work/next(a['folder'] for a in self.state['arms'] if a['name'] == label)
        stats = self.analysis.stats
        stage_rows = [dict(),dict()]
        for row in self.ledgers[label].values():
            clocks = row.get('local_lookup')
            whole = row.get('semantic_decision_from_ingress_ns')
            if not clocks or type(whole) is not int:
                continue
            for name,(end,begin) in PHASES.items():
                if end not in clocks or (begin and begin not in clocks):
                    continue
                duration = (clocks[end]-clocks.get(begin,0))/1e6
                assert duration >= 0
                stage_rows[0].setdefault(name,[]).append(duration)
                if whole > 50_000_000:
                    stage_rows[1].setdefault(name,[]).append(duration)
        assert all(name in stage_rows[0] for name in PHASES)
        self.suite.save(self.out/'local-lookup.safe.json',
                         {label:{name:stats(samples) for name,samples in rows.items()}
                          for label,rows in zip(('all','over_50'),stage_rows)})
        return tune.read(folder.parent/'embedding-snapshot-binary.safe.json')


def main(binary,rank,label):
    scope = Path('/dev/shm')/f'routecache-decision50-6edb-{label}'
    control_label = {
        'embed-idle-cache':'rank-idle-cache',
        'reuse-facts':'embed-idle-cache',
        'stage1-postings':'reuse-facts',
        'parallel-prediction':'decision600',
    }[label]
    control_scope = 'acceptance600-r2' if control_label == 'decision600' else control_label
    before = scope.with_name(f'routecache-decision50-6edb-{control_scope}')
    assert scope.resolve(strict=True) == scope and tune.digest(rank) == IDLE_RANK_SHA
    previous = tune.read(before/'execution.safe.json')
    if label == 'reuse-facts' and previous['status'] == 'failed':
        assert previous['failure_type'] == 'FileNotFoundError'
        assert tune.read(before/'embedding-proof-recovered.safe.json')['idle_snapshots_disabled'] is True
        assert tune.read(before/'results.safe.json')['arms'][control_label]['validated'] is True
    else:
        assert previous['status'] == 'finished'
    control = load_ledger(before/f'{control_label}-requests.safe.jsonl.gz')
    historical = load_ledger(tune.PATCHED/'c64-g-requests.safe.jsonl.gz')
    trial = EncoderTrial(scope)
    trial.patch.SCHEDULER,trial.patch.SCHEDULER_SHA = rank,IDLE_RANK_SHA
    trial.state.update(arm_binary_sha256={},patch_sha256=IDLE_RANK_SHA)
    try:
        with trial.base.job_lock():
            trial.state.update(status='running',diagnostic_only=True)
            trial.publish()
            trial.arm(label,180,binary)
            trial.guard()
        trial.summarize(label)
        trial.state['arms'][0]['embedding_idle_snapshot_proof'] = trial.summarize_lookup(label)
        records = trial.ledgers[label]
        trial.result['same_input_hits'] = matching_hits(control,records)
        trial.result['oldest_first_hits'] = matching_hits(historical,records)
        trial.result['same_input_performance'] = tune.paired(control,records,trial.analysis.stats)
        trial.state.update(status='finished',finished_unix=time.time(),loopback_ports_clean=True,
                           engine_identity_preserved=True)
        trial.publish()
        print('ENCODER_SCREEN_FINISHED',label,flush=True)
    except BaseException as error:
        trial.state.update(status='failed',failure_type=type(error).__name__,finished_unix=time.time())
        trial.publish()
        raise
    finally:
        with tarfile.open(scope/'evidence.safe.tar.gz','x:gz',compresslevel=3) as archive:
            for name in ('execution.safe.json','results.safe.json','rank-loop.safe.json','local-lookup.safe.json',
                         f'{label}-requests.safe.jsonl.gz'):
                path = scope/name
                if path.is_file():
                    archive.add(path,arcname=name)


if __name__ == '__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('binary',type=Path)
    cli.add_argument('rank',type=Path)
    cli.add_argument('--variant',choices=('embed-idle-cache','reuse-facts','stage1-postings','parallel-prediction'),
                     default='embed-idle-cache')
    args = cli.parse_args()
    main(args.binary.resolve(strict=True),args.rank.resolve(strict=True),args.variant)
