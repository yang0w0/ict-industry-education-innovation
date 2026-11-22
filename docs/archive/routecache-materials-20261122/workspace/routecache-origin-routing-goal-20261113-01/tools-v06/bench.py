"""Private serial C32 routing experiments. Requires coordinated RELEASED peer window."""
import argparse
import copy
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import time
import traceback

import httpx
import psutil
import local_compare as a
import run as helper
from recompute import lines as json_lines
from health_ledger_v2 import drain_from_log, strict_stop

ROOT = Path(__file__).resolve().parents[1]
TOOLS = Path(__file__).resolve().parent
HIST = ROOT.parent/'l3-retrieval-opt-20261111-01/aiperf-full-c32-2round-20261113-03'
PEER = ROOT.parent/'l3-lifecycle-goal-20261113-01/performance-window.json'
WINDOW = ROOT/'performance-window.json'
OBSERVE_DECISIONS=True
EXPECT_WRITEBACK=False
PRIMARY_BUILD_DIR='build'
CACHE_BUILD_DIR=None
GIB=2**30
PORT_MAP = {28090:38090,28181:38181,28182:38182,28333:38333,28334:38334,29115:39115,
            **{29111+i:39111+i for i in range(4)}}


def save(p,d):
    p.parent.mkdir(parents=True,exist_ok=True)
    a.save(p,d)


def boundary_decision(grant,request,index,started_unix,*,now=None,free_bytes=None,return_requested=None):
    now=time.time() if now is None else now
    free_bytes=shutil.disk_usage(ROOT).free if free_bytes is None else free_bytes
    return_requested=(ROOT/'RETURN-WINDOW').exists() if return_requested is None else return_requested
    limits=request['boundary_limits']
    required_free=limits['first_arm_min_free_GiB']*GIB if index==1 else (limits['reserve_GiB']+limits['next_arm_max_growth_GiB'])*GIB
    deadline=min(grant['expires_unix'],started_unix+grant['max_seconds'])
    required_seconds=limits['next_arm_budget_seconds']+limits['return_margin_seconds']
    reasons=[]
    if return_requested:reasons.append('RETURN-WINDOW')
    if now<grant['not_before_unix']:reasons.append('grant_not_started')
    if free_bytes<required_free:reasons.append('insufficient_free_space')
    if deadline-now<required_seconds:reasons.append('insufficient_remaining_window')
    return dict(allowed=not reasons,reasons=reasons,index=index,observed_unix=now,actual_free_bytes=free_bytes,
        required_free_bytes=required_free,effective_deadline_unix=deadline,remaining_seconds=deadline-now,
        next_arm_budget_seconds=limits['next_arm_budget_seconds'],return_margin_seconds=limits['return_margin_seconds'],
        required_seconds=required_seconds,return_requested=return_requested,
        limit='Pre-arm conservative allocation, not a proof that OS/IO stalls have an absolute bound. Never release until actual children/cleanup terminal.')


def completion_record(success,results,policies,dependency_checks,stopped):
    complete=len(results)==len(policies)
    passed=success and complete and all(dependency_checks.values())
    return dict(state='COMPLETE' if passed else 'STOPPED_AT_BOUNDARY' if stopped else 'FAILED',
        all_checks_pass=passed,arms=results,dependency_checks=dependency_checks,all_planned_arms_completed=complete)


def verify_config_binding(policy,request):
    path=ROOT/request['configs_directory']/(policy+'.json')
    assert a.sha(path)==request['configs_sha256'][policy], 'signed config SHA mismatch: '+policy
    assert configure(policy)==a.read(path), 'generated config differs: '+policy


def normal_native_closure(path):
    d=a.read(path)
    return not d['forced'] and d['exit_code'] in (0,3221225786)


def shutdown_ack(folder):
    d,_,count=drain_from_log(folder/'instance/gateway.log')
    if d is None:raise RuntimeError(f'missing or duplicate semantic drain acknowledgement: {count}')
    for key in ('queued_tasks_at_request','active_work_at_request','pending_semantic_tasks','active_work_after_join'):
        assert type(d.get(key)) is int and d[key]>=0, f'invalid drain counter {key}'
    assert all(d.get(k) is True for k in ['http_drained','fanout_cleanup_after_http','worker_joined'])
    assert d.get('forced_cancel') is False and d.get('active_work_after_join')==0 and d.get('drain_budget_ms')==8000
    assert 0<=d['elapsed_ms']<=8000
    return d


def remap(x):
    if isinstance(x,dict):return {k:remap(v) for k,v in x.items()}
    if isinstance(x,list):return [remap(v) for v in x]
    if isinstance(x,str):
        for old,new in PORT_MAP.items():x=x.replace(f'127.0.0.1:{old}',f'127.0.0.1:{new}')
    return x


def tree_manifest(p):
    return {str(f.relative_to(p)):a.sha(f) for f in sorted(p.rglob('*')) if f.is_file()}


def prepare():
    """Clone immutable initial bank and input files; never start the original DB."""
    peer=a.read(PEER)
    if peer['state']!='RELEASED':raise RuntimeError('peer benchmark window is active')
    target=ROOT/'banks/initial'
    original=HIST.parent/'dependencies/storage_path'
    if target.exists():raise FileExistsError('initial bank already exists; retain it')
    before=tree_manifest(original)
    shutil.copytree(original,target)
    copied=tree_manifest(target)
    after=tree_manifest(original)
    assert before==after==copied
    assert all(not (original/k).samefile(target/k) and (target/k).stat().st_nlink==1 for k in before)
    save(ROOT/'banks/INITIAL-RECEIPT.json',dict(source=str(original),files=len(before),
         sha256=before,source_unchanged=True,private_ordinary_copy=True))
    (ROOT/'inputs').mkdir(exist_ok=True)
    for f in ['inputs.jsonl','labels.jsonl','manifest.json']:
        shutil.copy2(HIST/'r1'/f,ROOT/'inputs'/f)
    original_inputs=a.read(ROOT/'inputs/manifest.json')
    for f,key in [('inputs.jsonl','inputs_sha256'),('labels.jsonl','labels_sha256')]:
        assert a.sha(ROOT/'inputs'/f)==original_inputs[key]
    token_source=a.AIPERF_HOME/'tiktoken-cache'
    if token_source.exists():shutil.copytree(token_source,ROOT/'runtime/tiktoken-cache',dirs_exist_ok=True)
    save(ROOT/'inputs/FROZEN.json',dict(profile_sha256=a.sha(ROOT/'tools/full-profile.json'),
         workload_sha256=original_inputs['inputs_sha256'],labels_sha256=original_inputs['labels_sha256']))
    print('private initial bank and frozen inputs verified',flush=True)


def make_qdrant(arm):
    target=arm/'qdrant'
    target.mkdir()
    initial=ROOT/'banks/initial'
    shutil.copytree(initial,target/'storage')
    before=a.read(ROOT/'banks/INITIAL-RECEIPT.json')['sha256']
    assert tree_manifest(target/'storage')==before
    config=a.read(HIST.parent/'dependencies/qdrant.yaml')
    config['service'].update(http_port=38333,grpc_port=38334)
    for k,v in [('storage_path','storage'),('snapshots_path','snapshots'),('temp_path','temp')]:
        config['storage'][k]=str((target/v).resolve())
    path=target/'qdrant.yaml';save(path,config)
    return [str(ROOT.parent/'tools/l3/qdrant/qdrant.exe'),'--config-path',str(path),'--disable-telemetry']


def configure(policy):
    cache_stage=policy.startswith('G-')
    policy=policy.removeprefix('G-')
    p=a.read(ROOT/'tools/full-profile.json')
    c=remap(copy.deepcopy(p['face_configs']['baseline' if policy=='B' else 'gateway']))
    # Same existing observation cost in every measured arm.
    c['routing']['log_decisions']=OBSERVE_DECISIONS
    if policy in ('R0D0','FT25','FT50'):
        c['routing']['decode_guard']['enabled']=False
    if policy in ('FT25','FT50'):
        c['routing']['strategy']='first_token'
        c['routing']['tie_epsilon']=.25 if policy=='FT25' else .5
    if policy=='C20':c['routing']['weights']['ewma_ttft']=20
    if policy=='C500':c['routing']['ttft_normalize_ms']=500
    if policy in ('WC08','WC08C16'):
        c['routing']['ttft_normalize_ms']=500
        c['routing']['output_pools']['weights']={'medium':dict(gpu=.22,concurrency=.22,ewma_ttft=.8,
             queue=.13,context_mismatch=.13,prefix_affinity=.2,tpot=.05,decode_queue=.05)}
        if policy=='WC08C16':c['routing']['max_concurrency_per_instance']=16
    if policy in ('M20','M20T'):
        c['routing']['output_pools']['weights']={'medium':dict(gpu=.22,concurrency=.22,ewma_ttft=20,
             queue=.13,context_mismatch=.13,prefix_affinity=.2,tpot=.05,decode_queue=.05)}
        if policy=='M20T':c['routing']['tie_epsilon']=.0001
    if policy in ('R1','RP100'):
        frozen=a.read(ROOT/'FROZEN-CANDIDATE.json')
        for key,value in frozen['routing_patch'].items():
            node=c['routing'];parts=key.split('.')
            for part in parts[:-1]:node=node[part]
            node[parts[-1]]=value
    if policy in ('P100','RP100'):
        c['cache']['l3']['speculative_start_delay_ms']=100
    if cache_stage and policy!='B':
        c['cache']['l3']['answer_guard']={'enabled':True,'max_answer_bytes':4096}
        c['cache']['l3']['eviction']={'enabled':False}
        c['cache']['l3']['query_memo']={'enabled':False}
    c=helper.bind_config(c,a.h.Q)
    return c


def start_dependencies(batch,fresh_judge=False):
    helper.RUN=batch
    commands=a.read(HIST/'PROTOCOL.json')['dependency_commands']
    items=[]
    try:
        for item in commands:
            role=item['role'];command=list(item['command'])
            if role=='judge' and fresh_judge:continue
            port={'embedding':38181,'reranker':38182,'judge':39115}[role]
            command[command.index('--port')+1]=str(port)
            if role=='judge':
                shutil.copy2(ROOT/'tools/mock_judge.py',batch/'mock_judge.py')
                command=[sys.executable,'-B','-u',str(batch/'mock_judge.py'),
                         '--host','127.0.0.1','--port',str(port),'--output',str(batch/'judge')]
            proc,log=helper.start_owned(role,command,f'http://127.0.0.1:{port}/health',[port])
            items.append((role,proc,log))
        return items
    except BaseException:
        for role,proc,log in reversed(items):a.close_owned(proc,log,batch/(role+'-closed.json'))
        raise


def measured_arm(batch,index,policy,fresh_judge=False):
    arm=batch/f'{index:02}-{policy}';arm.mkdir()
    helper.RUN=batch
    for f in ['inputs.jsonl','labels.jsonl']:shutil.copy2(ROOT/'inputs'/f,arm/f)
    cache_stage=policy.startswith('G-')
    if cache_stage:assert CACHE_BUILD_DIR,'G- policies require an explicit sealed integration build'
    a.GATEWAY=ROOT/(CACHE_BUILD_DIR if cache_stage else PRIMARY_BUILD_DIR)/'gateway.exe'
    a.REQUIRE_VECTOR_WARM_READY=cache_stage
    assert a.GATEWAY.resolve().is_relative_to(ROOT) and a.GATEWAY.is_file()
    face='baseline' if policy.removeprefix('G-')=='B' else 'gateway'
    original=a.read(ROOT/'inputs/manifest.json')
    config=configure(policy)
    manifest=dict(original,configs={face:config},gateway_sha256=a.sha(a.GATEWAY),mock_sha256=a.sha(a.MOCK),
                  nodes=[dict(n,port=PORT_MAP[n['port']]) for n in original['nodes']])
    save(arm/'manifest.json',manifest)
    q=None;judge=None
    try:
        if fresh_judge:
            shutil.copy2(ROOT/'tools/mock_judge.py',arm/'mock_judge.py')
            judge=helper.start_owned(f'{index:02}-judge',[sys.executable,'-B','-u',str(arm/'mock_judge.py'),
                 '--host','127.0.0.1','--port','39115','--output',str(arm/'judge')],
                 'http://127.0.0.1:39115/health',[39115])
        if face=='gateway':
            cmd=make_qdrant(arm)
            q=helper.start_owned(f'{index:02}-qdrant',cmd,a.h.Q+'/healthz',[38333,38334])
            actual=helper.bank(a.h.Q,manifest['collection'])
            expected=a.read(HIST.parent/'final-v7-bank-before.json')
            save(arm/'bank-before.json',actual)
            assert actual==expected,dict(actual=actual,expected=expected)
        a.run_arm(arm,manifest,face)
        labels={x['session_id']:x for x in a.rows(arm/'labels.jsonl')}
        summary=a.analyze_arm(arm,face,labels)
        if not summary['all_checks_pass']:raise RuntimeError('raw/correctness gates failed: '+str(summary['checks']))
        if face=='gateway':
            ack=shutdown_ack(arm/face)
            save(arm/'semantic-shutdown-ack.json',ack)
            l3_enabled=bool(config.get('cache',{}).get('l3',{}).get('enabled'))
            sem=(summary.get('cache_after') or {}).get('semantic_l3') or {}
            stores=sem.get('stores');put=((sem.get('rpc') or {}).get('background') or {}).get('vector_put')
            observation=dict(pre_shutdown_http_poll=dict(stores=stores,background_vector_put_attempts=put),
                post_shutdown_ack=ack,expect_writeback=EXPECT_WRITEBACK,
                coverage='stores_and_Put_attempts_observed' if stores and put else 'no_complete_writeback_observation',
                limit='Pre-stop stores/Put attempts are not post-stop durability proof. Zero stores is legal for readonly or conservative rejection; dedicated backlog evidence is separate.')
            save(arm/'writeback-observation.json',observation)
            if l3_enabled and strict_stop(ack) is not True:
                raise RuntimeError('L3 stage failed actual post-shutdown zero-pending/8s gate')
            if l3_enabled and EXPECT_WRITEBACK and not (stores and put):
                raise RuntimeError('explicit expected-writeback scenario did not observe qualified Store and Put attempt')
        save(arm/'RESULT.json',dict(policy=policy,all_checks_pass=True,
             ttft=summary['native']['time_to_first_token'],rps=summary['native']['request_throughput'],
             correct_l3=summary['correct_l3_hits']))
        print(json.dumps(dict(arm=arm.name,p99=summary['native']['time_to_first_token']['p99'],
                              rps=summary['native']['request_throughput']['avg'],n=summary['groups']['ALL']['dispatched'])),flush=True)
    finally:
        cleanup_errors=[]
        if face=='gateway' and (arm/face/'instance/gateway.log').exists() and not (arm/'semantic-shutdown-ack.json').exists():
            evidence,log_sha,count=drain_from_log(arm/face/'instance/gateway.log')
            save(arm/'semantic-shutdown-evidence.json',dict(phase='post_shutdown_finally',raw_event_count=count,gateway_log_sha256=log_sha,ack=evidence))
            if evidence is not None:save(arm/'semantic-shutdown-ack.json',evidence)
        if q:
            try:
                a.close_owned(*q,arm/'qdrant-closed.json')
                if not normal_native_closure(arm/'qdrant-closed.json'):cleanup_errors.append('qdrant closure')
            except BaseException as e:cleanup_errors.append('qdrant: '+repr(e))
        if judge:
            try:
                a.close_owned(*judge,arm/'judge-closed.json')
                jd=a.read(arm/'judge-closed.json')
                if jd['forced'] or jd['exit_code']!=0 or a.read(arm/'judge/closed.json')['all_checks_pass'] is not True:
                    cleanup_errors.append('judge closure')
            except BaseException as e:cleanup_errors.append('judge: '+repr(e))
        if cleanup_errors:raise RuntimeError(str(cleanup_errors))
    return str(arm)


def run_batch(name,policies,fresh_judge=False,build_dir='build',lean=False,cache_build_dir=None,integration_receipt='INTEGRATION.json',mock_binary=None,strict_mock_role=False,grant_path=None,request_path=None):
    global OBSERVE_DECISIONS,PRIMARY_BUILD_DIR,CACHE_BUILD_DIR
    OBSERVE_DECISIONS=not lean
    if not grant_path or not request_path:raise RuntimeError('native batch requires explicit --grant and --request')
    grant_path=Path(grant_path).resolve();request_path=Path(request_path).resolve()
    assert request_path.is_relative_to(ROOT)
    grant=a.read(grant_path);request=a.read(request_path);started_unix=time.time()
    assert grant['state']=='GRANTED' and grant['owner_thread']=='01a1d27a-5d9d-7303-9ee8-a0c26b83976a'
    assert grant['granted_by_thread']=='01a1d26f-bfb4-7330-a17d-5cbcddcda329'
    assert grant['request_sha256']==a.sha(request_path) and grant['not_before_unix']<=started_unix<grant['expires_unix']
    assert type(grant['max_seconds']) in (int,float) and 0<grant['max_seconds']<=request['time_estimate']['maximum_requested_minutes']*60, 'invalid or excessive grant duration'
    assert request['order']==policies and request['batch_name']==name
    for filename,expected in request['runner_hashes'].items():assert a.sha(TOOLS/filename)==expected,filename
    for filename,expected in request['frozen_artifacts_sha256'].items():assert a.sha(ROOT/filename)==expected,filename
    PRIMARY_BUILD_DIR=build_dir;CACHE_BUILD_DIR=cache_build_dir
    if mock_binary:
        bound_mock=(ROOT/mock_binary).resolve()
        assert bound_mock.is_relative_to(ROOT) and bound_mock.is_file()
        a.MOCK=bound_mock
    a.REQUIRE_STRICT_STREAM_ROLE=strict_mock_role
    if any(p.startswith('G-') for p in policies):assert cache_build_dir,'missing cache build'
    for directory in (build_dir,cache_build_dir):
        if directory:
            resolved=(ROOT/directory).resolve()
            assert resolved.is_relative_to(ROOT) and (resolved/'gateway.exe').is_file()
    if a.read(PEER)['state']!='RELEASED':raise RuntimeError('peer window is active')
    batch=ROOT/'runs'/name;batch.mkdir(parents=True,exist_ok=False)
    snapshot=batch/'reproduction';snapshot.mkdir()
    for filename in ('bench.py','local_compare.py','run.py','recompute.py','health_ledger_v2.py','origin_support.py','console_control_v5.py','mock_judge.py','test_batch_boundary.py','test_drain_observation.py'):
        shutil.copy2(TOOLS/filename,snapshot/filename)
    if any(p.startswith('G-') for p in policies):
        integration=(ROOT/integration_receipt).resolve();assert integration.is_relative_to(ROOT)
        identity=a.read(integration)
        assert identity['source_zip_sha256']==request['source_zip_sha256'] and identity['source_map_sha256']==request['source_map_sha256']
        assert a.sha(integration.parent/'source.zip')==request['source_zip_sha256']
        assert a.sha(integration.parent/'FILES-SHA256.json')==request['source_map_sha256']
        shutil.copy2(integration,snapshot/'INTEGRATION.json')
    for label,directory in [('original',build_dir),('cache',cache_build_dir)]:
        if directory:shutil.copy2(ROOT/directory/'RECEIPT.json',snapshot/f'build-{label}-RECEIPT.json')
    a.GATEWAY=ROOT/build_dir/'gateway.exe'
    assert a.GATEWAY.resolve().is_relative_to(ROOT)
    a.REQUIRED_ENVIRONMENT={k:str(v) for k,v in a.read(ROOT/'tools/full-profile.json')['required_environment'].items()}
    a.free_ports(list(PORT_MAP.values()))
    binary_by_policy={p:a.sha(ROOT/(cache_build_dir if p.startswith('G-') else build_dir)/'gateway.exe') for p in policies}
    assert set(binary_by_policy.values())=={request['gateway_sha256']} and a.sha(a.MOCK)==request['mock_sha256']
    assert strict_mock_role and OBSERVE_DECISIONS and fresh_judge
    for policy in set(policies):
        verify_config_binding(policy,request)
    shutil.copy2(grant_path,snapshot/'GRANT.json');shutil.copy2(request_path,snapshot/'WINDOW-REQUEST.json')
    save(batch/'PROTOCOL.json',dict(policies=policies,concurrency=32,dispatch_seconds=60,grace_seconds=120,
         same_binary_sha256=next(iter(binary_by_policy.values())) if len(set(binary_by_policy.values()))==1 else None,
         binary_by_policy=binary_by_policy,mock_sha256=a.sha(a.MOCK),
         mock_binary_path=str(a.MOCK),strict_mock_delta_role_gate=strict_mock_role,
         grant_sha256=a.sha(grant_path),request_sha256=a.sha(request_path),boundary_limits=request['boundary_limits'],
         instrumentation=f'routing.log_decisions={OBSERVE_DECISIONS} in all arms; same existing instrumentation mode',
         inputs=a.read(ROOT/'inputs/FROZEN.json'),source=a.read(ROOT/'SOURCE-PROVENANCE.json'),
         candidate_freeze=a.read(ROOT/'FROZEN-CANDIDATE.json') if any(p.removeprefix('G-') in ('R1','RP100') for p in policies) else None,
         wc08_freeze=a.read(ROOT/'FROZEN-WC08.json') if any(p.removeprefix('G-')=='WC08' for p in policies) else None,
         wc08c16_freeze=a.read(ROOT/'FROZEN-WC08C16.json') if any(p.removeprefix('G-')=='WC08C16' for p in policies) else None,
         integration_receipt_sha256=a.sha(snapshot/'INTEGRATION.json') if any(p.startswith('G-') for p in policies) else None,
         cache_stage='G- uses separately sealed integration build with guard-only; routing comparisons remain within each cache/build stage',
         integrated_health_gate='G- requires complete vectorwarm ready/entries>=initial/zero warm errors and final pending_semantic_tasks=0; no waiver for native gain',
         all_L3_health_gate='Every enabled L3 policy requires unique same-arm post-shutdown ACK/pending0 within8000ms; includes nonG and exceptionfinally',
         writeback_expectation='at least one pre-stop Store and Put attempt required' if EXPECT_WRITEBACK else 'observed separately; readonly/conservative zero stores does not establish backlog drain coverage',
         helper_sha256=a.sha(TOOLS/'local_compare.py'),runner_sha256=a.sha(Path(__file__)),
         judge_phase='fresh original EDU phase per arm' if fresh_judge else 'original shared EDU phase carries across arms',
         conditions='Serial arms; fresh Mock/gateway and ordinary clone of same 33000-vector bank each arm; shared own BGE, judge phase as declared'))
    save(batch/'environment.json',dict(os=platform.platform(),python=sys.version,
         logical_cpu=psutil.cpu_count(),physical_cpu=psutil.cpu_count(logical=False),
         memory_total=psutil.virtual_memory().total,processes=[dict(pid=p.pid,name=p.info['name'],cmdline=p.info['cmdline'])
         for p in psutil.process_iter(['name','cmdline']) if any(w in (p.info['name'] or '').lower() for w in ['gateway','mock-backend','qdrant','llama','aiperf'])]))
    save(WINDOW,dict(state='ACTIVE',pid=os.getpid(),batch=str(batch),started_unix=time.time(),
                     note='exclusive coordinated performance window'))
    children=[];results=[];success=False;stopped=False
    def admitted(index,phase):
        nonlocal stopped
        decision=boundary_decision(grant,request,index,started_unix)
        save(batch/'boundaries'/f'{index:02}-{phase}.json',decision)
        if not decision['allowed']:
            stopped=True
            save(batch/'STOPPED-AT-BOUNDARY.json',dict(next_index=index,completed=results,decision=decision))
        return decision['allowed']
    try:
        if not admitted(1,'before-dependencies'):return
        children=start_dependencies(batch,fresh_judge)
        for i,policy in enumerate(policies,1):
            if not admitted(i,'before-arm'):break
            results.append(measured_arm(batch,i,policy,fresh_judge))
        success=len(results)==len(policies)
    except BaseException as e:
        save(batch/'FAILED.json',dict(error=str(e),traceback=traceback.format_exc()))
        raise
    finally:
        for role,proc,log in reversed(children):a.close_owned(proc,log,batch/(role+'-closed.json'))
        dependency_checks={role:normal_native_closure(batch/(role+'-closed.json')) if role!='judge' else
             (a.read(batch/(role+'-closed.json'))['exit_code']==0 and not a.read(batch/(role+'-closed.json'))['forced'])
             for role,_,_ in children}
        save(batch/'COMPLETE.json',completion_record(success,results,policies,dependency_checks,stopped))
        save(WINDOW,dict(state='IDLE_RESERVED',pid=os.getpid(),batch=str(batch),released_unix=time.time(),
                         shared_dependencies_stopped=all(p.poll() is not None for _,p,_ in children)))


if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('name');ap.add_argument('--policies',default='R0,C500,C20,C20,C500,R0');ap.add_argument('--prepare',action='store_true');ap.add_argument('--fresh-judge',action='store_true');ap.add_argument('--build-dir',default='build');ap.add_argument('--cache-build-dir');ap.add_argument('--integration-receipt',default='INTEGRATION.json');ap.add_argument('--lean',action='store_true');ap.add_argument('--expect-writeback',action='store_true');ap.add_argument('--mock-binary');ap.add_argument('--strict-mock-role',action='store_true');ap.add_argument('--grant');ap.add_argument('--request')
    args=ap.parse_args()
    EXPECT_WRITEBACK=args.expect_writeback
    if args.prepare:prepare()
    else:run_batch(args.name,args.policies.split(','),args.fresh_judge,args.build_dir,args.lean,args.cache_build_dir,args.integration_receipt,args.mock_binary,args.strict_mock_role,args.grant,args.request)
