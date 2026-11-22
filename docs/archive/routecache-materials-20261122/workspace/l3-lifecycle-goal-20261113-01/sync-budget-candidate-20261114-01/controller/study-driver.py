"""Only the signed controller's Job child may run this original-pool study."""
import argparse
import copy
import json
import os
from pathlib import Path
import shutil
import sys
import threading
import time
import traceback

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "controller-kernel"))
sys.path.insert(0, str(ROOT / "controller-kernel/support"))
from performance_contract import copy_fresh_bank,runtime_bank_fingerprint,bind_runtime_gateway
from sync_contract import bind_runtime_policy,runtime_arm_binding
from origin_load import origin_load
from partition_metrics import partition_metrics
from performance_runtime import stop_owned_process
from diagnostic_metrics import diagnostic_summary

from protocol import (check_bank_payloads, checked, full_request_tpot, read,
                      readiness, require, sha,bind_diagnostic_mode)

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'controller-kernel/support'))
from json_persistence import save


class Sampler:
    def __init__(self, out, dependencies, benchmark, client_module, terminals):
        self.out, self.dependencies, self.b, self.a = out, dependencies, benchmark, client_module
        self.terminals = terminals
        self.stop = threading.Event()
        self.error = None
        self.probes = {"attempted":0,"HTTP200":0,"HTTP_non200":0,"HTTP_exceptions":0}
        self.thread = threading.Thread(target=self.work)

    def work(self):
        import psutil
        import httpx
        try:
            with (self.out / 'process-samples.jsonl').open('x', encoding='utf-8') as stream, \
                    (self.out / 'lifecycle-observations.jsonl').open('x', encoding='utf-8') as life:
                last = 0
                while True:
                    candidates = {p.pid: role for role, p, _ in self.dependencies}
                    for p in psutil.process_iter(['name', 'cmdline']):
                        try:
                            if str(self.out) not in ' '.join(p.info['cmdline'] or []):
                                continue
                            role = {'gateway.exe': 'gateway', 'qdrant.exe': 'qdrant',
                                    'mock-backend.exe': 'mock', 'aiperf.exe': 'client', 'python.exe': 'client'}.get((p.info['name'] or '').lower())
                            if role:
                                candidates[p.pid] = role
                        except (psutil.NoSuchProcess, psutil.AccessDenied):
                            continue
                    sample = {'monotonic_ns': time.monotonic_ns(), 'unix': time.time(), 'processes': []}
                    for pid, role in candidates.items():
                        try:
                            p = psutil.Process(pid)
                            cpu, mem, io = p.cpu_times(), p.memory_info(), p.io_counters()
                            sample['processes'].append({'pid': pid, 'create_time': p.create_time(),
                                'role': role, 'cpu_seconds': cpu.user + cpu.system, 'rss_bytes': mem.rss,
                                'read_bytes': io.read_bytes, 'write_bytes': io.write_bytes})
                        except (psutil.NoSuchProcess, psutil.AccessDenied):
                            continue
                    for closed in list(self.terminals):
                        if (str(self.out) in closed['closure_path'] and closed.get('kernel_cpu_seconds') is not None
                                and closed.get('create_time') is not None
                                and not any(r['pid'] == closed['pid'] for r in sample['processes'])):
                            sample['processes'].append({'pid': closed['pid'], 'create_time': closed['create_time'],
                                'role': closed['role'], 'cpu_seconds': closed['kernel_cpu_seconds'], 'rss_bytes': 0,
                                'terminal_cpu_from_retained_handle': True})
                    stream.write(json.dumps(sample) + '\n')
                    stream.flush()
                    if time.monotonic() - last >= 1:
                        try:
                            self.probes["attempted"] += 1
                            with httpx.Client(trust_env=False, timeout=.2) as client:
                                response = client.get(self.a.h.BASE + '/debug/cache',
                                        headers={'Authorization': 'Bearer ' + self.a.h.KEY})
                                if response.status_code == 200:
                                    self.probes["HTTP200"] += 1
                                    value = response.json().get('semantic_l3', {})
                                    life.write(json.dumps({'unix': time.time(), 'monotonic_ns': time.monotonic_ns(),
                                        'lifecycle': value.get('lifecycle'), 'rpc': value.get('rpc'),
                                        'vectorwarm': {k: v for k, v in value.items() if k.startswith('vectorwarm_')}}) + '\n')
                                    life.flush()
                                else:
                                    self.probes["HTTP_non200"] += 1
                        except httpx.HTTPError:
                            self.probes["HTTP_exceptions"] += 1 # not a successful observation
                        last = time.monotonic()
                    if self.stop.wait(.5):
                        break
        except BaseException:
            self.error = traceback.format_exc()

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *unused):
        self.stop.set()
        self.thread.join(3)
        save(self.out / 'SAMPLER-PROBES.json', {'known_subset':self.probes, 'other_setup_health_metrics_calls':'UNKNOWN_NOT_IN_THIS_COUNTER', 'excluded_from_business_requests':True, 'thread_stopped':not self.thread.is_alive(), 'sampler_error':self.error})
        require(not self.thread.is_alive() and self.error is None, 'sampler failed: ' + str(self.error))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--claim', type=Path, required=True)
    args = parser.parse_args()
    claim = read(args.claim)
    import psutil
    parent = psutil.Process(os.getppid())
    require(parent.pid == claim['actor_pid'] and parent.create_time() == claim['actor_create_time'],
            'driver requires its actual signed-controller parent')
    require(os.environ.get('CACHE_891_TICKET_SHA') == claim['ticket_sha256'], 'driver ticket context missing')
    require(args.out.resolve() == Path(claim['output']).resolve()
            and args.out.resolve().is_relative_to((ROOT / 'runs').resolve()), 'driver output escape')
    import win32api, win32job
    require(win32job.IsProcessInJob(win32api.GetCurrentProcess(), None), 'driver not in owned kernel Job')
    binding, plan = read(ROOT / 'BINDINGS.json'), read(ROOT / 'PLAN.json')
    sys.path.insert(0, binding['legacy_root'])
    import benchlib as b
    a = b.a
    a.GATEWAY, a.MOCK = checked(binding['gateway']), checked(binding['mock'])
    a.AIPERF = checked(binding['aiperf'])
    require(a.CONCURRENCY == 32 and a.DURATION == 60 and a.GRACE == 120, 'legacy load protocol drift')
    output = args.out
    wall_end = claim['entry_wall'] + plan['limits']['wall_seconds'] - plan['limits']['return_reserve_seconds']
    mono_end = claim['entry_monotonic'] + plan['limits']['wall_seconds'] - plan['limits']['return_reserve_seconds']
    arm_end = wall_end
    arm_mono_end = mono_end
    dependencies, arms = [], []
    terminals = []
    initial_runtime_fingerprints = []
    result = {'status': 'FAIL', 'arms': arms, 'Reset_API_calls': 0, 'source': binding['source_zip_sha256'], 'comparison': 'SAME_BUILD_SYNC_BUDGET_ONLY'}
    original_close = a.close_owned
    original_popen=a.subprocess.Popen
    active_mode={'value':'off'}
    active_policy={'value':'CONTROL'}
    def mode_popen(argv,*pargs,**kwargs):
        if kwargs.get('env') is not None:
            info=bind_runtime_policy(argv,a.GATEWAY,plan,active_policy['value'],output,kwargs['env'])
            if info is not None:save(Path(info['path']).parent/'actual-start-binding.json',info)
        proc=original_popen(argv,*pargs,**kwargs)
        try:proc._cache_native_create_time=psutil.Process(proc.pid).create_time()
        except psutil.NoSuchProcess:proc._cache_native_create_time=None
        return proc
    a.subprocess.Popen=mode_popen

    def time_left():
        return min(wall_end-time.time(), arm_end-time.time(),
                   mono_end-time.monotonic(), arm_mono_end-time.monotonic())

    def close_owned(proc, log, path):
        def kernel_cpu(process):
            import win32process
            times=win32process.GetProcessTimes(process._handle)
            return (times['UserTime']+times['KernelTime'])/10**7
        closed=stop_owned_process(proc,log,path,a.h.owned.interrupt_owned_console,save,
            lambda pid:psutil.Process(pid).create_time(),kernel_cpu)
        terminals.append(closed)


    def start(folder, role, command, health, ports):
        # Existing start/copy helpers stay immutable; cap the HTTP startup here.
        import subprocess, httpx
        a.free_ports(ports)
        log = (folder / (role + '.log')).open('xb')
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith(('QDRANT__', 'LLAMA_ARG_'))}
        env.update(a.REQUIRED_ENVIRONMENT, GOMAXPROCS='4')
        proc = subprocess.Popen(command, cwd=folder, env=env, stdin=subprocess.DEVNULL,
                                stdout=log, stderr=subprocess.STDOUT, **a.h.owned.hidden_console())
        try:
            save(folder / (role + '-started.json'), {'pid': proc.pid, 'create_time': psutil.Process(proc.pid).create_time(),
                 'command': command, 'executable_sha256': sha(command[0])})
            end = min(time.time() + (45 if role == 'qdrant' else 90), wall_end, arm_end)
            with httpx.Client(trust_env=False, timeout=2) as client:
                while time.time() < end:
                    require(proc.poll() is None, role + ' exited before readiness')
                    try:
                        if client.get(health).status_code == 200:
                            return proc, log
                    except httpx.HTTPError:
                        pass
                    time.sleep(.2)
            raise TimeoutError(role + ' startup')
        except BaseException:
            close_owned(proc, log, folder / (role + '-closed.json'))
            raise

    def wait_index(gateway, expected, timeout=75):
        end = min(time.time() + timeout, wall_end, arm_end - 285)
        last = None
        while time.time() < end:
            last = readiness(gateway.stats(), expected,
                             gateway.config['cache']['l3']['eviction'].get('enabled', False))
            if last['admit_load']:
                save(gateway.folder / 'index-ready.json', last['index'])
                save(gateway.folder / 'vector-warm-settled.json', last)
                return
            if last['warm_result'] in ('timeout', 'error', 'invalid', 'incomplete', 'too_large', 'canceled'):
                break
            time.sleep(.2)
        save(gateway.folder / 'readiness-failure.json', last)
        raise TimeoutError('logical index/lifecycle plus actual successful warmup not ready')

    a.close_owned, b.start, a.Gateway.wait_index = close_owned, start, wait_index
    template = Path(binding['bank_template'])
    bank_manifest = read(checked(binding['bank_manifest']))
    try:
        # Hash the true initial bytes again while covered by the signed total budget.
        save(output / 'BUDGET.json', {'phase': 'initial-byte-preflight',
             'expires_unix': min(wall_end, claim['entry_wall'] + 120),
             'expires_monotonic': min(mono_end, claim['entry_monotonic'] + 120)})
        for record in binding['native_external_files'].values():
            checked(record)
            require(time_left() > 0, 'native dependency hash exceeded signed preflight budget')
        for relative, expected in bank_manifest.items():
            require(sha(template / relative) == expected, 'initial template drift: ' + relative)
            require(time_left() > 0, 'preflight exceeded total budget')
        save(output / 'BUDGET.json', {'phase': 'dependencies',
             'expires_unix': min(wall_end, time.time() + plan['shared_dependency_seconds_max']),
             'expires_monotonic': min(mono_end,time.monotonic()+plan['shared_dependency_seconds_max'])})
        for item in plan['dependencies']:
            command = [value.replace('<RUN>', str(output)) for value in item['command']]
            proc, log = start(output, item['role'], command, item['health'], item['ports'])
            dependencies.append((item['role'], proc, log))
        inputs, labels = checked(binding['public_inputs']), checked(binding['public_labels'])
        label_map = {row['session_id']: row for row in a.rows(labels)}
        for number, name in enumerate(plan['arm_order'], 1):
            policy,mode=runtime_arm_binding(plan,number-1)
            require(policy==name,'actual policy order drift')
            active_policy['value'],active_mode['value']=policy,mode
            arm_end = min(time.time() + plan['per_arm_seconds_max'], wall_end)
            arm_mono_end = min(time.monotonic()+plan['per_arm_seconds_max'],mono_end)
            save(output / 'BUDGET.json', {'phase': f'arm-{number}-{name}', 'expires_unix': arm_end,
                                        'expires_monotonic':arm_mono_end})
            require(time_left() >= 300, 'insufficient remaining load/cleanup budget; no next arm')
            arm = output / f'{number:02d}-{name}'
            arm.mkdir()
            q = qlog = None
            try:
                bank = arm / 'bank'
                copied = copy_fresh_bank(template, bank, bank_manifest, output, time_left)
                save(arm / 'initial-copy-sha256.json', {'files': copied, 'matched': True})
                b.qconfig(bank)
                q, qlog = b.start_q(bank)
                points = list(b.points(False))
                logical = check_bank_payloads(points, b.OWNER, time.time(), arm_end)
                fingerprint = runtime_bank_fingerprint(points)
                save(arm / 'initial-runtime-bank-fingerprint.json', fingerprint)
                initial_runtime_fingerprints.append(fingerprint['id_payload_sha256'])
                require(len(set(initial_runtime_fingerprints)) == 1, 'initial runtime bank fingerprints differ across arms')
                save(arm / 'logical-bank-readiness.json', logical)
                for source, filename in ((inputs, 'inputs.jsonl'), (labels, 'labels.jsonl')):
                    shutil.copyfile(source, arm / filename)
                config = read(checked(plan['configs'][name]))
                manifest = {'schema': 'joint90002-sync400-public-c32-v1', 'collection': b.COLLECTION,
                    'configs': {'gateway': config}, 'nodes': plan['nodes'], 'gateway_sha256': sha(a.GATEWAY),
                    'mock_sha256': sha(a.MOCK), 'aiperf_executable_sha256': sha(a.AIPERF),
                    'inputs_sha256': sha(inputs), 'labels_sha256': sha(labels),
                    'positive_queries_sha256': read(checked(binding['original_manifest']))['positive_queries_sha256'],
                    'partition': 'full', 'policy': name, 'diagnostic_mode': active_mode['value'],
                    'source_zip_sha256': binding['source_zip_sha256'], 'source_map_sha256': binding['source_map_sha256']}
                save(arm / 'manifest.json', manifest)
                require(time_left() >= 285, 'startup left insufficient fixed load/cleanup budget')
                with Sampler(arm, dependencies, b, a, terminals):
                    a.run_arm(arm, manifest, 'gateway')
                summary = a.analyze_arm(arm, 'gateway', label_map)
                rows = read(arm / 'gateway/requests-audited.json')
                logs = [json.loads(line) for line in (arm / 'gateway/instance/gateway.log').read_text(
                    encoding='utf-8-sig').splitlines() if line.strip().startswith('{')]
                origin = origin_load(read(arm/'gateway/backend-work-audited.json'),rows,logs)
                save(arm/'ORIGIN-LOAD.json',origin)
                save(arm/'PARTITION-METRICS.json',partition_metrics(rows))
                shutdown = [x for x in logs if x.get('msg') == 'semantic_shutdown_drained']
                diagnostic = diagnostic_summary(rows, logs, active_mode['value'], arm / 'gateway/instance/gateway.log')
                save(arm / 'DIAGNOSTIC-METRICS.json', diagnostic)
                life = summary['cache_after'].get('semantic_l3', {}).get('lifecycle')
                strict = bool(shutdown) and all(x.get('drain_budget_ms') == 8000
                    and x.get('elapsed_ms', 8001) <= 8000 and x.get('worker_joined') is True
                    and x.get('active_work_after_join') == x.get('pending_semantic_tasks') == 0
                    and x.get('profile_failures_during_drain', 0) == 0
                    and x.get('forced_cancel') is False for x in shutdown)
                runtime_checks = {'worker_joined_empty_within_8s': strict,
                    'diagnostics_remain_OFF': diagnostic['checks_pass'],
                    'maintenance_errors_zero': life is None or life.get('errors', 0) == 0,
                    'capacity_bounded': life is None or life.get('groups', 35001) <= 35000}
                save(arm / 'runtime-health.json', {'checks': runtime_checks,
                    'passed': all(runtime_checks.values()), 'eviction_deleted': bool(life and life.get('deleted_groups')),
                    'coverage_note': 'Actual load overlap/H/quota/L/heat must be checked; totals alone do not identify D/L/weights.'})
                extra = {'requests': len(rows), 'success': sum(x['success'] for x in rows),
                    'cancelled': sum(x.get('cancelled', False) for x in rows),
                    'HTTP_errors': sum(not x['success'] for x in rows),
                    'timeouts_observed_in_error_metadata':sum('timeout' in str(x.get('error','')).lower() for x in rows),
                    'receive_full_request_tpot': full_request_tpot(rows, 'receive_tpot_ms'),
                    'server_full_request_tpot': full_request_tpot(rows, 'mock_decode_wall_per_work_unit_ms'),
                    'tail_RPC_after_final_stats': 'UNKNOWN; gateway exits after structured semantic drain; no post-exit RPC endpoint',
                    'remote_CPU_by_lane': 'UNKNOWN; do not allocate CPU in RPC proportions',
                    'probes': 'Health/index/metrics/admin calls excluded from business request denominator',
                    'logical_initial_bank': logical, 'strict_shutdown': shutdown,
                    'cohort_counts': summary['groups']}
                save(arm / 'ADDITIONAL-METRICS.json', extra)
                row = {'arm': arm.name, 'policy': name,
                       'checks_pass': summary['all_checks_pass'] and all(runtime_checks.values()),
                       'requests': len(rows), 'success': extra['success'], 'lifecycle': life,
                       'diagnostic_mode': active_mode['value'], 'gateway_sha256': sha(a.GATEWAY),
                       'full_config_sha256': plan['configs'][name]['sha256']}
                arms.append(row)
                save(output / 'ARM-PROGRESS.json', result)
                require(row['checks_pass'], 'arm correctness/health failure; preserve and stop')
            finally:
                if q is not None:
                    close_owned(q, qlog, arm / 'bank/qdrant-closed.json')
            require(time_left() >= 0, 'arm exceeded signed sub-budget')
        arm_end = wall_end
        arm_mono_end = mono_end
        save(output / 'BUDGET.json', {'phase': 'recompute-and-dependency-close', 'expires_unix': wall_end,
                                    'expires_monotonic':mono_end})
        # This is the frozen old recomputation with only I/O-root and creation-key fixes.
        import subprocess
        process = subprocess.run([sys.executable, '-B', str(ROOT / 'measurement.py'), str(output),
                                  '--out', str(output / 'derived')], cwd=ROOT, check=False,
                                 timeout=max(1, time_left()), creationflags=subprocess.CREATE_NO_WINDOW)
        require(process.returncode == 0, 'complete native/CPU/ITL/RPS recomputation failed')
        result['status'] = 'COMPLETE'
    except BaseException:
        result['first_error'] = traceback.format_exc()
        raise
    finally:
        cleanup_errors = []
        for role, proc, log in reversed(dependencies):
            try:
                close_owned(proc, log, output / (role + '-closed.json'))
            except BaseException:
                cleanup_errors.append(traceback.format_exc())
        if cleanup_errors:
            result.update(status='FAIL_CLEANUP', cleanup_errors=cleanup_errors)
        result['finished_unix'] = time.time()
        save(output / 'DRIVER-RESULT.json', result)
    return 0 if result['status'] == 'COMPLETE' else 1


if __name__ == '__main__':
    raise SystemExit(main())
