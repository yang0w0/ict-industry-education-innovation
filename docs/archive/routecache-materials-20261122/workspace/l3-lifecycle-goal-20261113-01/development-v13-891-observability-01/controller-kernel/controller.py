"""Explicit inspect/run/finalize entry. Only run with a fresh coordinator ticket starts work."""
import time
ENTRY_WALL, ENTRY_MONO = time.time(), time.monotonic()
import argparse
import ctypes
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import sys
import traceback

from protocol import OWNER, SIGNER, checked, read, require, sha, validate_ticket, verify_package

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'support'))
from json_persistence import persist_result, save
from runtime_safety import Budget, exhaust_cleanup


def verify_registration(binding, context, phase):
    """Read-only coordinator register, immutable from admission through actual return."""
    require(phase in ('entry','running','finalize'),'unknown registration phase')
    descriptor=binding.get('coordinator_registration')
    require(descriptor and context,'coordinator registration/context required')
    path=Path(descriptor['path'])
    require(path.resolve() not in {Path(p).resolve() for p in binding['lease_paths']},
            'coordinator registration incorrectly classified as peer')
    require(sha(path)==context['registration_sha256'],'coordinator registration changed or withdrawn')
    registry=read(path)
    require(registry.get('state')==descriptor['states'][phase]=='GRANTED',
            'coordinator registration not granted in '+phase)
    grant=Path(context['grant_path'])
    require(sha(grant)==context['ticket_sha256'],'external signed grant SHA changed')
    ticket=read(grant)
    require(ticket.get('state')=='GRANTED','grant withdrawn')
    for field,want in (('granted_by_thread',SIGNER),('owner_thread',OWNER),
            ('run_id',context['run_id']),('owner',context['owner']),
            ('nonce',context['nonce']),('ticket_id',context['ticket_id'])):
        require(ticket.get(field)==want and isinstance(want,str) and bool(want),
                'wrong signed grant '+field)
    for field,want in (('granted_by_thread',SIGNER),('owner_thread',OWNER),
            ('owner',context['owner']),('ticket_id',context['ticket_id']),
            ('grant_sha256',context['ticket_sha256'])):
        require(registry.get(field)==want,'wrong coordinator registration '+field)
    require(context['owner']==context['run_id']
            and registry.get('run_id',registry.get('owner'))==context['run_id'],'wrong registered run_id')
    require(Path(registry.get('grant','')).resolve()==grant.resolve(),'wrong registered grant path')
    if 'nonce' in registry:require(registry['nonce']==context['nonce'],'wrong registered nonce')
    # Re-read after validation; never accept a torn read or a concurrent replacement.
    require(sha(path)==context['registration_sha256'] and sha(grant)==context['ticket_sha256'],
            'registration/grant changed during validation')
    return {'path':str(path),'sha256':context['registration_sha256'],'state':registry['state'],'phase':phase,
            'grant':str(grant),'grant_sha256':context['ticket_sha256'],'ticket_id':context['ticket_id']}


def registration_context(binding,ticket,grant,ticket_sha):
    context={'registration_sha256':sha(Path(binding['coordinator_registration']['path'])),
        'grant_path':str(Path(grant).resolve()),'ticket_sha256':ticket_sha,
        **{k:ticket.get(k) for k in ('owner','run_id','nonce','ticket_id')}}
    verify_registration(binding,context,'entry')
    return context


def leases(binding, active=False, run_id=None, ticket_context=None, phase='entry'):
    rows = []
    if binding.get('coordinator_registration'):
        rows.append(verify_registration(binding,ticket_context,phase))
    idle = {'RELEASED', 'IDLE', 'NOT_RUN', 'REQUESTED', 'READY',
            'WAITING_FOR_GRANTED_HANDOFF', 'READY_FOR_REVIEW_NOT_AUTHORIZED'}
    for value in binding['lease_paths']:
        path = Path(value)
        if not path.exists():
            rows.append({'path': str(path), 'state': 'ABSENT'})
            continue
        entry = read(path)
        local=path.resolve()==Path(binding['root_lease']).resolve()
        own = (active and local and entry.get('state')=='ACTIVE'
               and entry.get('run_id') == run_id and entry.get('pid') == os.getpid())
        if own and ticket_context:
            own=(entry.get('thread_id')==OWNER and entry.get('ticket_sha256')==ticket_context['ticket_sha256'])
        if phase=='finalize' and local and ticket_context:
            own=(entry.get('state')=='HELD_FOR_CONTROLLER_EXIT' and entry.get('thread_id')==OWNER
                 and entry.get('ticket_sha256')==ticket_context['ticket_sha256']
                 and entry.get('run_id')==ticket_context['run_id']
                 and entry.get('pid')==ticket_context['actor_pid']
                 and entry.get('create_time')==ticket_context['actor_create_time'])
        require(own or (entry.get('state') in idle
                        and (entry.get('state') == 'RELEASED' or not entry.get('pid'))),
                'unreturned peer lease: ' + str(path))
        rows.append({'path': str(path), 'sha256': sha(path), 'state': entry.get('state')})
    return rows


def passive_resources(plan, run=False):
    import psutil
    usage, memory = shutil.disk_usage(ROOT), psutil.virtual_memory()
    limits = plan['limits']
    need = (limits['disk_increment_mib'] + limits['shared_free_reserve_mib']
            + limits['return_free_reserve_mib']) * 1024**2
    data = {'disk_free_bytes': usage.free, 'disk_required_bytes': need,
            'disk_budget_pass': usage.free >= need,
            'memory_available_bytes': memory.available,
            'memory_required_bytes': (limits['job_private_commit_mib'] + 4096) * 1024**2,
            'affinity_available': psutil.Process().cpu_affinity(),
            'bank_per_copy_logical_bytes': plan['bank_copy_logical_bytes'],
            'bank_retained_copies': len(plan['arm_order']),
            'logical_not_physical_allocation': True}
    if run:
        require(data['disk_budget_pass'], 'insufficient disk including all retained copies/reserves')
        require(memory.available >= data['memory_required_bytes'], 'insufficient memory reserve')
        require(len(data['affinity_available']) >= limits['cores'], 'insufficient CPU affinity')
    return data


def free_ports(ports):
    for port in ports:
        with socket.socket() as s:
            s.bind(('127.0.0.1', port))


def require_no_foreign_heavy():
    import psutil
    heavy = {'go.exe', 'compile.exe', 'link.exe', 'gcc.exe', 'gateway.exe',
             'mock-backend.exe', 'qdrant.exe', 'aiperf.exe', 'llama-server.exe'}
    bad = []
    for process in psutil.process_iter(['pid', 'name', 'cmdline']):
        try:
            info = process.info
            if info['pid'] == os.getpid():
                continue
            name, command = (info['name'] or '').lower(), ' '.join(info['cmdline'] or []).lower()
            if name in heavy or (name in ('python.exe', 'pythonw.exe')
                                 and any(x in command for x in ('aiperf profile', 'study_driver.py', 'mock_judge.py'))):
                bad.append(info)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            if (process.info.get('name') or '').lower() in heavy:
                bad.append({'pid': process.pid, 'identity': 'UNKNOWN'})
    require(not bad, 'foreign heavy/native activity: ' + str(bad))
    return True


def publish(binding, value):
    save(Path(binding['root_lease']), value)
    save(ROOT / 'performance-window.json', value)


def claim_once(ticket, ticket_sha, out, manifest_sha, ticket_context=None):
    directory = ROOT / 'claims'
    directory.mkdir(exist_ok=True)
    nonce = hashlib.sha256(ticket['nonce'].encode()).hexdigest()
    path = directory / (nonce + '.json')
    import psutil
    value = {'ticket_sha256': ticket_sha, 'nonce': ticket['nonce'], 'run_id': ticket['run_id'],
             'owner_thread': OWNER, 'package_manifest_sha256': manifest_sha,
             'actor_pid': os.getpid(), 'actor_create_time': psutil.Process().create_time(),
             'output': str(out), 'claimed_unix': time.time(),
             'entry_wall': ENTRY_WALL, 'entry_monotonic': ENTRY_MONO}
    if ticket_context:value['ticket_context']=dict(ticket_context,actor_pid=value['actor_pid'],
                                                  actor_create_time=value['actor_create_time'])
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
    return path, value


def run(args):
    began = ENTRY_WALL
    require(args.grant is not None and args.grant_sha256, 'explicit grant and SHA required')
    binding, plan, gates = verify_package(ROOT, hash_bank=False)
    complete_status=plan.get('complete_status','MEASURED_ENGINEERING_ABBA')
    require(sha(args.grant) == args.grant_sha256, 'actual ticket SHA mismatch')
    ticket, request = read(args.grant), read(ROOT / 'NATIVE-TICKET-REQUEST.json')
    validate_ticket(ticket, request, ROOT, time.time())
    budget = Budget(ENTRY_WALL, ENTRY_MONO, plan['limits']['wall_seconds'], ticket['expires_unix'])
    require(budget.remaining() > plan['limits']['return_reserve_seconds'], 'entry budget already exhausted')
    context=registration_context(binding,ticket,args.grant,args.grant_sha256) if binding.get('coordinator_registration') else None
    previous = leases(binding,ticket_context=context)
    resources = passive_resources(plan, run=True)
    require_no_foreign_heavy()
    free_ports(plan['ports'])
    out = ROOT / 'runs' / request['run_id']
    require(not out.exists(), 'run output already exists; do not retry/overwrite')
    claim_path, claim = claim_once(ticket, args.grant_sha256, out, sha(ROOT / 'FILES-SHA256.json'),context)
    context=claim.get('ticket_context')
    out.mkdir(parents=True, exist_ok=False)
    (out / 'logs').mkdir()
    save(out / 'CLAIM.json', claim)
    env = {k: v for k, v in os.environ.items()
           if not k.upper().startswith(('QDRANT__', 'LLAMA_ARG_'))}
    env.update(PYTHONDONTWRITEBYTECODE='1', PYTHONUTF8='1', PYTHONIOENCODING='utf-8',
               PYTHONNOUSERSITE='1', NO_PROXY='127.0.0.1,localhost,::1',
               HF_HUB_OFFLINE='1', GOMAXPROCS='4', CACHE_891_CLAIM=str(claim_path),
               CACHE_891_TICKET_SHA=args.grant_sha256)
    result = {'status': 'FAIL', 'scope': request['scope'], 'run_id': request['run_id'],
              'source_zip_sha256': binding['source_zip_sha256'], 'binaries': binding['binaries'],
              'ticket_sha256': args.grant_sha256, 'package_manifest_sha256': sha(ROOT / 'FILES-SHA256.json'),
              'plan_sha256': sha(ROOT / 'PLAN.json'), 'began_unix': began, 'gates': gates,
              'budget_origin': {'wall_start': ENTRY_WALL, 'mono_start': ENTRY_MONO,
                  'seconds': plan['limits']['wall_seconds'], 'wall_expiry': ticket['expires_unix']},
              'resources_before': resources, 'leases_before': previous,
              'controller_native_start_count': 0, 'goal_complete': False, 'adoption': 'NONE',
              'coordinator_registration_context':context}
    engine = None
    try:
        from owned_job import Engine
        def monitor_guard():
            leases(binding, True, request['run_id'],context,'running')
            budget_file = out / 'BUDGET.json'
            if budget_file.exists():
                phase = read(budget_file)
                require(time.time() < phase['expires_unix'] and time.monotonic() < phase['expires_monotonic'],
                        'driver phase/arm monotonic/wall budget exceeded')
        engine = Engine(ROOT, out, env, ticket['expires_unix'], plan['limits'],
                        monitor_guard, budget=budget)
        publish(binding, {'state': 'ACTIVE', 'thread_id': OWNER, 'run_id': request['run_id'],
                          'pid': os.getpid(), 'create_time': engine.actor['create_time'],
                          'ticket_sha256': args.grant_sha256, 'started_unix': began})
        save(out / 'PREFLIGHT.json', {'actor': engine.actor, 'resources': resources,
                                    'kernel_limits': engine.limits_readback, 'ports': plan['ports']})
        result['controller_native_start_count'] = 1
        leases(binding,True,request['run_id'],context,'running')
        engine.run('study-driver', [sys.executable, '-B', str(ROOT / 'study_driver.py'),
                                   '--out', str(out), '--claim', str(claim_path)], ROOT, env=env)
        driver = read(out / 'DRIVER-RESULT.json')
        result['driver'] = driver
        records=driver.get('commands',driver.get('arms',[]))
        expected=plan.get('step_order',plan['arm_order'])
        require(driver['status'] == 'COMPLETE' and len(records) == len(expected),
                'driver did not complete exact authorized arms')
        require(all(row['checks_pass'] for row in records), 'step correctness/health failed')
        if driver.get('built_binaries'):result['binaries']=driver['built_binaries']
        result['status'] = 'WORK_COMPLETE_PENDING_RETURN'
    except BaseException:
        result['first_error'] = traceback.format_exc()
        persist_result(out / 'FIRST-CONTROLLER-ERROR.json', result)
    finally:
        if engine is not None:
            try:
                result['runtime'] = engine.close()
            except BaseException:
                result['cleanup_error'] = traceback.format_exc()
                result['runtime'] = getattr(engine, 'close_result', {})
        else:
            result['runtime'] = {'engine_ready': False, 'all_job_processes_terminal': None}
        try:
            free_ports(plan['ports'])
            result['ports_free'] = True
        except OSError:
            result['ports_free'] = False
        runtime = result['runtime']
        if context:
            try:result['leases_after_work']=leases(binding,True,request['run_id'],context,'running')
            except BaseException:result['registration_or_peer_error']=traceback.format_exc()
        healthy = (result['status'] == 'WORK_COMPLETE_PENDING_RETURN'
                   and runtime.get('all_job_processes_terminal') is True
                   and runtime.get('all_started_roots_terminal') is True
                   and not runtime.get('job_forced_at_any_time')
                   and runtime.get('first_failure') is None and result['ports_free']
                   and not result.get('registration_or_peer_error'))
        result['status'] = complete_status if healthy else 'FAIL'
        result['finished_unix'] = time.time()
        result['actual_elapsed_seconds'] = time.monotonic() - ENTRY_MONO
        result['wall_clock_elapsed_seconds'] = result['finished_unix'] - began
        result['controller_budget_snapshot'] = budget.snapshot()
        result['within_signed_total_budget'] = None # actual external finalize has not occurred
        if budget.remaining() < 0:
            result['status'] = 'FAIL_TOTAL_BUDGET'
        result['claim_limits'] = plan.get('claim_limits', 'One engineering ABBA only; not independent final3blocks, '
                                  'D/L/weight optimum, formalD/G, real-model or broad heldout proof.')
        write_errors=exhaust_cleanup([('RESULT',lambda:persist_result(out / 'RESULT.json',result))])
        if not write_errors:
            write_errors+=exhaust_cleanup([('HELD publish',lambda:publish(binding,
                {'state':'HELD_FOR_CONTROLLER_EXIT','thread_id':OWNER,'run_id':request['run_id'],
                 'pid':os.getpid(),'create_time':claim['actor_create_time'],'ticket_sha256':args.grant_sha256,
                 'result':str(out/'RESULT.json'),'result_sha256':sha(out/'RESULT.json'),
                 'native_job_terminal':runtime.get('all_job_processes_terminal')}))])
        if write_errors:
            result['status']='BLOCKED_CLEANUP_METADATA'
            exhaust_cleanup([('blocked publish',lambda:publish(binding,{'state':'BLOCKED_CLEANUP',
                'thread_id':OWNER,'run_id':request['run_id'],'pid':os.getpid(),'errors':write_errors}))])
    return 0 if result['status'] == complete_status else 1


def finalize(args):
    """Call only after the actual run session exits; never infer exit from ETA/status."""
    import psutil
    request, binding = read(ROOT / 'NATIVE-TICKET-REQUEST.json'), read(ROOT / 'BINDINGS.json')
    out = ROOT / 'runs' / request['run_id']
    claim, result = read(out / 'CLAIM.json'), read(out / 'RESULT.json')
    require(args.grant_sha256 == result['ticket_sha256'] == claim['ticket_sha256'], 'return ticket mismatch')
    held = read(Path(binding['root_lease']))
    require(held.get('state') == 'HELD_FOR_CONTROLLER_EXIT'
            and held.get('run_id') == request['run_id']
            and held.get('result_sha256') == sha(out / 'RESULT.json'), 'held result drift')
    context=claim.get('ticket_context')
    if binding.get('coordinator_registration'):
        require(context and context['ticket_sha256']==args.grant_sha256,'return registration context mismatch')
        require(context==result.get('coordinator_registration_context'),'claim/result registration context drift')
        leases(binding,run_id=request['run_id'],ticket_context=context,phase='finalize')
    try:
        actor = psutil.Process(claim['actor_pid'])
        require(actor.create_time() != claim['actor_create_time'] or not actor.is_running(),
                'original controller is still alive')
    except psutil.NoSuchProcess:
        pass
    runtime = result['runtime']
    no_start = result['controller_native_start_count'] == 0
    require((runtime.get('all_job_processes_terminal') is True
             and runtime.get('all_started_roots_terminal') is True) or no_start,
            'kernel Job terminal proof missing; keep lease held')
    for row in read(out / 'PROCESS-IDENTITIES.json') if (out / 'PROCESS-IDENTITIES.json').exists() else []:
        if row.get('creation_identity') != 'OBSERVED' or row.get('create_time') is None:
            continue
        try:
            process = psutil.Process(row['pid'])
            require(process.create_time() != row['create_time'] or not process.is_running(),
                    'observed owned descendant still live')
        except psutil.NoSuchProcess:
            pass
    require_no_foreign_heavy()
    free_ports(request['ports'])
    origin = result['budget_origin']
    budget = Budget(origin['wall_start'],origin['mono_start'],origin['seconds'],origin['wall_expiry'])
    returned = {'state': 'RELEASED', 'thread_id': OWNER, 'run_id': request['run_id'],
                'ticket_sha256': args.grant_sha256, 'result': str(out / 'RESULT.json'),
                'result_sha256': sha(out / 'RESULT.json'), 'original_actor_exited': True,
                'job_active_processes': None if no_start else 0, 'no_native_root_started': no_start,
                'ports_free': request['ports'], 'measurement_result': result['status'],
                'within_signed_total_budget': None,
                'released_unix': time.time(), 'coordinator_consumption': 'PENDING; executor never edits signed grant'}
    if context:returned['coordinator_registration_at_return']=verify_registration(binding,context,'finalize')
    cpu=psutil.Process().cpu_times()
    returned['finalizer_actor_cpu_seconds_at_return']=cpu.user+cpu.system
    require(not (out / 'WINDOW-RETURN.json').exists(), 'actual return already finalized')
    try:
        # Recheck after actual return writes too: serialization/hashes/finalize are not free time.
        if context:verify_registration(binding,context,'finalize')
        returned['return_budget_snapshot']=budget.snapshot()
        returned['within_signed_total_budget']=budget.remaining()>=0
        if not returned['within_signed_total_budget']:returned['measurement_result']='FAIL_TOTAL_BUDGET'
        save(out / 'WINDOW-RETURN.json', returned)
        if context:verify_registration(binding,context,'finalize')
        publish(binding, returned)
        returned['after_return_write_budget_snapshot']=budget.snapshot()
        if budget.remaining()<0:
            returned.update(within_signed_total_budget=False,measurement_result='FAIL_TOTAL_BUDGET')
        returned['finalizer_exit']='PENDING_EXTERNAL_COORDINATOR_OBSERVATION; consume only after actual finalizer session exit and expiry check'
        save(out / 'WINDOW-RETURN.json', returned)
        if context:verify_registration(binding,context,'finalize')
        publish(binding, returned)
        if budget.remaining()<0 and returned['within_signed_total_budget'] is not False:
            returned.update(within_signed_total_budget=False,measurement_result='FAIL_TOTAL_BUDGET',
                            final_write_crossed_deadline=True)
            save(out / 'WINDOW-RETURN.json', returned)
            publish(binding, returned)
        if context:verify_registration(binding,context,'finalize')
    except BaseException:
        exhaust_cleanup([('return failure keeps held',lambda:publish(binding,{'state':'BLOCKED_CLEANUP',
            'thread_id':OWNER,'run_id':request['run_id'],'ticket_sha256':args.grant_sha256,
            'return_metadata_error':traceback.format_exc()}))])
        raise
    print(json.dumps(returned, ensure_ascii=False))
    return 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['inspect', 'run', 'finalize'])
    parser.add_argument('--grant', type=Path)
    parser.add_argument('--grant-sha256')
    args = parser.parse_args()
    if args.action == 'inspect':
        _, plan, gates = verify_package(ROOT, hash_bank=False)
        print(json.dumps({'state': 'OFFLINE_PREPARED_NOT_AUTHORIZED', 'gates': gates,
                          'resources_now': passive_resources(plan), 'native': 'NOT_RUN'}, ensure_ascii=False))
        return 0
    if args.action == 'run':
        return run(args)
    require(bool(args.grant_sha256), 'finalize requires original grant SHA')
    return finalize(args)


if __name__ == '__main__':
    raise SystemExit(main())
