"""Isolated real-dependency C1 parser functionality, separately root-admitted.

Import/check/prepare start nothing. No budget charge, shared cleanup, threshold
change, AIPerf/performance claim or Go compilation exists in this bootstrap.
"""
from pathlib import Path
import argparse
import ast
import copy
import hashlib
import importlib.util
import json
import os
import secrets
import sys
import threading
import time

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
FOLLOWUP=HERE.parent
BASE=FOLLOWUP.parent
PARSER=FOLLOWUP/'parser'
SCOPE='C30_original_patched_parser_real_dependencies_C1_functional_v1'
PLAN=HERE/'plan.json'
LIVE=HERE/'live'
MIB=1024**2
GIB=1024**3
FORECAST=514*MIB
GO_BOUNDS={'variant_encoded_bytes':24*MIB,'control_reserve_bytes':128*1024,
  'max_record_json_bytes':2*MIB,'max_dependency_body_bytes':256*1024,'max_mock_sse_bytes':64*1024,
  'max_http_attempts':9216,'max_mock_Do':569,'max_visibility_polls':256}
sys.path.insert(0,str(BASE))
import bench
import psutil
from admission import check as resource_check,LIMITS
from helpers import save as original_save,sha,utc
from storage_inventory import frozen_roots,inventory
ACTIVE_BUDGET=None


def save(path,value,control=False):
    if ACTIVE_BUDGET is None:return original_save(path,value)
    return ACTIVE_BUDGET.metadata.write(path,value,control=control)


def read(path):return json.loads(Path(path).read_text('utf-8'))


def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    value=importlib.util.module_from_spec(spec)
    sys.modules[name]=value;spec.loader.exec_module(value)
    return value


def roots():
    result=frozen_roots(BASE/'constraints-audit.json')
    source=Path(read(BASE/'scheduler-followup-20261105/native-dg22/source-candidate.json')['source_root'])
    if source not in result:result.append(source)
    return result


def protocol_check():
    value=read(PARSER/'function-protocol.json')
    if value['schema']!='c30_parser_function_protocol_v1' or len(value['prime_questions'])!=4 or len(value['opportunities'])!=544:
        raise RuntimeError('Only original four-prime/544-occurrence protocol is admitted')
    if value['semantic_options']['Score']['Threshold']!=.55 or value['semantic_options']['Score']['Margin']!=.05:
        raise RuntimeError('Frozen score threshold/margin changed')
    if len(value['hard_negatives'])!=21:raise RuntimeError('Hard-negative population drift')
    if value.get('output_bounds')!=GO_BOUNDS:raise RuntimeError('Go encoded/body/RPC bounds do not match the admitted64MiB partition')
    native=load('_functional_frozen_four_source_contract',BASE/'native_stack.py')
    source_path,source_sha=native.ASSETS['source_trace']
    if sha(source_path)!=source_sha:raise RuntimeError('Frozen four-source trace identity changed')
    sources=[json.loads(line) for line in source_path.read_text('utf-8').splitlines()]
    if (value['prime_questions']!=[row['prompt'] for row in sources] or len(sources)!=4 or
        any(row['max_tokens']!=512 or row['stream'] is not True for row in sources)):
        raise RuntimeError('Functionality must use exactly the original four standard live source prompts/parameters')
    return value


def verify_builds(path):
    receipt=read(path)
    if receipt.get('schema')!='c30_function_build_receipt_v2' or receipt.get('source_unchanged') is not True:
        raise RuntimeError('Exact successful final build receipt required')
    rows=receipt.get('builds',[])
    if len(rows)!=2:raise RuntimeError('Exactly two compile records required')
    value={row.get('variant'):row for row in rows}
    if set(value)!= {'original','patched'}:raise RuntimeError('Exactly two retained test executables required')
    for name,row in value.items():
        executable=Path(row['path']).resolve(strict=True)
        if not executable.is_relative_to(HERE/'builds') or executable.suffix!='.exe':
            raise RuntimeError('Test binaries must remain in counted functional/builds')
        if sha(executable)!=row['sha256']:raise RuntimeError('Test executable hash changed: '+name)
        overlay=PARSER/('overlay-'+name+'.json')
        replacements=read(overlay).get('Replace',{})
        sources={PARSER/'function_lookup_test.go',overlay,*[Path(p) for p in replacements.values()]}
        expected={str(p):sha(p) for p in sources}
        if (row.get('build_exit_code')!=0 or row.get('source_hashes_equal') is not True or
            row.get('build_source_sha256')!=expected or row.get('build_source_sha256_after')!=expected):
            raise RuntimeError('Test binary must be rebuilt from the current exact fixture/overlay bytes: '+name)
    return value


def prepare(builds_path):
    builds_path=Path(builds_path)
    if PLAN.exists() or LIVE.exists():raise FileExistsError('Do not overwrite a prepared/attempted action')
    p=protocol_check();builds=verify_builds(builds_path)
    files=[Path(__file__),HERE/'output_budget.py',PARSER/'function-protocol.json',PARSER/'function_lookup_test.go',
      PARSER/'overlay-original.json',PARSER/'overlay-patched.json',PARSER/'analyze_function.py',
      BASE/'native_stack.py',BASE/'archive_replace.py',BASE/'storage_inventory.py',BASE/'bench.py',
      BASE/'admission.py',BASE/'helpers.py',BASE/'strict_runner.py',BASE/'log_capture.py',BASE/'live_inventory_retry_v2.py',
      BASE/'queue-c64-20261105/compaction_inventory.py',BASE/'constraints-audit.json',
      BASE/'dg22-c30-20261105/candidate-runtime.json',
      BASE/'scheduler-followup-20261105/native-dg22/source-candidate.json',Path(builds_path)]
    files += [HERE/name for name in ('execute-approved.py','test_bootstrap_budget.py','budget-unit-validation.json',
                                    'review-bootstrap-consumers.py','bootstrap-consumer-validation.json')]
    files += [FOLLOWUP/'review'/name for name in ('verify-functional-evidence.py','test-functional-verifier.py',
                                                'functional-verifier-validation.json')]
    files += [Path(r['path']) for r in builds.values()]
    files += [Path(r['log']) for r in builds.values() if 'log' in r]
    files += [Path(p) for row in builds.values() for p in row['build_source_sha256']]
    plan={'schema':SCOPE,'scope':SCOPE,'prepared_at_utc':utc(),'order':['original','patched'],
      'builds':builds,'files':{str(x):sha(x) for x in files},'functional_only':True,'concurrency':1,
      'frozen_inventory_roots':[str(p) for p in roots()],
      'opportunity_occurrences_each':544,'hard_negatives_each':len(p['hard_negatives']),'prime_each':4,
      'cache_writes':'Only same four source prompts generated live by frozen Mock; Go StoreSemantic; no query response Store',
      'isolation':'Independent Go cache-manager process and fresh test_* Qdrant collection per variant; same owned embedding/reranker/fastMock sequentially; no shared purge',
      'processes':'Frozen CPU bge embedding/reranker, owned Qdrant, frozen120ms/8ms request-deterministic Mock, one Go fixture at a time; no gateway/AIPerf',
      'active_forecast_bytes':450*MIB,'report_reserve_bytes':64*MIB,'total_runtime_forecast_bytes':FORECAST,
      'build_accounting':'Both test exe retained inside counted builds; compile first, then include actual exe bytes in fresh whole inventory; forecast never hides binaries in uncounted system temp',
      'forecast_boundary':'450MiB is inherited B24/full-cache storage estimate, not validated DG22/full peak; retain live whole/own bounds.64MiB is an enforced encoded-output quota, not a theoretical raw-response upper bound. Test executable bytes are already retained in preflight stock.',
      'encoded_output_limits_bytes':{'Go_each_variant':24*MIB,'Go_combined':48*MIB,'native_gzip_all_streams':6*MIB,
        'inventory_history_each':2*MIB,'resource_and_lifecycle_jsonl':2*MIB,'bootstrap_and_independent_analysis_JSON_CSV':4*MIB,
        'bootstrap_metadata_control_reserve':128*1024,'total':64*MIB,
        'single_native_complete_record':128*1024,'single_bootstrap_metadata_record':MIB},
      'bootstrap_auxiliary_HTTP_body_limit_bytes':256*1024,
      'Go_output_bounds':GO_BOUNDS,'Go_output_directories':'live/{original,patched}/go must be absent initially; bootstrap runtime and receipts stay outside each Go quota directory',
      'output_limit_policy':'Reserve complete-record worst-case encoded space plus gzip footer; overrun fails whole phase with prior complete records retained. Never truncate and continue or claim an incomplete544 denominator. Every file, including DB and reports, stays inside the same complete global inventory.',
      'root_charge_ceiling_seconds':1500,'startup_deadline_seconds':120,'variant_outer_seconds':600,
      'overall_seconds_including_startup_and_cleanup':1490,'charge_rule':'One whole functional action1490s outer+10s, precharge1500 once before first owned service, failures retained; no per-variant re-charge or uncharged service probe',
      'protected_seconds':14640,'C64_pending_seconds':1000,
      'memory':{'stable_prearm_bytes':int(13.5*GIB),'stable_seconds':30,'before_fixture_bytes':12*GIB,'runtime_bytes':int(7.5*GIB)},
      'correctness':'Go exit0+complete summary; actual Mock completed deltas=summary Do; failed/rejected/cancel/inflight0; independent analyze_function verifies every HIT Do0/provenance and no hard-negative HIT',
      'failure':'One activation; preserve failures; do not continue patched if original fails; root owns charge including failed attempts. No silent retry.',
      'no_claim':'C1 functionality only; not full gateway/cache/live C30 performance, not official acceptance'}
    save(PLAN,plan)
    print(json.dumps({'prepared':True,'scope':SCOPE,'plan_sha256':sha(PLAN),'runtime_forecast_bytes':FORECAST}))


def verify():
    value=read(PLAN)
    if value['scope']!=SCOPE:raise RuntimeError('Wrong functional scope')
    for path,digest in value['files'].items():
        if sha(Path(path))!=digest:raise RuntimeError('Functional input changed after freeze: '+path)
    if value.get('frozen_inventory_roots')!=[str(p) for p in roots()]:raise RuntimeError('Complete frozen inventory roots changed')
    protocol_check()
    return value


def validate_summary(summary):
    counts=summary.get('counts',{})
    expected=('prime_Do','opportunity_HIT','opportunity_MISS','opportunity_UNKNOWN','hard_negative_HIT','hard_negative_MISS')
    if any(type(counts.get(k)) is not int or counts[k]<0 for k in expected):
        raise RuntimeError('Functional summary counts invalid')
    actual=summary.get('actual_Mock_Do_calls')
    if (summary.get('complete') is not True or summary.get('first_failure')!='' or summary.get('opportunity_occurrences')!=544 or counts['prime_Do']!=4 or
        sum(counts[k] for k in ('opportunity_HIT','opportunity_MISS','opportunity_UNKNOWN'))!=544 or
        counts['hard_negative_HIT']+counts['hard_negative_MISS']!=21 or
        counts['opportunity_UNKNOWN'] or counts['hard_negative_HIT'] or
        type(actual) is not int or actual!=4+counts['opportunity_MISS']+counts['hard_negative_MISS'] or not 4<=actual<=569):
        raise RuntimeError('Functional complete populations, correctness or actual Do count failed')
    return actual


def drained_mock(stack,endpoint,before,expected_calls,out):
    deadline=time.monotonic()+10;polls=[]
    while time.monotonic()<deadline:
        stack.fast_guard()
        observed=stack._json(endpoint+'/admin/status',timeout=min(2,max(.1,deadline-time.monotonic())))
        polls.append({'at_utc':utc(),'actual':observed})
        if any(type(observed.get(k)) is not int or observed[k]<0 for k in ('completed','failed','rejected','inflight','waiting','decoding_tokens')):
            save(out/'mock-drain-polls.json',{'passed':False,'polls':polls,'failure':'unknown_counters'})
            raise RuntimeError('Functional real Mock counter evidence UNKNOWN')
        if observed.get('completed',-1)>before['completed']+expected_calls:
            save(out/'mock-drain-polls.json',{'passed':False,'polls':polls,'failure':'unexpected_extra_calls'})
            raise RuntimeError('Unexpected extra Mock backend calls')
        if observed.get('failed') or observed.get('rejected'):
            save(out/'mock-drain-polls.json',{'passed':False,'polls':polls,'failure':'actual_failure_or_rejection'})
            raise RuntimeError('Actual Mock failure or rejection')
        if (observed.get('completed')==before['completed']+expected_calls and
            all(observed.get(k)==0 for k in ('inflight','waiting','decoding_tokens'))):
            save(out/'mock-drain-polls.json',{'passed':True,'polls':polls,'expected_actual_Do':expected_calls})
            return observed
        time.sleep(.1)
    save(out/'mock-drain-polls.json',{'passed':False,'polls':polls,'expected_actual_Do':expected_calls})
    raise RuntimeError('Functional real Mock10s drain/counter closure failed')


def preflight(owner_root):
    plan=verify();samples=[]
    for i in range(7):
        sample={'at_utc':utc(),'available_memory_bytes':psutil.virtual_memory().available}
        samples.append(sample)
        if sample['available_memory_bytes']<plan['memory']['stable_prearm_bytes']:
            save(owner_root/'stable-memory.json',{'passed':False,'samples':samples});raise RuntimeError('Functional stable13.5GiB gate denied')
        if i<6:time.sleep(5)
    save(owner_root/'stable-memory.json',{'passed':True,'samples':samples,'seconds':30})
    stock=inventory(roots())
    if stock['errors']:
        save(owner_root/'resource-admission.json',{'admitted':False,'failures':['complete_inventory_required'],
          'inventory':stock,'scope':SCOPE,'forecast_bytes':FORECAST,'plan_sha256':sha(PLAN),'at_utc':utc()})
        raise RuntimeError('Functional complete inventory unavailable')
    fresh_memory=psutil.virtual_memory().available
    verdict=resource_check(logical_bytes=stock['logical_bytes'],allocated_bytes=stock['allocated_bytes'],
      projected_bytes=FORECAST,available_memory_bytes=fresh_memory,
      free_disk_bytes=psutil.disk_usage(BASE.anchor).free,charged_seconds=bench.charged(),
      reserved_seconds=14640+1000+1500,candidate_slots_consumed=2,candidate_slot=3)
    if fresh_memory<plan['memory']['stable_prearm_bytes']:
        verdict['admitted']=False;verdict['failures'].append('fresh13_5GiB_after_inventory')
    verdict.update(inventory=stock,scope=SCOPE,forecast_bytes=FORECAST,at_utc=utc(),charged=bench.charged(),
                   plan_sha256=sha(PLAN),fresh_available_memory_bytes=fresh_memory)
    save(owner_root/'resource-admission.json',verdict)
    if stock['errors'] or not verdict['admitted']:raise RuntimeError('Functional resource admission denied')
    conflicts=[p.info for p in psutil.process_iter(['pid','name']) if (p.info['name'] or '').lower() in
      {'go.exe','compile.exe','link.exe','aiperf.exe','gateway.exe','gateway-dg22.exe','gateway-b24-rebuilt.exe','mock-backend.exe','llama-server.exe','qdrant.exe'}]
    if conflicts:raise RuntimeError('Concurrent build/load/service ownership conflict: '+repr(conflicts))
    return verdict


def native_stack(plan,deadline,budget):
    module=load('_functional_owned_native_stack',BASE/'native_stack.py')
    module.LogCapture=budget.capture
    identity=read(BASE/'dg22-c30-20261105/candidate-runtime.json')
    module.ASSETS['gateway']=(Path(identity['control']['path']),identity['control']['sha256'])
    for variant,row in plan['builds'].items():module.ASSETS['fixture-'+variant]=(Path(row['path']),row['sha256'])
    source=(BASE/'native_stack.py').read_text('utf-8')
    klass=next(x for x in ast.parse(source).body if isinstance(x,ast.ClassDef) and x.name=='NativeStack')
    spawn=ast.get_source_segment(source,next(x for x in klass.body if isinstance(x,ast.FunctionDef) and x.name=='_spawn'))
    old='"mock": "mock", "gateway": "gateway"'
    assert spawn.count(old)==1
    spawn=spawn.replace(old,old+', "fixture-original": "fixture-original", "fixture-patched": "fixture-patched"')
    namespace=dict(module.__dict__)
    exec(compile(spawn,__file__+'::same-owned-supervisor-fixture-identity','exec'),namespace)
    module.NativeStack._spawn=namespace['_spawn']
    wait=ast.get_source_segment(source,next(x for x in klass.body if isinstance(x,ast.FunctionDef) and x.name=='_wait'))
    before='while time.monotonic() < deadline:\n'
    assert wait.count(before)==1
    wait=wait.replace(before,before+'            self.fast_guard()\n')
    exec(compile(wait,__file__+'::same-readiness-with-live-host-guard','exec'),namespace)
    module.NativeStack._wait=namespace['_wait']
    request=ast.get_source_segment(source,next(x for x in klass.body if isinstance(x,ast.FunctionDef) and x.name=='_request'))
    before='return response.status, dict(response.headers), response.read()'
    assert request.count(before)==1
    request=request.replace(before,'raw = response.read(256*1024+1)\n'
        '                if len(raw)>256*1024:raise RuntimeError("Functional auxiliary HTTP body exceeds256KiB; failed/UNKNOWN, no continuation")\n'
        '                return response.status, dict(response.headers), raw')
    assert request.count('raw = error.read()')==1
    request=request.replace('raw = error.read()','raw = error.read(256*1024+1)')
    exec(compile(request,__file__+'::bounded-owned-startup-admin-HTTP','exec'),namespace)
    module.NativeStack._request=namespace['_request']
    original=module.NativeStack
    class Stack(original):
        def __init__(self,*args,**kwargs):
            super().__init__(*args,**kwargs)
            budget.metadata.adopt_existing(self.base/'source-trace.jsonl')
        def start_dependencies(self):
            try:return super().start_dependencies()
            finally:
                path=self.base/'dependencies/qdrant.yaml'
                if path.exists():budget.metadata.adopt_existing(path)
        def _write(self,path,value):
            path=self._inside(path);path.parent.mkdir(parents=True,exist_ok=True)
            budget.metadata.write(path,self._redact(value),exclusive=True)
        def _event(self,event,**fields):
            with self._lock:
                try:budget.resource.append(self.base/'lifecycle.jsonl',self._redact({'event':event,'unix_ns':time.time_ns(),**fields}))
                except BaseException as error:
                    if not getattr(self,'_closing',False):raise
                    # A full evidence quota cannot prevent actual process
                    # termination. Missing cleanup events invalidate the phase.
                    self._cleanup_logging_error=repr(error)
        def fast_guard(self):
            if time.monotonic()>deadline-120:raise RuntimeError('Functional1490s outer with120s owned cleanup reserve')
            if getattr(self,'_startup_deadline',None) is not None and time.monotonic()>self._startup_deadline:
                raise RuntimeError('Functional cold startup120s ceiling')
            if psutil.virtual_memory().available<int(7.5*GIB) or psutil.disk_usage(BASE.anchor).free<32*GIB:
                raise RuntimeError('Functional inherited live host floor')
            if any(c.status()['error'] for r in self.processes for c in r.get('captures',[])):
                raise RuntimeError('Owned lossless capture failure')
            if any(not r['stopped'] and r['scope'] in ('dependency','arm') and r['popen'].poll() is not None for r in self.processes):
                raise RuntimeError('A real owned dependency or Mock exited during functionality')
        def _spawn(self,*args,**kwargs):
            self.fast_guard();return super()._spawn(*args,**kwargs)
        def _wait(self,record,url,timeout=120):
            self.fast_guard()
            timeout=min(timeout,max(.1,deadline-time.monotonic()))
            if getattr(self,'_startup_deadline',None) is not None:
                timeout=min(timeout,max(.1,self._startup_deadline-time.monotonic()))
            result=super()._wait(record,url,timeout)
            self.fast_guard();return result
        def _request(self,url,body=None,api_key=None,timeout=15,method=None):
            self.fast_guard()
            if getattr(self,'_startup_deadline',None) is not None:
                timeout=min(timeout,max(.1,self._startup_deadline-time.monotonic()))
            result=super()._request(url,body,api_key,timeout,method)
            self.fast_guard();return result
    return Stack


def execute(admission_path,owner_pid):
    global ACTIVE_BUDGET
    admission_path=Path(admission_path)
    plan=verify();admission=read(admission_path)
    if (admission.get('root_admitted') is not True or admission.get('scope')!=SCOPE or
        admission.get('plan_sha256')!=sha(PLAN) or admission.get('charge_ceiling_seconds')!=1500):
        raise RuntimeError('Root functional activation/charge admission absent')
    resource_path=Path(admission.get('resource_admission','')).resolve(strict=True)
    if (resource_path.name!='resource-admission.json' or resource_path.parent.parent!=HERE.resolve() or
        resource_path.parent.name not in ('preflight','root-admission-01')):
        raise RuntimeError('Resource receipt outside the exact owned admission namespaces')
    resource=read(resource_path)
    if (admission.get('resource_admission_sha256')!=sha(resource_path) or resource.get('admitted') is not True or
        resource.get('scope')!=SCOPE or resource.get('plan_sha256')!=sha(PLAN) or resource.get('forecast_bytes')!=FORECAST or
        admission.get('charged_before')!=resource.get('charged') or
        admission.get('charged_total_after_charge')!=resource.get('charged',0)+1500):
        raise RuntimeError('Fresh separate functional resource/budget receipt binding invalid')
    owner=read(BASE/'dispatch-owner.json')
    if owner.get('state')!='active' or owner.get('pid')!=owner_pid or abs(psutil.Process(owner_pid).create_time()-owner['create_time'])>=.001:
        raise RuntimeError('Live root global dispatch owner mismatch')
    if bench.charged()!=admission['charged_total_after_charge']:
        raise RuntimeError('Root must charge separately admitted functional action before any service')
    charges=[json.loads(line) for line in (BASE/'load-ledger.jsonl').read_text('utf-8').splitlines()]
    charges=[r for r in charges if r.get('event')=='LOAD_CHARGED_BEFORE_ACTIVATION' and r.get('phase')==SCOPE]
    if (len(charges)!=1 or charges[0].get('charged_seconds')!=1500 or
        charges[0].get('charged_total_seconds')!=admission['charged_total_after_charge']):
        raise RuntimeError('Exactly one actual1500-second whole-phase charge required before service startup')
    if LIVE.exists():raise FileExistsError('Never retry activated functionality in place')
    LIVE.mkdir()
    limits=load('_functional_encoded_output_quota',HERE/'output_budget.py')
    ACTIVE_BUDGET=limits.OutputBudget(LIVE)
    result={'scope':SCOPE,'state':'preparing','started_at_utc':utc(),'variants':[],'no_performance_claim':True}
    save(LIVE/'dispatch.json',{'root_owner':owner,'admission_sha256':sha(admission_path),'plan_sha256':sha(PLAN)})
    deadline=time.monotonic()+1490
    stack=None
    watchdog_state={'fired':False,'owned_terminated':[]}
    def owned_outer_stop(reason='whole_phase1490s_outer'):
        watchdog_state['fired']=True
        if stack is not None:
            for record in list(stack.processes):
                try:
                    process=psutil.Process(record['pid'])
                    if (abs(process.create_time()-record['create_time'])<.001 and process.is_running() and
                        record['popen'].poll() is None):
                        # Popen retains the exact original Windows process
                        # handle; PID reuse after the check cannot retarget it.
                        record['popen'].kill()
                        watchdog_state['owned_terminated'].append({'pid':record['pid'],'create_time':record['create_time'],
                          'role':record['name'],'termination':'original owned Popen process handle'})
                except psutil.NoSuchProcess:pass
                except (psutil.Error,OSError) as error:watchdog_state.setdefault('errors',[]).append(repr(error))
        save(LIVE/'owned-outer-stop.json',dict(watchdog_state,at_utc=utc(),limit_seconds=1490,reason=reason),control=True)
    watchdog=threading.Timer(1490,owned_outer_stop);watchdog.daemon=True;watchdog.start()
    try:
        # Root performs the final full preflight before charging. Recheck host
        # floor and frozen source immediately here, with no duplicate charge.
        if psutil.virtual_memory().available<int(13.5*GIB):raise RuntimeError('Fresh functional prearm memory denied')
        Stack=native_stack(plan,deadline,ACTIVE_BUDGET)
        stack=Stack(LIVE,capacity=2)
        startup=time.monotonic();stack._startup_deadline=startup+120
        stack.start_dependencies()
        if time.monotonic()-startup>120:raise RuntimeError('Functional startup120s ceiling')
        argv=stack.prepared['commands']['mock']
        for flag,value in (('-node-id','mock-a'),('-model-name','test-model-a'),('-base-latency-ms','120'),('-tpot-ms','8')):
            if argv.count(flag)!=1:raise RuntimeError('Frozen Mock flag ambiguous: '+flag)
            argv[argv.index(flag)+1]=value
        if any(a.startswith('-deterministic-request-seed') for a in argv):raise RuntimeError('Ambiguous deterministic Mock mode')
        argv.append('-deterministic-request-seed=true')
        mockdir=LIVE/'mock';mockdir.mkdir()
        info=stack.start_arm('baseline',mockdir,'c30-parser-function')
        stack._startup_deadline=None
        collectors=load('_functional_bounded_compaction_inventory',BASE/'queue-c64-20261105/compaction_inventory.py')
        allowed=[stack.base/'dependencies/qdrant-storage']
        own=collectors.LiveInventory([LIVE],LIVE/'owned-inventory-history.jsonl',allowed_retry_roots=allowed,max_history_bytes=2*MIB)
        whole=collectors.LiveInventory(roots(),LIVE/'whole-inventory-history.jsonl',allowed_retry_roots=allowed,max_history_bytes=2*MIB)
        last_scan=-float('inf');sampled=None
        def resources(force=False):
            nonlocal last_scan,sampled
            stack.fast_guard()
            if force or time.monotonic()-last_scan>=10:
                a,b=own.collect(),whole.collect();last_scan=time.monotonic()
                sampled={'own_bytes':a['gate_bytes'],'whole_bytes':b['gate_bytes']}
                if a['gate_bytes']>=450*MIB or b['gate_bytes']+64*MIB>=LIMITS['aggregate_early_bytes']:
                    raise RuntimeError('Functional actual own/global storage forecast guard')
            controller=psutil.Process(os.getpid());cpu=controller.cpu_times()
            processes=[{'role':'controller_capture','pid':controller.pid,'create_time':controller.create_time(),
                        'rss':controller.memory_info().rss,'cpu_seconds':cpu.user+cpu.system}]
            for record in stack.processes:
                try:
                    p=psutil.Process(record['pid'])
                    if abs(p.create_time()-record['create_time'])>=.001:continue
                    cpu=p.cpu_times();processes.append({'role':record['name'],'pid':p.pid,'create_time':p.create_time(),
                       'rss':p.memory_info().rss,'cpu_seconds':cpu.user+cpu.system})
                except psutil.NoSuchProcess:pass
            sample={'at_utc':utc(),'available_memory_bytes':psutil.virtual_memory().available,
              'host_cpu_percent':psutil.cpu_percent(interval=None),'owned_processes':processes,**(sampled or {})}
            ACTIVE_BUDGET.resource.append(LIVE/'resources.jsonl',sample)
        for variant in ('original','patched'):
            resources(force=True)
            if psutil.virtual_memory().available<12*GIB:raise RuntimeError('Real dependencies ready fixture-start12GiB denied')
            out=LIVE/variant;out.mkdir()
            goout=out/'go'
            if goout.exists():raise RuntimeError('Go output namespace must be absent before first process')
            collection='test_c30_function_'+variant+'_'+secrets.token_hex(6)
            qdrant=f'http://127.0.0.1:{stack._ports["qdrant_http"]}'
            stack._json(qdrant+'/collections/'+collection,{'vectors':{'size':512,'distance':'Cosine'},
                         'optimizers_config':{'default_segment_number':1},'wal_config':{'wal_capacity_mb':1}},method='PUT')
            empty=stack._json(qdrant+'/collections/'+collection)
            if empty['result'].get('points_count')!=0:raise RuntimeError('Functional collection must be empty')
            save(out/'initial-empty-collection.json',empty)
            runtime={'embedding_endpoint':f'http://127.0.0.1:{stack._ports["embedding"]}/v1/embeddings',
              'reranker_endpoint':f'http://127.0.0.1:{stack._ports["reranker"]}/rerank','qdrant_address':qdrant,
              'qdrant_collection':collection,'mock_endpoint':info['endpoint'].rsplit('/v1/',1)[0],
              'mock_api_key':info['api_key'],'output_bounds':GO_BOUNDS}
            private=out/'private';private.mkdir();runtimepath=private/'runtime.json'
            save(runtimepath,runtime);os.chmod(runtimepath,0o600)
            before=stack._json(runtime['mock_endpoint']+'/admin/status');save(out/'mock-before.json',before)
            env={'C30_FUNCTION_PROTOCOL':str(PARSER/'function-protocol.json'),'C30_FUNCTION_RUNTIME':str(runtimepath),
                 'C30_FUNCTION_OUTPUT':str(goout),'C30_FUNCTION_VARIANT':variant}
            previous={k:os.environ.get(k) for k in env}
            try:
                os.environ.update(env)
                proc=stack._spawn('fixture-'+variant,[plan['builds'][variant]['path'],
                   '-test.run=^TestC30FunctionLookup$','-test.count=1','-test.timeout=650s'],out,scope='fixture')
            finally:
                for k,v in previous.items():
                    if v is None:os.environ.pop(k,None)
                    else:os.environ[k]=v
            started=time.monotonic()
            while proc['popen'].poll() is None:
                resources()
                if time.monotonic()-started>600:raise RuntimeError('Functional variant600s ceiling')
                time.sleep(1)
            stack._stop(proc)
            if proc['popen'].returncode!=0:raise RuntimeError('Functional fixture failed: '+variant)
            summary=read(goout/'summary.json')
            expected_calls=validate_summary(summary)
            after=drained_mock(stack,runtime['mock_endpoint'],before,expected_calls,out)
            save(out/'mock-after.json',after)
            result['variants'].append({'variant':variant,'summary':summary,'mock_delta':after['completed']-before['completed']})
            save(LIVE/'result.json',result)
        resources(force=True)
        result['state']='complete_functional_pending_independent_request_analysis'
    except BaseException as error:
        result.update(state='failed',failure=repr(error));raise
    finally:
        try:
            if stack is not None:
                stack._closing=True
                try:stack.close()
                except BaseException as error:
                    result.update(state='cleanup_failed',cleanup_error=repr(error))
                    owned_outer_stop('owned_cleanup_failure')
                if getattr(stack,'_cleanup_logging_error',None):
                    result.update(state='cleanup_evidence_failed',cleanup_logging_error=stack._cleanup_logging_error)
                try:survivors=stack.live_pids()
                except BaseException as error:
                    survivors=None;result.update(state='cleanup_identity_UNKNOWN',cleanup_identity_error=repr(error))
                save(LIVE/'owned-closure.json',{'all_stopped':stack._closed,'live_pids':survivors,
                  'processes':[{k:r[k] for k in ('name','pid','create_time','scope','stopped')} for r in stack.processes]},control=True)
            if watchdog_state['fired']:result.update(state='outer_stopped',watchdog=watchdog_state)
            result['finished_at_utc']=utc();save(LIVE/'result.json',result,control=True)
            save(LIVE/'output-budget.json',ACTIVE_BUDGET.snapshot(),control=True)
        finally:
            watchdog.cancel()
            ACTIVE_BUDGET=None
    if result['state']!='complete_functional_pending_independent_request_analysis':
        raise RuntimeError('Functional phase did not close with complete evidence')
    return result


if __name__=='__main__':
    cli=argparse.ArgumentParser();cli.add_argument('action',choices=['check','prepare','preflight','execute'])
    cli.add_argument('--builds',type=Path);cli.add_argument('--admission',type=Path);cli.add_argument('--owner-pid',type=int)
    args=cli.parse_args()
    if args.action=='check':
        p=protocol_check();print(json.dumps({'offline_only':True,'services_started':False,'opportunities':len(p['opportunities']),
          'hard_negatives':len(p['hard_negatives']),'four_prime_only_store':True,'forecast_bytes':FORECAST}))
    elif args.action=='prepare':prepare(args.builds)
    elif args.action=='preflight':
        with bench.dispatch_guard(SCOPE+'_preflight_only'):
            directory=HERE/'preflight';directory.mkdir();preflight(directory)
    else:execute(args.admission,args.owner_pid)
