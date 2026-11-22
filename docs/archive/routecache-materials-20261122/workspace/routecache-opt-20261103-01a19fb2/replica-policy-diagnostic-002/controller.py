"""Prospective fixed512 two-Gateway/three-Mock diagnostic. Prepare is offline only."""
from pathlib import Path
import argparse,copy,hashlib,itertools,json,os,sys,time,traceback,types
BASE=Path(__file__).resolve().parents[1];ROOT=Path(__file__).resolve().parent;sys.path.insert(0,str(BASE))
import psutil
import matrix_timed_controller_v4 as parent
import acquire_timeout_diagnostic_runner_v4 as frozen_runner
import replica_stack_v1 as stack_code
from admission import LIMITS,TARGETS,check
from storage_inventory import inventory,frozen_roots
from helpers import sha as _sha,save,utc
from artifact_storage import seal
from verify_replica_v1 import verify_closed
COUNT,C,WORKERS,PROCESSORS=512,64,8,4
SCOPE='nonscore_three_Mock_Gateway_weighted_cost_vs_first_token_fixed512'
ROLES=stack_code.POLICIES
PREDICTION,CHARGE,HOLD,FLOOR,HEADROOM,WALL=450*1024**2,250,14640,37012,12*1024**3,2000
PLAN=ROOT/'plan.json';PROTOCOL=ROOT/'protocol.json'
CANDIDATE=BASE/'round-005/candidate-v17.json';REVIEW=BASE/'round-005/independent-candidate-v17.json'
CANDIDATE_SHA='65b7a3414cc585a81ccb4421d5cd3959da21a53cc0552b92c94b4fe5ad16492f';REVIEW_SHA='5936c0141dd5bdebd6825e6221860223c2892a47b277e53b14180b323803325a'
REPAIR_FROM=BASE/'replica-policy-diagnostic-001'
FAILED_FINAL_SHA='fa51046aec2b17a6d5b59fee074aeef93bcb98bfadd80e13b662b8c24c5a4af2'
OWN=tuple('replica-policy-diagnostic-002/'+n for n in ('controller.py','replica_stack_v1.py','verify_replica_v1.py','test_replica_policy_v1.py','metrics_identity.py','test_metrics_identity.py','test_registry_gate_v1.py','test_snapshot_regression_v2.py'))
VALUE_GATE={'zero_request_errors':True,'NEW_reuse':0,'L1':0,'L2':0,'MERGED':0,'required_complete_evidence':True,'ALL_NEW_MISS_TTFT_P99_min_relative_improvement':.15,'ALL_NEW_MISS_TTFT_P99_min_absolute_improvement_ms':50,'max_full_mean_TPOT_regression':.02,'max_NEW_window_P99_regression':.02,'min_effective_completion_throughput_ratio':.98,'failure_action':'Reject this route; no automatic extra arms/parameter sweep. These decide experiment value, not acceptance.'}
def read(p):return json.loads(Path(p).read_text('utf-8'))
def sha(p):return _sha(Path(p))
def write(p,v):
    with Path(p).open('x',encoding='utf-8') as f:json.dump(v,f,ensure_ascii=False,indent=2);f.write('\n')
def retained_failed_attempt():
    final=REPAIR_FROM/'independent-failure-closure-v1.json'
    if sha(final)!=FAILED_FINAL_SHA:raise RuntimeError('Original failed001 closure final is not frozen')
    checkpoint=read(REPAIR_FROM/'checkpoint.json');window=read(REPAIR_FROM/'batches/weighted_cost/window.json')
    if checkpoint.get('state')!='incomplete' or checkpoint.get('completed_windows')!=0 or window.get('state')!='failed' or window.get('failure')!='AttributeError("\'dict\' object has no attribute \'memory_info\'")':raise RuntimeError('Original failed sampling attempt identity changed')
    result={}
    for p in REPAIR_FROM.rglob('*'):
        if 'qdrant-storage' in p.parts:continue
        if p.is_symlink() or getattr(p.stat(),'st_file_attributes',0)&1024:raise RuntimeError('Original failed evidence has reparse entry')
        if p.is_file():result[str(p)]=sha(p)
    return result
def assert_owned():
    if ROOT!=BASE/'replica-policy-diagnostic-002':raise ValueError('Exact owned diagnostic root required')
    for p in (ROOT,*ROOT.parents):
        if p.exists() and (p.is_symlink() or getattr(p.stat(),'st_file_attributes',0)&1024):raise ValueError('Reparse task root')
def candidate_identity():
    if sha(CANDIDATE)!=CANDIDATE_SHA or sha(REVIEW)!=REVIEW_SHA:raise RuntimeError('Frozen v17 candidate/review changed')
    c=read(CANDIDATE);r=read(REVIEW);build=BASE/'round-005/build-receipt-v17.json'
    if r.get('accepted') is not True or r.get('candidate_sha256')!=CANDIDATE_SHA or r.get('build_receipt_sha256')!=sha(build) or c.get('revision')!=17:raise RuntimeError('Fresh candidate source/build review not bound')
    for item in (c['binary'],c['patch']):
        if sha(item['path'])!=item['sha256']:raise RuntimeError('Frozen candidate binary/patch changed')
    for name,digest in c['source_files'].items():
        if sha(Path(c['source_root'])/name)!=digest:raise RuntimeError('Source changed after fresh v17 build')
    if c['binary']['sha256']!=r['binary_sha256'] or c['binary']['sha256']!='c69242dd757d9b34fec30930e96110441c6a071e93e88f5036e65d9f8a58c16e':raise RuntimeError('Unexpected runtime bytes')
    return {'candidate_receipt_sha256':CANDIDATE_SHA,'independent_review_sha256':REVIEW_SHA,'build_receipt_sha256':sha(build),'candidate':c,'binary':c['binary'],'source_commit':c['source_commit'],'source_files':c['source_files'],'source_root':c['source_root'],'candidate_folder':str(CANDIDATE.parent)}
def command(info,out,inputs,count=COUNT,concurrency=C,workers=WORKERS):
    if any(type(v) is not int for v in (count,concurrency,workers)) or (count,concurrency,workers)!=(COUNT,C,WORKERS):raise ValueError('Only fixed512/C64/workers8')
    argv=frozen_runner.command(info,out,inputs,count,concurrency,workers);argv[argv.index('--log-level')+1]='NOTICE'
    return argv
def validate_cli(argv):
    from aiperf.cli_commands.profile import app
    from aiperf.config.flags.resolver import resolve_config
    _,bound,unused=app.parse_args(argv[2:],exit_on_error=False,print_error=False);cli=bound.arguments['cli_config'];cfg=resolve_config(cli,cli.config_file).benchmark;p=cfg.get_profiling_phases();ds=cfg.get_default_dataset()
    if (unused or len(p)!=1 or p[0].requests!=COUNT or p[0].concurrency!=C or p[0].duration is not None or p[0].sessions is not None or p[0].prefill_concurrency is not None or p[0].adaptive_scale or cfg.runtime.workers!=8 or cfg.runtime.record_processors!=4 or str(cli.log_level)!='NOTICE' or str(ds.sampling)!='sequential' or str(ds.format)!='mooncake_trace' or not cli.disable_auto_fixed_schedule or str(ds.cache_bust.target)!='none'):raise RuntimeError('Native fixed512 CLI drift')
    return {'passed':True,'phase':p[0].model_dump(mode='json',exclude_none=True),'workers':8,'record_processors':4,'offline_only':True}
def runner_source():
    source=(BASE/'acquire_timeout_diagnostic_runner_v4.py').read_text('utf-8')
    changes={"if role not in ('control-2ms', 'treatment-8ms'):":"if role not in ('weighted_cost', 'first_token'):","case = 'acquire-' + role":"case = role",'count, concurrency, workers = (8192, 1024, 16) if pilot else (65536, 1024, 16)':'count, concurrency, workers = (512,64,8)',"'scope': 'nonscore_acquire_timeout_diagnostic'":"'scope': '"+SCOPE+"'","'acquire_timeout_ms': 2 if role == 'control-2ms' else 8":"'acquire_timeout_ms': 2",'elapsed > (240 if pilot else 900)':'elapsed > 240',"root / 'aggregate-live-inventory-history.jsonl'":"root / 'aggregate-live-inventory-history.jsonl'"}
    for a,b in changes.items():
        if a!=b:source=parent.once(source,a,b)
    anchor='            proc = subprocess.Popen(argv, cwd=out, env=environment(out), stdout=stdout, stderr=stderr,'
    source=parent.once(source,anchor,'            _REGISTRY_GATE(stack,out)\n            _HEADROOM(root,out / "native-start-headroom.json")\n'+anchor)
    anchor="            window.update(state='running', aiperf_pid=proc.pid, benchmark_started_at_utc=utc())"
    source=parent.once(source,anchor,"            native_created=psutil.Process(proc.pid).create_time()\n            controller_created=psutil.Process(os.getpid()).create_time()\n            window.update(state='running', aiperf_pid=proc.pid, aiperf_create_time=native_created, benchmark_started_at_utc=utc())")
    source=parent.once(source,'                elif elapsed > 240:',"                elif _WALL_EXPIRED():\n                    reason = 'owned_total_wall_forecast_exceeded'\n                elif elapsed > 240:")
    anchor="                        roles = {record['pid']: record['name'] for record in stack.processes}"
    source=parent.once(source,anchor,anchor+"\n                        for owned in stack.processes:\n                            for owned_descendant in owned.get('children',[]):\n                                roles[owned_descendant['pid']]=owned['name']+'_owned_child'")
    anchor="                            'cpu_seconds': cpu.user + cpu.system, 'create_time': child.create_time(),"
    source=parent.once(source,anchor,anchor+"\n                            'ownership': _OWNERSHIP(stack,proc.pid,native_created,children,pid,child.create_time(),os.getpid(),controller_created),")
    source=parent.once(source,'                if inventory_errors:',"                if any(r['ownership']['kind'] is None for r in sample['processes']):\n                    reason = 'observed_process_ownership_unknown'\n                elif inventory_errors:")
    source=parent.once(source,"                elif inventory_errors:","                elif any(n.get('mock_node_identity_valid') is not True for n in sample['mock_nodes']):\n                    reason = 'mock_node_metric_identity_invalid'\n                elif inventory_errors:")
    return source
def headroom(root,path):
    if Path(root)!=ROOT or not Path(path).resolve().is_relative_to(ROOT):raise ValueError('Owned headroom path required')
    available=psutil.virtual_memory().available;value={'admitted':available>=HEADROOM,'available_memory_bytes':available,'required_memory_bytes':HEADROOM,'at_utc':utc()};write(path,value)
    if not value['admitted']:raise RuntimeError('Prospective12GiB native startup headroom denied')
def local_runner(started):
    m=types.ModuleType('_replica_policy_count512_runner');m.__file__=str(BASE/'acquire_timeout_diagnostic_runner_v4.py');exec(compile(runner_source(),str(ROOT/'controller.py')+'::owned512','exec'),m.__dict__)
    original=m.environment
    def environment(out):
        env=original(out);env['PYTHONPATH']=str(parent.PHASE_SHIM)+os.pathsep+str(parent.PACKAGE)+(os.pathsep+env['PYTHONPATH'] if env.get('PYTHONPATH') else '');env['ROUTECACHE_NATIVE_END_OBSERVER_V1']='1';env['ROUTECACHE_NATIVE_PHASE_LOG_V1']='1';return env
    def polls(stack,clock=time.time_ns):
        from metrics_identity import validate_node_metrics
        result={};nodes=[]
        for key,node in stack_code.NODES:
            proxy=types.SimpleNamespace(_ports={'mock':stack._ports[key]},_request=stack._request)
            row=frozen_runner.poll_mock_metrics(proxy,clock);row=validate_node_metrics(row,node=node,model=stack.expected_metric_models.get(key))
            nodes.append({'node':node,**row})
            if key=='mock':result.update(row)
        result['mock_nodes']=nodes;result['replica_counter_scope']='Sequential bounded existing metrics HTTP reads, each with own begin/end/SHA; node-a legacy fields retained, no inferred arrivals.';return result
    m.environment=environment;m.command=command;m.ROOT=ROOT;m._HEADROOM=headroom;m._REGISTRY_GATE=stack_code.capture_registry_gate;m._OWNERSHIP=stack_code.ownership;m._WALL_EXPIRED=lambda:time.monotonic()-started>WALL;m.poll_mock_metrics=polls;m.reset_live_inventory_action(ROOT);return m
def prepare():
    assert_owned()
    if PLAN.exists() or PROTOCOL.exists() or (ROOT/'dispatch-lock.json').exists() or (ROOT/'checkpoint.json').exists():raise FileExistsError('Never overwrite existing frozen preparation or consumed run')
    prior=parent.verify_plan();identity=candidate_identity();retained=retained_failed_attempt();import matrix_workload_v1 as workload
    pop=list(itertools.islice(workload.rows(),COUNT));source=BASE/'matrix-001/data/c064';before=sha(BASE/'load-ledger.jsonl')
    for index,name in enumerate(('requests.jsonl','labels.jsonl')):
        expected=b''.join(workload.line(pair[index]) for pair in pop)
        with (source/name).open('rb') as f:actual=b''.join(f.readline() for _ in range(COUNT))
        if expected!=actual:raise RuntimeError('Original frozen master first512 changed')
        if actual!=(REPAIR_FROM/name).read_bytes():raise RuntimeError('Repair retry changed original512 population')
        destination=ROOT/name
        if destination.exists():
            previous=ROOT/'prepare-attempt-001/protocol.json'
            if not previous.is_file() or destination.read_bytes()!=actual:raise RuntimeError('Existing data lack exact retained owned preparation/prefix witness')
        else:
            with destination.open('xb') as f:f.write(actual)
    spec={'requests':512,'NEW':256,'REPEAT':256,'selection':'unchanged first512 of frozen seed2026110304 master; no hit/score filtering or looping','source_sha256':{str(source/n):sha(source/n) for n in ('requests.jsonl','labels.jsonl')}}
    argv=command({'endpoint':'http://127.0.0.1:1/v1/chat/completions','api_key':'offline'},ROOT/'preview',ROOT/'requests.jsonl');parsed=validate_cli(argv)
    scripts={**prior['script_sha256'],**{n:sha(BASE/n) for n in OWN},'matrix_timed_controller_v5.py':sha(BASE/'matrix_timed_controller_v5.py')}
    plan={'schema':'replica_policy_diagnostic_plan_v1','scope':SCOPE,'state':'prospective_no_execution_admission','scripts_sha256':scripts,'native_source_sha256':prior['native_source_sha256'],'candidate':identity,'native_adapted_source_sha256':hashlib.sha256(stack_code.native_source().encode()).hexdigest(),'runner_adapted_source_sha256':hashlib.sha256(runner_source().encode()).hexdigest(),'purpose':'One finite count512 Gateway-vs-Gateway mechanism diagnosis under new three-identical-Mock backend condition. Not direct-baseline, not singleMock score, not formal.','sequence':ROLES,'replicas':3,'backend_capacity_each':1024,'client_concurrency':64,'workers':8,'record_processors':4,'requests_per_arm':512,'four_primes_each_excluded':True,'input_prefix':spec,'arm_prediction_bytes':PREDICTION,'pair_prediction_bytes':2*PREDICTION,'arm_charge_seconds':250,'protected_hold_seconds':HOLD,'inherited_charge_floor_seconds':FLOOR,'native_start_headroom_bytes':HEADROOM,'native_outer_seconds':240,'total_wall_forecast_seconds':WALL,'local_value_gate':VALUE_GATE,'frozen_acceptance_targets_unchanged':TARGETS,'limits':LIMITS,'predicted_affected_requests':None,'predicted_saving_ms':None,'evidence_for_screen':'Prior finite RR→idealLLI33–38% only suggests conditional space; actual weighted_cost is Cost-weighted random and first_token historicalbestTTFT2%-band+effectiveI/stale probing. Neither is RR/globalLLI.','no_extra_arms_or_scan':True,'formal_pairs_added':0}
    plan['real_PPU_Qwen_environment']='Unavailable per user; continue fixed Mock only, no real-model qualification.'
    plan['value_gate_metric_sources']={'TPOT':'Existing strict complete-request first/last real body interval/(Mockunits-1), then full512 arithmetic mean; legal single-body0 only, missing never0.','NEW_window':'Same existing strict raw NEW-generation TPOT distribution nearest-rankP99; unavailable means value gate fails, no substitute metric.'}
    plan['preNative_admission']='Business-key bounded GET/debug/instances and same-target explain must prove three exact config-ID/URL registered healthy+closed target snapshots; per-node metrics must be one exact expected node/model series. Unknown=>invalid, no API available field fabricated.'
    plan['repair_retry']={'same_diagnostic_group':str(REPAIR_FROM),'reason':'Only inner backend-child loop variable shadowing psutil.Process fixed; original failed/incomplete0of2 never scored or promoted. New namespace and37012 inherited floor retain old250fee.','old_failure_final_sha256':FAILED_FINAL_SHA,'retained_original_nonDB_sha256':retained,'old_resources_rows':0,'unobserved_old_native_descendant_creation_times':None,'old_credit_terminal_counters':None,'old_snapshot_PID_only_facts':'Kept unknown; not backfilled from fixtures, role labels or reused PIDs.','new_Go_build':False,'new_policy_or_parameter_experiment':False}
    write(PLAN,plan)
    protocol={'schema':'native_fixed512_three_replica_policy_v1','scope':SCOPE,'score_eligible':False,'formal_acceptance':False,'requests_per_arm':COUNT,'expected_windows':2,'concurrency':64,'workers':8,'record_processors':4,'capacity':1024,'replicas':3,'roles':ROLES,'candidate':identity,'input_file':str(ROOT/'requests.jsonl'),'labels_file':str(ROOT/'labels.jsonl'),'input_sha256':sha(ROOT/'requests.jsonl'),'workload_sha256':sha(ROOT/'requests.jsonl'),'labels_sha256':sha(ROOT/'labels.jsonl'),'native_cli':argv,'native_cli_resolved':parsed,'script_sha256':scripts,'native_export_source_sha256':prior['native_source_sha256'],'targets':TARGETS,'limits':LIMITS,'configuration_overlay':{'replicas':3,'each_mock_seed':2026110101,'each_mock_binary_sha256':'9ae942ffad5c35d32fde7824b6c379d620fa81cbf55a8da7135c5845134ce1b7','roles_only_difference':'routing.strategy weighted_cost→first_token; same seven producer resources/curve/config aside fresh authority/auth/collection','observers':parent.graph().acquire.OVERLAY},'plan_sha256':sha(PLAN),'local_value_gate':VALUE_GATE,'arm_prediction_bytes':PREDICTION,'whole_prediction_bytes':2*PREDICTION,'pure_load_charge_seconds_each':CHARGE,'formal_hold_seconds':HOLD,'auxiliary_wall_forecast_seconds':WALL,'read_marker_scope':'post SSE-reader loop before HTTPcontexts exit; not HTTPreturn/connectorrelease'}
    protocol['real_PPU_Qwen_environment']=plan['real_PPU_Qwen_environment'];protocol['value_gate_metric_sources']=plan['value_gate_metric_sources'];protocol['preNative_admission']=plan['preNative_admission']
    protocol['repair_retry_of']=str(REPAIR_FROM);protocol['same_diagnostic_group_repair_only']=True
    write(PROTOCOL,protocol)
    if sha(BASE/'load-ledger.jsonl')!=before:raise RuntimeError('Preparation changed ledger')
    return protocol
def verify_frozen():
    assert_owned();plan=read(PLAN);p=read(PROTOCOL);identity=candidate_identity()
    if plan.get('scope')!=SCOPE or p.get('scope')!=SCOPE or p.get('candidate')!=identity or plan.get('candidate')!=identity or p.get('plan_sha256')!=sha(PLAN) or plan.get('local_value_gate')!=VALUE_GATE:raise RuntimeError('Frozen scope/identity/gates changed')
    for name,digest in p['script_sha256'].items():
        if sha(BASE/name)!=digest:raise RuntimeError('Collection source changed: '+name)
    for name,digest in p['native_export_source_sha256'].items():
        if sha(name)!=digest:raise RuntimeError('Pinned native source changed')
    for name,digest in plan['repair_retry']['retained_original_nonDB_sha256'].items():
        if sha(name)!=digest:raise RuntimeError('Original failed001 evidence changed')
    for name,field in [('requests.jsonl','input_sha256'),('labels.jsonl','labels_sha256')]:
        if sha(ROOT/name)!=p[field]:raise RuntimeError('Frozen input changed')
    if hashlib.sha256(stack_code.native_source().encode()).hexdigest()!=plan['native_adapted_source_sha256'] or hashlib.sha256(runner_source().encode()).hexdigest()!=plan['runner_adapted_source_sha256']:raise RuntimeError('Owned adaptation changed')
    return p,stack_code.graph(identity['binary'])
def preflight(remaining=2):
    protocol,g=verify_frozen();review=read(ROOT/'controller-review.json')
    if review.get('accepted') is not True or review.get('protocol_sha256')!=sha(PROTOCOL) or review.get('plan_sha256')!=sha(PLAN):raise RuntimeError('Exact independent controller review required')
    if type(remaining) is not int or remaining not in (1,2):raise ValueError('Remaining fixed two-arm admission only')
    stock=inventory(frozen_roots(BASE/'constraints-audit.json'));charged=g.bench.charged()
    if stock['errors'] or charged<FLOOR:raise RuntimeError('Incomplete inventory or ledger regression')
    verdict=check(logical_bytes=stock['logical_bytes'],allocated_bytes=stock['allocated_bytes'],projected_bytes=remaining*PREDICTION,available_memory_bytes=psutil.virtual_memory().available,free_disk_bytes=psutil.disk_usage(BASE.anchor).free,charged_seconds=charged,reserved_seconds=remaining*CHARGE+HOLD,candidate_slots_consumed=3,candidate_slot=3)
    verdict.update(scope=SCOPE,inventory=stock,charged_seconds=charged,remaining_arms=remaining,protocol_sha256=sha(PROTOCOL),at_utc=utc());save(ROOT/f'admission-{remaining}.json',verdict)
    if not verdict['admitted']:raise RuntimeError('Fresh admission denied: '+repr(verdict['failures']))
    headroom(ROOT,ROOT/f'headroom-preflight-{remaining}-{time.time_ns()}.json');return verdict
def execute():
    if any((ROOT/n).exists() for n in ('dispatch-lock.json','checkpoint.json','s','batches')):raise RuntimeError('Consumed diagnostic cannot be repeated')
    _,g=verify_frozen();stack=None;started=time.monotonic();state={'scope':SCOPE,'state':'preparing','expected_windows':2,'completed_windows':0,'score_eligible':False,'formal_pairs_completed':0,'started_at_utc':utc()}
    with g.bench.dispatch_guard(SCOPE):
        preflight();write(ROOT/'dispatch-lock.json',{'pid':os.getpid(),'create_time':psutil.Process().create_time(),'protocol_sha256':sha(PROTOCOL),'at_utc':utc()});(ROOT/'s').mkdir();runner=local_runner(started);normalized=None
        try:
            for index,policy in enumerate(ROLES):
                remaining=2-index
                if index:preflight(remaining)
                protocol,g=verify_frozen()
                if time.monotonic()-started>WALL:raise RuntimeError('Owned total wall guard')
                g.bench.event(event='LOAD_CHARGED_BEFORE_ACTIVATION',phase=SCOPE,path=str(ROOT),arm=policy,charged_seconds=CHARGE,charged_total_seconds=g.bench.charged()+CHARGE,rule='Native512 inside240outer +10=250/no refund; formalhold14640 preserved')
                g.bench.live_arm_admission(ROOT,policy+'-setup',remaining*PREDICTION);stack=g.Stack(ROOT/'s',base_name='nc' if index==0 else 'nt',owner_root=ROOT);stack.expected_config_identity=normalized;stack.start_dependencies();g.bench.live_arm_admission(ROOT,policy,PREDICTION)
                runner.run_arm(stack,ROOT,policy,ROOT/'requests.jsonl',state,pilot=True);base=stack.base;g.acquire.close_role_stack(stack,policy);stack=None;batch=ROOT/'batches'/policy
                actual=stack_code.actual_config(batch,policy,g.acquire);write(batch/'configuration-verification.json',actual)
                if normalized is None:normalized=actual['normalized_config_sha256']
                elif actual['normalized_config_sha256']!=normalized:raise RuntimeError('Two actual configs differ beyond strategy/fresh identities')
                g.bench.final_resources(batch);g.acquire.final_role_resources(batch,base);verify_frozen();seal(batch);result=verify_closed(batch,ROOT,base);write(batch/'whole-verification.json',result)
                role=read(base/'role-closed.json');expected={'qdrant','embedding','reranker','mock','mock-2','mock-3','gateway'}
                if role.get('closed') is not True or len(role.get('processes',[]))!=7 or {r['name'] for r in role['processes']}!=expected or any(not r['stopped'] for r in role['processes']):raise RuntimeError('Seven producer closure incomplete')
                state.update(state='arm_closed',completed_windows=index+1);save(ROOT/'checkpoint.json',state)
            state.update(state='complete',capture_integrity=True,formal_acceptance=False)
        except Exception as error:state.update(state='incomplete',failure=repr(error),traceback=traceback.format_exc());raise
        finally:
            if stack is not None:
                try:g.acquire.close_role_stack(stack,state.get('case','failed-owned-arm'))
                except Exception as error:state.update(state='incomplete',cleanup_failure=repr(error))
            state['finished_at_utc']=utc();save(ROOT/'checkpoint.json',state);save(ROOT/'auxiliary-wall.json',{'actual_seconds':time.monotonic()-started,'forecast_seconds':WALL,'cleanup_required_even_after_stop':True});g.bench.event(event='PHASE_CLOSED',phase=SCOPE,path=str(ROOT),state=state['state'],completed_windows=state['completed_windows'],failure=state.get('failure'))
    return state
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=('prepare','preflight','run'));a=p.parse_args()
    if a.action=='prepare':v=prepare()
    elif a.action=='preflight':
        with parent.graph().bench.dispatch_guard(SCOPE+'-preflight'):v=preflight()
    else:v=execute()
    print(json.dumps({'action':a.action,'scope':SCOPE,'state':v.get('state'),'score_eligible':False}))
