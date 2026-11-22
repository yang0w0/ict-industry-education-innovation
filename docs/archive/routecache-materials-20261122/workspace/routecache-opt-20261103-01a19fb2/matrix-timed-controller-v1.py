"""Owned native duration matrix controller. Import/prepare never dispatch."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import time
import traceback
import types
import psutil
from admission import LIMITS, TARGETS, check
from helpers import save, sha, utc
from storage_inventory import inventory, frozen_roots
from artifact_storage import seal
import native_end_functional_pilot as parent_gate

BASE=Path(__file__).resolve().parent
ROOT=BASE/'matrix-001'
PLAN=BASE/'matrix-C1-plan.json'
PACKAGE=BASE/'native-record-end-observer-v2'
SCOPE='exploratory_native_timed_matrix_v1'
ARM_PREDICTION=450*1024**2
HOLD,CHARGE,INHERITED=14640,250,32762
ROLES=('direct','gateway')
LEVELS=(1,4,8,16,32,64)


def read(path):return json.loads(Path(path).read_text(encoding='utf-8'))
def write_new(path,value):
    with Path(path).open('x',encoding='utf-8') as f:json.dump(value,f,ensure_ascii=False,indent=2);f.write('\n')
def tier(c):
    if type(c) is not int or c not in LEVELS:raise ValueError('Unsupported client concurrency')
    return {'C':c,'workers':min(c,16),'record_processors':4,'cap':min(600*c,6000),'duration':60,'grace':120}
def paths(root=ROOT,c=1):
    if Path(root).resolve()!=ROOT.resolve() or c!=1:raise ValueError('Only exact owned C1 initial tier may dispatch')
    root=Path(root).resolve()
    for p in (root,root/'data',root/'data/c001'):
        if p.exists() and (p.is_symlink() or getattr(p.stat(),'st_file_attributes',0)&1024):raise ValueError('Reparse task root')
    return root,root/'data/c001',root/'protocol-c001.json'
def once(source,before,after):
    if source.count(before)!=1:raise RuntimeError('Frozen adaptation anchor changed: '+before[:80])
    return source.replace(before,after)
def clone(name,filename,bindings=None,removals=()):
    source=(BASE/filename).read_text(encoding='utf-8')
    for line in removals:source=once(source,line,'')
    module=types.ModuleType(name);module.__file__=str(BASE/filename)
    module.__dict__.update(bindings or {})
    exec(compile(source,module.__file__+'::matrix-owned','exec'),module.__dict__)
    return module


def graph():
    # Every mutable module namespace is owned here; original ASSETS/runner globals stay untouched.
    native=clone('_matrix_native_v1','native_stack.py')
    bench=clone('_matrix_bench_v1','bench.py',{'native_stack':native},('import native_stack\n',))
    connection=clone('_matrix_connection_v1','connection_diagnostic.py',{'native_stack':native,'bench':bench},
                     ('import native_stack\n','import bench\n'))
    acquire=clone('_matrix_acquire_v1','acquire_timeout_diagnostic_v4.py',
                  {'native_stack':native,'bench':bench,'connection':connection},
                  ('import native_stack\n','import bench\n','import connection_diagnostic as connection\n'))
    class MatrixStack(acquire.AcquireStack):
        def set_role(self,role):
            if role not in ROLES:raise ValueError('Only direct/gateway arms')
            self.matrix_role=role
            super().set_role('control-2ms')
        def start_arm(self,arm,outdir,case_id):
            if self.capacity!=1024 or arm!=('baseline' if self.matrix_role=='direct' else 'l3'):
                raise RuntimeError('Backend resource or arm drift')
            if arm=='baseline':return connection.DiagnosticStack.start_arm(self,arm,outdir,case_id)
            return super().start_arm(arm,outdir,case_id)
    return types.SimpleNamespace(native=native,bench=bench,acquire=acquire,Stack=MatrixStack)


def timed_command(info,out,inputs,count=600,concurrency=1,workers=1):
    import acquire_timeout_diagnostic_runner_v4 as frozen
    if (count,concurrency,workers)!=(600,1,1):raise ValueError('Only frozen initial C1 command')
    argv=frozen.command(info,out,inputs,count,concurrency,workers)
    argv[argv.index('--log-level')+1]='NOTICE'
    return argv+['--benchmark-duration','60','--benchmark-grace-period','120']
def validate_cli(argv):
    from aiperf.cli_commands.profile import app
    from aiperf.config.flags.resolver import resolve_config
    _,bound,unused=app.parse_args(argv[2:],exit_on_error=False,print_error=False)
    cli=bound.arguments['cli_config'];cfg=resolve_config(cli,cli.config_file).benchmark
    phases=cfg.get_profiling_phases();p=phases[0];ds=cfg.get_default_dataset()
    if (unused or len(phases)!=1 or str(p.type)!='concurrency' or (p.requests,p.concurrency,p.duration,p.grace_period)!=(600,1,60,120)
        or p.sessions is not None or p.prefill_concurrency is not None or p.adaptive_scale
        or cfg.runtime.workers!=1 or cfg.runtime.record_processors!=4 or str(cli.log_level)!='NOTICE'
        or str(ds.sampling)!='sequential' or str(ds.format)!='mooncake_trace'
        or not cli.disable_auto_fixed_schedule or str(ds.cache_bust.target)!='none'):
        raise RuntimeError('Native C1 timed CLI drift')
    return {'passed':True,'phase':p.model_dump(mode='json',exclude_none=True),'workers':1,'record_processors':4,'offline_only':True}
def runner_source():
    source=(BASE/'acquire_timeout_diagnostic_runner_v4.py').read_text(encoding='utf-8')
    substitutions={
        "if role not in ('control-2ms', 'treatment-8ms'):":"if role not in ('direct', 'gateway'):",
        "arm = 'l3'":"arm = 'baseline' if role == 'direct' else 'l3'",
        "case = 'acquire-' + role":"case = 'c001-' + role",
        'count, concurrency, workers = (8192, 1024, 16) if pilot else (65536, 1024, 16)':'count, concurrency, workers = (600, 1, 1)',
        "'scope': 'nonscore_acquire_timeout_diagnostic'":"'scope': 'exploratory_native_timed_matrix_v1'",
        "'acquire_timeout_ms': 2 if role == 'control-2ms' else 8":"'acquire_timeout_ms': 2 if role == 'gateway' else None",
        'elapsed > (240 if pilot else 900)':'elapsed > 240'}
    for before,after in substitutions.items():source=once(source,before,after)
    return source
def local_runner(root):
    module=types.ModuleType('_matrix_runner_v1');module.__file__=str(Path(__file__))
    exec(compile(runner_source(),str(Path(__file__))+'::runner','exec'),module.__dict__)
    original=module.environment
    def environment(out):
        env=original(out);env['PYTHONPATH']=str(PACKAGE)+(os.pathsep+env['PYTHONPATH'] if env.get('PYTHONPATH') else '')
        env['ROUTECACHE_NATIVE_END_OBSERVER_V1']='1';return env
    module.environment=environment;module.command=timed_command;module.ROOT=Path(root)
    module.reset_live_inventory_action(root)
    return module


def verify_plan():
    plan=read(PLAN)
    if (plan.get('schema')!='matrix_C1_timed_plan_v1' or plan.get('arm_prediction_bytes')!=ARM_PREDICTION or plan.get('protected_hold_seconds')!=HOLD
        or plan.get('tier')!=tier(1) or plan.get('arm_charge_seconds')!=CHARGE or plan.get('outer_seconds')!=240 or plan.get('backend_capacity')!=1024):
        raise RuntimeError('Plan resource/identity drift')
    for name,digest in plan['script_sha256'].items():
        if sha(BASE/name)!=digest:raise RuntimeError('Matrix source changed: '+name)
    for name,digest in plan['native_source_sha256'].items():
        if sha(Path(name))!=digest:raise RuntimeError('Native clock/counter/export source changed: '+name)
    parent_gate.verify_plan()
    if hashlib.sha256(runner_source().encode()).hexdigest()!=plan['adapted_runner_sha256']:raise RuntimeError('Owned runner adaptation drift')
    return plan
def data_binding(data):
    audit=read(data/'workload-audit.json')
    if audit.get('passed') is not True:raise RuntimeError('Matrix workload semantic/rule audit not passed')
    bindings={name:sha(data/name) for name in ('requests.jsonl','labels.jsonl','workload-audit.json')}
    if (audit.get('requests')!=600 or type(audit.get('requests')) is not int or audit.get('seed')!=2026110304
        or audit.get('input_sha256')!=bindings['requests.jsonl'] or audit.get('labels_sha256')!=bindings['labels.jsonl']
        or audit.get('generator_sha256')!=sha(BASE/'matrix_workload_v1.py')):
        raise RuntimeError('Matrix workload audit hash/seed/count binding mismatch')
    inputs=[];labels=[]
    for name,target in (('requests.jsonl',inputs),('labels.jsonl',labels)):
        with (data/name).open(encoding='utf-8') as f:
            for line in f:target.append(json.loads(line))
    if len(inputs)!=600 or len(labels)!=600:raise RuntimeError('Finite600 master required')
    ids=set();hashes=set()
    for n,(item,label) in enumerate(zip(inputs,labels,strict=True)):
        identity=item.get('session_id');cohort='NEW' if n%2==0 else 'REPEAT'
        text=item['payload']['messages'][-1]['content'];digest=hashlib.sha256(text.encode()).hexdigest()
        if not identity or identity in ids or digest in hashes or label.get('session_id')!=identity or label.get('cohort')!=cohort or label.get('prompt_sha256')!=digest or not label.get('intent_id'):
            raise RuntimeError('Frozen master uniqueness/label/cohort/intent mismatch')
        ids.add(identity);hashes.add(digest)
    return {'files':bindings,'requests':600,'cohorts':{'NEW':300,'REPEAT':300}}
def prepare(root=ROOT):
    root,data,protocol_path=paths(root);plan=verify_plan();binding=data_binding(data)
    if protocol_path.exists() or (root/'dispatch-c001.json').exists():raise FileExistsError('Never overwrite/repeat a frozen tier')
    g=graph();identity=g.acquire.verify_identity(root);old,scripts=g.acquire.collection_sources()
    preview=timed_command({'endpoint':'http://127.0.0.1:1/v1/chat/completions','api_key':'offline'},root/'preview',data/'requests.jsonl')
    parsed=validate_cli(preview)
    protocol={'schema':'matrix_native_timed_tier_v1','scope':SCOPE,'tier':tier(1),'capacity':1024,'expected_windows':2,
        'score_eligible':False,'formal_acceptance':False,'candidate':identity,'input_file':str(data/'requests.jsonl'),
        'labels_file':str(data/'labels.jsonl'),'data':binding,'input_sha256':binding['files']['requests.jsonl'],
        'workload_sha256':binding['files']['requests.jsonl'],'labels_sha256':binding['files']['labels.jsonl'],
        'prime_requests_each':4,'limits':LIMITS,'targets':TARGETS,'configuration_overlay':g.acquire.OVERLAY,
        'native_cli':preview,'native_cli_resolved':parsed,'plan_sha256':sha(PLAN),
        'script_sha256':{**scripts,**plan['script_sha256']},'native_export_source_sha256':old['native_export_source_sha256'],
        'arm_prediction_bytes':ARM_PREDICTION,'pair_prediction_bytes':2*ARM_PREDICTION,'arm_charge_seconds':CHARGE,
        'formal_hold_seconds':HOLD,'read_marker_scope':'post SSE-reader loop, before HTTP contexts exit; not fullHTTPreturn'}
    write_new(protocol_path,protocol);return protocol
def verify_frozen(root=ROOT):
    root,data,protocol_path=paths(root);verify_plan();protocol=read(protocol_path)
    if protocol.get('scope')!=SCOPE or protocol.get('tier')!=tier(1) or protocol.get('plan_sha256')!=sha(PLAN) or protocol.get('data')!=data_binding(data):raise RuntimeError('Frozen protocol/data drift')
    g=graph();g.bench.verify_scripts(protocol);g.acquire.verify_identity(root)
    return protocol,g
def processor_links(batch,integrity,marker):
    # Same pure link checks as the functional recovery, generalized to bounded empty writers.
    from collections import Counter
    from matrix_timed_verify_v1 import rows,strict
    directory=Path(batch)/'artifacts/native-record-end-v1';bindings=marker.get('source_artifact_sha256',{})
    def bound(path):
        data=path.read_bytes()
        if hashlib.sha256(data).hexdigest()!=bindings.get(str(path.resolve())):raise RuntimeError('Processor link source differs from gate parsed bytes')
        return data
    raw=parent_gate.read(Path(batch)/'matrix-integrity-verification.json') if integrity is None else integrity
    raw_path=strict.choose_file(Path(batch)/'artifacts/profile_export_raw.jsonl').resolve()
    expected_raw_sha=raw.get('strict_result',{}).get('inputs',{}).get(str(raw_path),{}).get('sha256')
    if not expected_raw_sha or sha(raw_path)!=expected_raw_sha:raise RuntimeError('Raw processor population differs from strict parsed source')
    references={}
    for record in rows(Path(batch)/'artifacts/profile_export_raw.jsonl'):
        meta=record.get('metadata') or {};uuid=meta.get('x_request_id');processor=meta.get('record_processor_id')
        if type(processor) is not str or not processor or uuid in references:raise RuntimeError('Raw native processor identity invalid')
        references[uuid]={'session_id':meta.get('conversation_id'),'start_perf_ns':record.get('start_perf_ns'),'processor':processor}
    if set(references)!=set(raw['expected_UUID_start']):raise RuntimeError('Native processor population mismatch')
    registry=json.loads(bound(directory/'registry.json'));seen=set();services=set();counts=Counter(r['processor'] for r in references.values());summary=[]
    for writer in registry['writers']:
        pid=writer['pid'];status=json.loads(bound(directory/f'native-end-{pid}.status.json'));service=status.get('service_id');count=0
        if type(service) is not str or not service or service in services:raise RuntimeError('Native writer service identity duplicate/missing')
        services.add(service)
        for line in bound(directory/f'native-end-{pid}.jsonl').splitlines():
            row=json.loads(line);uuid=row.get('client_uuid');ref=references.get(uuid)
            if uuid in seen or ref is None or ref['processor']!=service or row.get('session_id')!=ref['session_id'] or row.get('start_perf_ns')!=ref['start_perf_ns']:
                raise RuntimeError('Sidecar UUID/session/start/native-processor ownership mismatch')
            seen.add(uuid);count+=1
        if count!=status.get('records_written') or count!=counts[service]:raise RuntimeError('Native writer population count mismatch')
        summary.append({'pid':pid,'create_time':writer['create_time'],'service_id':service,'records':count,'raw_processor_ownership_observed':count>0})
    if seen!=set(references):raise RuntimeError('Native writer ownership coverage incomplete')
    if sha(raw_path)!=expected_raw_sha:raise RuntimeError('Raw processor source changed during link verification')
    return {'passed':True,'writers':summary,'covered_requests':len(seen),'zero_writer_note':'Empty writer has no raw request ownership witness; never infer worker/RPC facts.'}
def preflight(root=ROOT,remaining=2):
    root,_,protocol_path=paths(root)
    if type(remaining) is not int or remaining not in (1,2):raise ValueError('Bounded remaining arms required')
    protocol,g=verify_frozen(root);review=read(root/'controller-review-c001.json')
    if review.get('accepted') is not True or review.get('protocol_sha256')!=sha(protocol_path) or review.get('plan_sha256')!=sha(PLAN):raise RuntimeError('Exact independent controller approval missing')
    if g.acquire.build_temp_state(g.acquire.ROUND)['empty_or_cleaned'] is not True:raise RuntimeError('Owned build staging not empty')
    stock=inventory(frozen_roots(BASE/'constraints-audit.json'));charged=g.bench.charged()
    if stock['errors'] or charged<INHERITED:raise RuntimeError('Inventory incomplete or ledger regression')
    result=check(logical_bytes=stock['logical_bytes'],allocated_bytes=stock['allocated_bytes'],projected_bytes=remaining*ARM_PREDICTION,
        available_memory_bytes=psutil.virtual_memory().available,free_disk_bytes=psutil.disk_usage(BASE.anchor).free,
        charged_seconds=charged,reserved_seconds=remaining*CHARGE+HOLD,candidate_slots_consumed=3,candidate_slot=3)
    result.update(scope=SCOPE,at_utc=utc(),inventory=stock,charged_seconds=charged,remaining_arms=remaining,
                  prediction_bytes=remaining*ARM_PREDICTION,hold_seconds=HOLD,protocol_sha256=sha(protocol_path))
    save(root/f'admission-c001-{remaining}.json',result)
    if result['admitted'] is not True:raise RuntimeError('Matrix fresh admission denied: '+repr(result['failures']))
    return result
def execute(root=ROOT):
    root,data,_=paths(root)
    if (root/'dispatch-c001.json').exists():raise RuntimeError('Consumed initial tier is never repeated')
    g=graph();started=time.monotonic();stack=None
    with g.bench.dispatch_guard(SCOPE):
        preflight(root);protocol,g=verify_frozen(root)
        write_new(root/'dispatch-c001.json',{'pid':os.getpid(),'create_time':psutil.Process().create_time(),'protocol_sha256':sha(root/'protocol-c001.json'),'at_utc':utc()})
        state={'scope':SCOPE,'state':'preparing','completed_windows':0,'expected_windows':2,'formal_pairs_completed':0,'score_eligible':False,'started_at_utc':utc()}
        runner=local_runner(root)
        try:
            for index,role in enumerate(ROLES):
                if index:preflight(root,2-index)
                verify_frozen(root)
                g.bench.event(event='LOAD_CHARGED_BEFORE_ACTIVATION',phase=SCOPE,path=str(root),arm=role,charged_seconds=CHARGE,
                    charged_total_seconds=g.bench.charged()+CHARGE,rule='native60+grace120 inside240outer+10precharge250; no refund; hold14640 unchanged')
                g.bench.live_arm_admission(root,'c001-'+role+'-setup',(2-index)*ARM_PREDICTION)
                stack=g.Stack(root,capacity=1024,base_name='nc' if index==0 else 'nt');stack.start_dependencies()
                g.bench.live_arm_admission(root,'c001-'+role,ARM_PREDICTION)
                runner.run_arm(stack,root,role,data/'requests.jsonl',state,pilot=True)
                base=stack.base;g.acquire.close_role_stack(stack,role);stack=None
                batch=root/'batches'/('c001-'+role)
                if role=='gateway':save(batch/'configuration-verification.json',g.acquire.verify_actual_config(batch,'control-2ms'))
                g.bench.final_resources(batch);g.acquire.final_role_resources(batch,base);verify_frozen(root);seal(batch)
                from matrix_timed_verify_v1 import verify
                result=verify(batch,data/'labels.jsonl',cap=600,concurrency=1,arm='baseline' if role=='direct' else 'l3',protocol=root/'protocol-c001.json')
                write_new(batch/'matrix-integrity-verification.json',result)
                if result.get('passed') is not True:raise RuntimeError('Timed whole-population integrity failed')
                closure=parent_gate.native_parent_closure(batch);write_new(batch/'native-observer-parent-closure.json',closure)
                from record_end_observation_gate_v2 import verify as marker_verify
                marker=marker_verify(batch/'artifacts/native-record-end-v1',result['expected_UUID_start'],expected_count=result['issued_count'])
                write_new(batch/'record-end-observation-verification.json',marker);parent_gate.bind_parent_closure_to_gate(closure,marker)
                if marker.get('passed') is not True:raise RuntimeError('Native read-marker gate failed')
                write_new(batch/'native-processor-ownership-verification.json',processor_links(batch,result,marker))
                verify_frozen(root);g.bench.final_resources(batch);g.acquire.final_role_resources(batch,base)
                state.update(state='arm_closed',completed_windows=index+1);save(root/'checkpoint.json',state)
            state.update(state='complete',capture_integrity=True,formal_acceptance=False)
        except Exception as error:
            state.update(state='incomplete',failure=repr(error),traceback=traceback.format_exc());raise
        finally:
            if stack is not None:
                try:g.acquire.close_role_stack(stack,state.get('case','failed-owned-arm'))
                except Exception as error:state.update(state='incomplete',cleanup_failure=repr(error))
            state['finished_at_utc']=utc();save(root/'checkpoint.json',state)
            save(root/'auxiliary-wall-c001.json',{'actual_wall_seconds':time.monotonic()-started,'nominal_native_scoring_seconds':120,
                'precharge_seconds_per_activated_arm':CHARGE,'hold_seconds':HOLD,'scope':'wall includes dependencies/prime/export/drain/audit; not scoringduration'})
            g.bench.event(event='PHASE_CLOSED',phase=SCOPE,path=str(root),state=state['state'],completed_windows=state['completed_windows'],failure=state.get('failure'))
    return state


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('action',choices=('prepare','preflight','run'));args=parser.parse_args()
    if args.action=='prepare':value=prepare()
    elif args.action=='preflight':
        g=graph()
        with g.bench.dispatch_guard(SCOPE+'-preflight'):value=preflight()
    else:value=execute()
    print(json.dumps({'action':args.action,'state':value.get('state'),'scope':SCOPE,'formal_acceptance':False}))
