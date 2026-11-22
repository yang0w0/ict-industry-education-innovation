"""Qualify one isolated candidate on the complete C64 600-second workload."""

from argparse import ArgumentParser
import json
from pathlib import Path
import re
import shutil
import tarfile
import time

from trial_model_admission import matching_hits
from trial_embedding_idle import EncoderTrial, IDLE_RANK_SHA
from trial_rank_vector import load_ledger, tune
from early_stop_monitor import ProfileStopped


OUTPUT_RESERVE_SHA = '6f66b02a9181943f5050fd62df99d8803bf32a4221c8caca110e990d1e75326e'
EARLY_VARIANTS = ('profile-facts','gpu-embed-facts','gpu-embed-index','gpu-embed-target-facts',
                  'gpu-embed-bounded-prediction')


class SerialIndexTrial(EncoderTrial):
    def prepare(self, params, proof):
        folder, runner = super().prepare(params, proof)
        entry = folder/'run.py'
        source = self.suite.replace_once(entry.read_text(encoding='utf-8'),
            '    request(vector+f"/collections/{collection}",{"vectors":{"size":512,"distance":"Cosine"}},method="PUT")',
            '    request(vector+f"/collections/{collection}",{"vectors":{"size":512,"distance":"Cosine"},'
            '"optimizers_config":{"max_optimization_threads":1}},method="PUT")\n'
            '    verify_serial_index(folder, vector, collection)')

        def verify_serial_index(path,vector,collection):
            state,_ = runner.request(vector+f'/collections/{collection}')
            cfg = json.loads(state)['result']['config']
            optimizer = cfg['optimizer_config']
            assert optimizer['max_optimization_threads'] == 1
            assert optimizer['indexing_threshold'] == 10_000 and cfg['params']['vectors']['size'] == 512
            self.suite.save(path/'qdrant-index-schedule.safe.json',
                             {'optimizer_config':optimizer,'hnsw_config':cfg['hnsw_config']})

        keep = {k:getattr(runner,k) for k in ('reranker_command','slot_context','warm_semantic_dependencies',
             'oldest_first_call','oldest_first_assert','rank_clock','certify_embedding_binary','certify_embedding_argv')}
        entry.write_text(source,encoding='utf-8')
        exec(compile(source,str(entry),'exec'),runner.__dict__)
        runner.__dict__.update(keep,verify_serial_index=verify_serial_index)
        return folder,runner


class EarlyStopTrial(SerialIndexTrial):
    def prepare(self, params, proof):
        from early_stop_monitor import profile

        folder, runner = super().prepare(params, proof)
        entry = folder/'run.py'
        source = entry.read_text(encoding='utf-8')
        calls = [(line, re.search(r'timeout=(\d+),check=False\)',line)) for line in source.splitlines()
                 if 'result=subprocess.run(command,cwd=root,env=env,stdout=log,stderr=subprocess.STDOUT,' in line]
        (line, match), = calls
        assert match is not None
        source = self.suite.replace_once(source,line,line.replace('subprocess.run(command,',
                    'profile_with_early_stop(command,folder=folder,receipt=receipt,'))
        keep = {k:getattr(runner,k) for k in ('reranker_command','slot_context','warm_semantic_dependencies',
                'oldest_first_call','oldest_first_assert','rank_clock','certify_embedding_binary',
                'certify_embedding_argv','verify_serial_index')}
        entry.write_text(source,encoding='utf-8')
        exec(compile(source,str(entry),'exec'),runner.__dict__)
        runner.__dict__.update(keep,profile_with_early_stop=profile)
        return folder,runner


class ReservedOutputTrial(EarlyStopTrial):
    def prepare(self, params, proof):
        folder, runner = super().prepare(params, proof)
        entry = folder/'run.py'
        args = ('"-m",root/"models"/"bge-small-zh-v1.5-f16.gguf","--port",19484,"--embedding",'
                '"--device","CUDA0","-ngl","all","--fit","off",*embedding_args')
        embed = f'    e=start("embedding",[cuda_bin,{args}],cuda_env,cwd=cuda_bin.parent)'
        replacement = (f'    encoder_argv,encoder_cwd=reserve_embedding(cuda_bin,[{args}])\n'
                       '    e=start("embedding",encoder_argv,cuda_env,cwd=encoder_cwd)')
        source = self.suite.replace_once(entry.read_text(encoding='utf-8'),embed,replacement)
        launch, clock = runner.oldest_first_call,runner.rank_clock

        def reserve_embedding(wrapper, args):
            app = wrapper.parent/'llama-b11175-cuda'/'llama-b11175'
            libc = wrapper.parent/'ubuntu24-runtime'/'root'/'usr'/'lib'/'x86_64-linux-gnu'
            return [libc/'ld-linux-x86-64.so.2','--library-path',f'{libc}:{app}:/usr/local/cuda/targets/x86_64-linux/lib',
                    '--preload',self.output_reserve,app/'llama-server',*args], app

        def reserve_rank(wrapper, args):
            argv, cwd = launch(wrapper, args)
            index = argv.index('--preload')+1
            argv[index] = f'{self.output_reserve}:{argv[index]}'
            return argv, cwd

        def check_reservations(path):
            capacity = {}
            for role,expected in (('embedding',512),('reranker',params.batch)):
                log = (path/f'{role}.log').read_text(encoding='utf-8')
                matches = re.findall(r'routecache encoder output reserved (\d+) tokens at startup \(pooling (\d+)\)',log)
                assert len(matches) == 1 and int(matches[0][0]) == expected
                assert int(matches[0][1]) == (2 if role == 'embedding' else 4)
                capacity[role] = expected
            self.suite.save(path/'encoder-reserve.safe.json',{'startup_token_capacity':capacity,'sha256':OUTPUT_RESERVE_SHA})
            clock(path)

        keep = {k:getattr(runner,k) for k in ('reranker_command','slot_context','warm_semantic_dependencies',
                'oldest_first_assert','certify_embedding_binary','certify_embedding_argv','verify_serial_index',
                'profile_with_early_stop')}
        entry.write_text(source,encoding='utf-8')
        exec(compile(source,str(entry),'exec'),runner.__dict__)
        runner.__dict__.update(keep,reserve_embedding=reserve_embedding,oldest_first_call=reserve_rank,
                               rank_clock=check_reservations)
        return folder,runner


def main(args):
    label = 'decision600'
    seconds = 600
    if args.early_stop:
        assert args.serial_index and args.variant in EARLY_VARIANTS
        scope_name = f'{args.variant}600'
        if args.rank_batch != 256:
            scope_name += f'-rank{args.rank_batch}'
        if args.reserve_output:
            scope_name += '-reserved'
        if args.attempt > 1:
            scope_name += f'-r{args.attempt}'
    else:
        scope_name = 'serial-index600-r2' if args.serial_index else 'acceptance600-r2'
    scope = Path('/dev/shm')/f'routecache-decision50-6edb-{scope_name}'
    assert scope.resolve(strict=True) == scope
    binary = args.gateway.resolve(strict=True)
    lib = args.scheduler.resolve(strict=True)
    assert tune.digest(binary) == args.gateway_sha256 and tune.digest(lib) == args.scheduler_sha256 == IDLE_RANK_SHA
    original = load_ledger(tune.PATCHED/'c64-g-requests.safe.jsonl.gz')
    direct = load_ledger(tune.PATCHED/'c64-d-requests.safe.jsonl.gz')
    trial_type = EarlyStopTrial if args.early_stop else (SerialIndexTrial if args.serial_index else EncoderTrial)
    if args.reserve_output:
        assert args.early_stop and args.variant.startswith('gpu-embed-')
        trial_type = ReservedOutputTrial
    trial = trial_type(scope)
    if args.reserve_output:
        trial.output_reserve = args.reserve_output.resolve(strict=True)
        assert tune.digest(trial.output_reserve) == OUTPUT_RESERVE_SHA
        trial.state['encoder_reserve_sha256'] = OUTPUT_RESERVE_SHA
    trial.patch.SCHEDULER, trial.patch.SCHEDULER_SHA = lib, args.scheduler_sha256
    trial.state.update(arm_binary_sha256={},patch_sha256=args.scheduler_sha256,
                       candidate=args.variant,profile_seconds=seconds,serial_index=args.serial_index,
                       early_stop_enabled=args.early_stop)
    try:
        with trial.base.job_lock():
            trial.state.update(status='running')
            trial.publish()
            params = tune.Params(batch=args.rank_batch,
                                 embedding='gpu4' if args.variant.startswith('gpu-embed-') else 'cpu')
            trial.arm(label,seconds,binary,params)
            trial.guard()
        proof = trial.state['arms'][0]['bge']['activation']
        working = trial.work/trial.state['arms'][0]['folder']
        assert 'memoryless encoder skips idle prompt snapshots' in (working/'reranker.log').read_text(encoding='utf-8')
        proof['rank_idle_snapshots_disabled'] = True
        trial.state['arms'][0]['embedding_idle_snapshot_proof'] = trial.summarize_lookup(label)
        if args.serial_index:
            qdrant_proof = working/'qdrant-index-schedule.safe.json'
            if not qdrant_proof.is_file():
                qdrant_proof = working.parent/'qdrant-index-schedule.safe.json'
            trial.state['arms'][0]['qdrant_index_schedule'] = tune.read(qdrant_proof)

        data = trial.result['arms'][label]
        now = trial.ledgers[label]
        comparison = matching_hits(original,now)
        decision = data['decision50']
        gates = {
            'valid_full_window': data['validated'] and data['native_clock']['peak'] == 64,
            'all_correct_outputs': data['quality'],
            'zero_rerank_timeouts': data['rerank_deadlines'] == 0,
            'all_true_decisions': decision['complete_true_decisions'] == decision['ingress_clock_n'] == len(now),
            'each_true_decision_within_50ms': decision['over_50ms'] == 0 and 0 <= decision['max_ns'] <= 50_000_000,
            'all_original_hits_preserved': comparison['lost_hits'] == comparison['reference_hits_outside_coverage'] == 0,
        }
        trial.result['against_historical_gateway'] = tune.paired(original,now,trial.analysis.stats)
        trial.result['against_historical_direct'] = tune.paired(direct,now,trial.analysis.stats)
        if args.serial_index:
            previous = scope.with_name('routecache-decision50-6edb-acceptance600-r2')
            assert tune.read(previous/'execution.safe.json')['status'] == 'finished'
            matched = load_ledger(previous/'decision600-requests.safe.jsonl.gz')
            trial.result['against_previous_600_hits'] = matching_hits(matched,now)
            trial.result['against_previous_600'] = tune.paired(matched,now,trial.analysis.stats)
        direct_pair = trial.result['against_historical_direct']
        p99left, p99right = (direct_pair[k]['ttft_ms']['p99'] for k in ('left','right'))
        tpotleft, tpotright = (direct_pair[k]['common_origin_tpot_ms']['mean'] for k in ('left','right'))
        trial.result['relative_to_historical_direct'] = {
            'ttft_p99_reduction_pct':100*(1-p99right/p99left),
            'common_origin_tpot_mean_reduction_pct':100*(1-tpotright/tpotleft),
        }
        trial.result['same_input_hits'] = comparison
        trial.result.update(formal_acceptance=all(gates.values()),decision50_gates=gates)
        trial.state.update(status='finished',finished_unix=time.time(),loopback_ports_clean=True,
                           engine_identity_preserved=True)
        trial.publish()
        print('DECISION600_VALIDATED',trial.result['formal_acceptance'],flush=True)
    except ProfileStopped:
        trial.guard()
        trial.result['decision50_gates'] = {'valid_full_window':False,'early_deadline_failure':True}
        trial.state['arms'][0]['phase'] = 'early_stop'
        trial.state.update(status='early_stopped',finished_unix=time.time(),loopback_ports_clean=True,
                           engine_identity_preserved=True)
        trial.publish()
        print('EARLY_STOP_VERIFIED',flush=True)
    except BaseException as error:
        trial.state.update(status='failed',failure_type=type(error).__name__,finished_unix=time.time())
        trial.publish()
        raise
    finally:
        if trial.state['arms']:
            folder = trial.state['arms'][0].get('folder')
            if folder:
                for name in ('early-stop.safe.json','encoder-reserve.safe.json'):
                    artifact = trial.work/folder/name
                    if artifact.is_file():
                        shutil.copyfile(artifact,scope/name)
        with tarfile.open(scope/'evidence.safe.tar.gz','x:gz',compresslevel=3) as archive:
            for name in ('execution.safe.json','results.safe.json','local-lookup.safe.json',
                         'early-stop.safe.json','encoder-reserve.safe.json',f'{label}-requests.safe.jsonl.gz'):
                path = scope/name
                if path.is_file():
                    archive.add(path,arcname=name)


if __name__ == '__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('variant',choices=('reuse-facts','stage1-postings','parallel-prediction',*EARLY_VARIANTS))
    cli.add_argument('gateway',type=Path)
    cli.add_argument('gateway_sha256')
    cli.add_argument('scheduler',type=Path)
    cli.add_argument('scheduler_sha256')
    cli.add_argument('--serial-index',action='store_true')
    cli.add_argument('--early-stop',action='store_true')
    cli.add_argument('--attempt',type=int,default=1)
    cli.add_argument('--rank-batch',type=int,choices=(256,512),default=256)
    cli.add_argument('--reserve-output',type=Path)
    main(cli.parse_args())
