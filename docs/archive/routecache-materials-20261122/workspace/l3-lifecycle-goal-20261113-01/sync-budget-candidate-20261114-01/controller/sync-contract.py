"""One-factor metadata and fail-closed admission. Import launches nothing."""
from pathlib import Path
import copy
from protocol import read,sha,checked,require,SIGNER
from performance_contract import bind_runtime_gateway

FACTOR='/cache/l3/sync_budget_ms'
SOURCE='724d72ab934febe7a2ec2c73d1b0faf4f4082e240cfc1c156cd663454f997985'
SOURCE_MAP='6014f354ad1a205d908a41f817be00ae1a0de1d3ba81452dbb19284dd09baa1f'
G0='657f04d5f77b2a96c9a0fe123cf46cf7d22249433f81ecedfccef7eacfb59d79'
CASE_IDS=('fast_valid_hit','late_valid_hit_opportunity','headers_ready_miss_same_Do',
    'body_not_ready_no_400ms_promise','caller_cancel_deadline','TTL_version_Reset_fence',
    'upstream_error_preserved','abnormal_body_no_poison','late_lookup_no_publish',
    'bounded_stop_join')

def changed_paths(a,b,path=''):
    if type(a) is not type(b):return [path]
    if isinstance(a,dict):
        return [p for k in sorted(a.keys()|b.keys()) for p in
            ([path+'/'+k] if k not in a or k not in b else changed_paths(a[k],b[k],path+'/'+k))]
    if isinstance(a,list):
        if len(a)!=len(b):return [path]
        return [p for n,(x,y) in enumerate(zip(a,b)) for p in changed_paths(x,y,path+'/'+str(n))]
    return [] if a==b else [path]

def validate_comparison(plan,base=None):
    require(plan['factor']=={'path':FACTOR,'CONTROL':1000,'EXPERIMENT':400}
        and plan['run_kind']=='same_build_l3_sync_budget_single_factor','factor metadata drift')
    require(plan['arm_order']==['CONTROL','EXPERIMENT','EXPERIMENT','CONTROL'],'single-factor ABBA order drift')
    require(plan['diagnostic_modes']==['off']*4,'diagnostics must remain OFF in both policies')
    require(set(plan['configs'])=={'CONTROL','EXPERIMENT'},'unexpected policy arm')
    control,experiment=(read(checked(plan['configs'][n])) for n in ('CONTROL','EXPERIMENT'))
    require(changed_paths(control,experiment)==[FACTOR],'more than one full-CFG field changed')
    for cfg,value in ((control,1000),(experiment,400)):
        l3=cfg['cache']['l3']
        require(type(l3['sync_budget_ms']) is int and l3['sync_budget_ms']==value,'sync budget drift')
        require(l3['query_budget_ms']==1000 and l3['acquire_timeout_ms']==25,'query/acquire budget drift')
        require(l3['query_memo']['enabled'] is False and l3['eviction']['enabled'] is False,'Memo/lifecycle policy drift')
        require(l3['score']['threshold']==.7 and l3['score']['margin']==.06,'score/margin drift')
        require(l3['overlap_upstream'] is True and l3['execution_core']=='staged','overlap execution drift')
        require(cfg['routing']['log_decisions'] is False and cfg['routing']['capacity_observer']=={'enabled':False}
            and cfg['metrics']['latency_phases']=={'enabled':False},'observation fields must remain common OFF')
    if base is None:
        require(plan['engineering_input_base']['sha256']==G0,'frozen G0 lineage drift')
        base=read(checked(plan['engineering_input_base']))
    expected=copy.deepcopy(base)
    expected['routing']['capacity_observer']={'enabled':False}
    expected.setdefault('metrics',{})['latency_phases']={'enabled':False}
    require(control==expected,'CONTROL fullCFG not exact G0 plus explicitly common OFF fields')
    require(plan['concurrency']==32 and plan['dispatch_seconds_per_arm']==60
        and plan['request_drain_seconds']==120 and plan['gateway_stop_seconds']==8,'load/drain timing drift')
    require(plan['limits']=={'wall_seconds':2400,'return_reserve_seconds':120,'cores':4,
        'job_private_commit_mib':12288,'sampled_tree_rss_threshold_mib':12288,'disk_increment_mib':16384,
        'log_mib':1024,'shared_free_reserve_mib':4096,'return_free_reserve_mib':1024},'resource cap drift')
    require([plan['budget'][k] for k in ('runtime_preflight_seconds','shared_dependency_seconds',
        'four_arm_caps_seconds','verification_return_seconds')]==[120,240,1920,120],'total phase budget drift')
    return {'changed_paths':[FACTOR],'CONTROL':1000,'EXPERIMENT':400,'base':'EXACT_G0','diagnostics':'OFF_BOTH'}

def runtime_arm_binding(plan,index):
    require(type(index) is int and 0<=index<4,'arm index outside fixed ABBA')
    policy=plan['arm_order'][index];mode=plan['diagnostic_modes'][index]
    require(policy==('CONTROL','EXPERIMENT','EXPERIMENT','CONTROL')[index] and mode=='off','runtime arm/mode drift')
    return policy,mode

def bind_runtime_policy(argv,gateway,plan,policy,output,env):
    require(policy in ('CONTROL','EXPERIMENT'),'unknown runtime policy')
    info=bind_runtime_gateway(argv,gateway,plan['configs'][policy],output,env,'off')
    if info is not None:
        info.update(policy=policy,effective_sync_budget_ms=read(checked(plan['configs'][policy]))['cache']['l3']['sync_budget_ms'])
    return info

def actual_identity(record,binding):
    actual_source=record.get('source_zip_sha256') or record.get('source',{}).get('source_zip_sha256')
    require(actual_source==binding['source_zip_sha256'],'actual evidence source mismatch')
    require(record.get('binaries',{}).get('gateway.exe')==binding['gateway']['sha256'],'actual evidence gateway mismatch')

def actual_return(ref,result_ref):
    returned=read(checked(ref))
    require(returned.get('state')=='RELEASED' and returned.get('job_active_processes')==0
        and returned.get('original_actor_exited',returned.get('original_controller_exited')) is True,
        'actual return/Job0 incomplete')
    require(returned.get('forced',returned.get('job_forced_at_any_time')) is False,'forced/unknown return cannot admit')
    require(returned.get('result_sha256',returned.get('runner_result_sha256'))==result_ref['sha256'],'actual return/result chain mismatch')

def validate_qualification(binding,plan):
    ref=binding.get('sync_qualification')
    if not ref:return {'entry_admitted':False,'status':'PENDING_NEW90002_PUBLIC_AND_CANDIDATE400_ACTUAL_FUNCTIONAL_GATE'}
    certificate=read(checked(ref))
    require(certificate.get('state')=='QUALIFIED_SYNC400_SCOPE' and certificate.get('granted_by_thread')==SIGNER,
        'qualification is not coordinator-bound')
    identities={'source_zip_sha256':binding['source_zip_sha256'],'source_map_sha256':binding['source_map_sha256'],
        'gateway_sha256':binding['gateway']['sha256'],'full_cfg_sha256':{k:v['sha256'] for k,v in plan['configs'].items()},
        'inputs_sha256':binding['public_inputs']['sha256'],'labels_sha256':binding['public_labels']['sha256'],
        'bank_manifest_sha256':binding['bank_manifest']['sha256'],'factor':plan['factor']}
    for key,want in identities.items():require(certificate.get(key)==want,'qualification binding mismatch: '+key)
    public_ref=certificate['actual_public_result'];public=read(checked(public_ref));actual_identity(public,binding)
    require(public.get('status')=='PASS' and public.get('functional_gate_passed') is True
        and public.get('source_unchanged') is True and public.get('SDK_unchanged') is True,'actual new public FAIL/unknown')
    require(public.get('binaries')==binding['binaries'],'public binaries differ')
    require(public.get('suites',{}).get('passed') is True and len(public['suites']['rows'])==10
        and all(row[0]=='PASS' for row in public['suites']['rows']),'public suite denominator/FAIL')
    require(public.get('SDK',{}).get('pass')==13 and public['SDK'].get('fail')==0,'SDK13 incomplete')
    signals=read(checked(certificate['actual_four_signal_result']));actual_identity(signals,binding)
    require(signals.get('status')=='PASS' and signals.get('actual_case_count')==4,'four-signal actual gate incomplete')
    require(public.get('runtime',{}).get('all_job_processes_terminal') is True,'public Job not terminal')
    actual_return(certificate['actual_public_return'],public_ref)
    fref=certificate['actual_candidate_functional_result'];functional=read(checked(fref));actual_identity(functional,binding)
    require(functional.get('status')=='PASS' and functional.get('gate_kind')=='sync400_actual_cfg'
        and functional.get('full_cfg_sha256')==identities['full_cfg_sha256'],'candidate actual-on gate missing/wrong CFG')
    cases=functional.get('cases',[])
    require(len(cases)==len(CASE_IDS) and {x['id'] for x in cases}==set(CASE_IDS)
        and all(x.get('status')=='PASS' and x.get('raw_actual_evidence') for x in cases),'functional cases incomplete')
    for case in cases:
        for raw in case['raw_actual_evidence']:checked(raw)
    starts=functional.get('actual_gateway_starts',[])
    require({x.get('policy') for x in starts}=={'CONTROL','EXPERIMENT'},'actual both-policy start proof missing')
    for start in starts:
        policy=start['policy'];value={'CONTROL':1000,'EXPERIMENT':400}[policy]
        require(start.get('full_config_sha256')==plan['configs'][policy]['sha256']
            and start.get('effective_sync_budget_ms')==value and start.get('effective_query_budget_ms')==1000
            and start.get('actual_environment_value')=='0' and start.get('query_memo_enabled') is False
            and start.get('observer_nil') is True,'actual effective cfg/diag/Memo/Observer proof missing')
        argv=start['actual_argv']
        require(len(argv)==5 and Path(argv[0]).resolve()==Path(binding['gateway']['path']).resolve()
            and argv[1]=='-config' and argv[3:]==['-semantic-shutdown-drain','8s'],'actual functional argv drift')
        require(sha(argv[2])==plan['configs'][policy]['sha256'],'actual functional config bytes drift')
    actual_return(certificate['actual_functional_return'],fref)
    admission=read(checked(binding['engineering_admission']))
    require(admission.get('state')=='APPROVED' and admission.get('granted_by_thread')==SIGNER
        and admission.get('scope')=='same_build_l3_sync_budget_single_factor','engineering admission missing')
    for key,want in identities.items():require(admission.get(key)==want,'admission binding mismatch: '+key)
    require(admission.get('qualification_sha256')==ref['sha256'],'admission qualification chain mismatch')
    return {'entry_admitted':True,'status':'NEW90002_PUBLIC_AND_SYNC400_CFG_SCOPE_APPROVED_NO_TICKET_YET',
        'directed_race':'NOT_INFERRED','performance':'NOT_RUN','adoption':'NONE'}

def verify_package(root,hash_bank=False):
    root=Path(root)
    for name,want in read(root/'FILES-SHA256.json').items():
        path=(root/name).resolve();require(path.is_relative_to(root.resolve()),'package escape')
        require(sha(path)==want,'candidate package drift: '+name)
    binding,plan=read(root/'BINDINGS.json'),read(root/'PLAN.json')
    comparison=validate_comparison(plan)
    require(binding['source_zip_sha256']==SOURCE and binding['source_map_sha256']==SOURCE_MAP,'new90002 source/map drift')
    require(binding['source_zip']['sha256']==SOURCE and binding['source_map']['sha256']==SOURCE_MAP,'source refs drift')
    checked(binding['source_zip']);require(len(read(checked(binding['source_map'])))==900,'source map denominator drift')
    for ref in binding['metadata_external_files'].values():checked(ref)
    require(binding['coordinator_registration']['path'] not in binding['lease_paths'],'global register is not a peer')
    gates={'entry_admitted':False,'comparison':comparison,'old90001':'PUBLIC_FAIL_RETAINED',
        'ancestor893':'REFERENCE_ONLY_NO_JOINT_QUALIFICATION','native':'NOT_RUN','ticket':'NOT_GRANTED',
        'resource_admission':'FRESH_SIGNED_PREFLIGHT_REQUIRED_NO_RESOURCE_CAP_REDUCTION'}
    if not binding['gateway'].get('path') or not binding['gateway'].get('sha256'):
        return binding,plan,dict(gates,status='NEW90002_BINARY_NOT_BOUND_PUBLIC_AND_CANDIDATE_GATE_PENDING')
    checked(binding['gateway'])
    require(binding['binaries']['gateway.exe']==binding['gateway']['sha256'],'new gateway binary bindings disagree')
    gate=validate_qualification(binding,plan)
    return binding,plan,dict(gates,**{k:v for k,v in gate.items() if k not in gates},entry_admitted=gate['entry_admitted'])
