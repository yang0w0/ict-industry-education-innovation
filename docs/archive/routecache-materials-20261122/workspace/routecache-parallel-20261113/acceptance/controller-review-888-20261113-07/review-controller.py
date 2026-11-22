"""Executable review of the copied ordinary controller; no live backend is exposed."""
import argparse
import copy
import importlib.util
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parent
REVIEW_ONLY=True


def read(p):return json.loads(Path(p).read_text('utf-8-sig'))


def load_legacy(bundle):
    directory=Path(bundle)/'legacy/executor'
    sys.path.insert(0,str(directory))
    import host_controller,phase_worker,profiles
    return host_controller,phase_worker,profiles


def require(value,message):
    if not value:raise ValueError(message)


def validate_drain_record(record):
    require(record.get('msg')=='semantic_shutdown_drained','missing exact888 drain acknowledgement')
    for key in ['http_drained','worker_joined']:require(record.get(key) is True,'drain gate: '+key)
    require(record.get('forced_cancel') is False,'forced semantic cancel')
    for key in ['pending_semantic_tasks','active_work_after_join','profile_failures_during_drain']:
        require(type(record.get(key)) is int and record[key]==0,'nonzero/unknown drain gate: '+key)
    require(record.get('drain_budget_ms')==8000 and type(record.get('elapsed_ms')) in (int,float) and
            0<=record['elapsed_ms']<=8000,'drain budget/elapsed mismatch')
    return record


def read_closed_drain_log(path):
    records=[];requested=[]
    with Path(path).open(encoding='utf-8-sig') as stream:
        for line in stream:
            try:row=json.loads(line)
            except ValueError:
                # Gateway stdout includes an ordinary startup banner. It is not
                # a semantic event; malformed JSON/event-looking lines are never skipped.
                if line.lstrip().startswith('{') or 'semantic_shutdown_' in line:
                    raise ValueError('malformed structured shutdown evidence')
                continue
            require(isinstance(row,dict),'non-object structured gateway evidence')
            if row.get('msg')=='semantic_shutdown_failed':raise ValueError('gateway reported semantic shutdown failure')
            if row.get('msg')=='semantic_shutdown_drained':records.append(row)
            if row.get('msg')=='semantic_shutdown_drain_requested':requested.append(row)
    require(len(records)==len(requested)==1,'missing/duplicate drain request or acknowledgement')
    return validate_drain_record(records[0])


class ClosedEvidenceAdapter:
    """Pure post-close extension for the owning backend; never constructs a backend.

    Future official composition: wrap an already-admitted NativeBackend. This review
    never instantiates NativeBackend or calls its Windows/network methods.
    """
    def __init__(self,admitted_backend):self.base=admitted_backend
    def __getattr__(self,key):return getattr(self.base,key)
    def read_phase(self,binding):
        closed,native=self.base.read_phase(binding)
        if 'gateway' in binding['roles']:
            root=Path(binding['data_root']).resolve()
            path=(root/binding['roles']['gateway']['stdout_relative']).resolve()
            require(path.is_relative_to(root),'drain evidence escaped phase data')
            closed=dict(closed,semantic_shutdown_888=read_closed_drain_log(path))
        return closed,native


def inspect(bundle):
    bundle=Path(bundle).resolve();meta=read(bundle/'BUNDLE.json');plan=read(bundle/'PLAN.json')
    import hashlib
    for relative,wanted in meta['owned_files_sha256'].items():
        p=(bundle/relative).resolve()
        require(p.is_relative_to(bundle),'file escapes bundle')
        with p.open('rb') as f:actual=hashlib.file_digest(f,'sha256').hexdigest()
        require(actual==wanted,'bundle drift: '+relative)
    host,worker,profiles=load_legacy(bundle)
    require([x['phase_id'] for x in plan['phases']]==host.PHASES,'legacy full phase order changed')
    c32=[x for x in plan['phases'] if x['phase_id'].startswith('c32')]
    require([x['role'] for x in c32]==list('DGGDDG'),'not three DG/GD/DG pairs')
    config=read(bundle/'config/G-full.proposed.json')
    pins=read(bundle/'REVIEW-INPUT-SEAL.json')['binding']
    primary=next(x for x in config['models'] if x['name']=='DeepSeek33BV3')
    urls=[x['url'] for x in primary['endpoints']]
    require(urls==plan['topology']['direct_urls'] and len(set(urls))==2,'D and G upstream set differs')
    require(primary['backend_model']=='DeepSeek33BV3','D/G actual model labels differ')
    require(config['cache']['enabled'] and config['cache']['l3']['enabled'] and
            config['cache']['l2']['driver']=='memory' and config['cache']['l3']['mode']=='enforce','not full G')
    require(config['cache']['singleflight']['delivery_mode']=='complete_replay','unsafe replay mode')
    require(config['cache']['l3']['score']['threshold']>=.7 and config['cache']['l3']['score']['margin']>=.06,
            'safety threshold weakened')
    operations=[]
    for phase in plan['phases']:
        binding=read(bundle/phase['binding'])
        worker.validate_binding(binding,phase['phase_id'],meta['review_nonce'],execute=False)
        for name in ['mock-a','mock-b']:
            require(binding['roles'][name]['argv'][0]==pins['mock']['path'] and
                    binding['roles'][name]['executable_sha256']==pins['mock']['sha256'],'Mock version binding drift')
        if phase['role']=='D':require(set(binding['roles'])=={'mock-a','mock-b'},'D crosses a gateway')
        if phase['role'] in ('G','DIAG'):
            require(binding['roles']['gateway']['argv'][0]==pins['gateway']['path'] and
                    binding['roles']['gateway']['executable_sha256']==pins['gateway']['sha256'],'gateway version drift')
        steps,seconds=worker.operation_table(binding)
        if phase['phase_id'].startswith('c32'):
            require(binding['native']['concurrency']==32 and binding['native']['urls']==
                (urls if phase['role']=='D' else [plan['topology']['gateway_url']]),'native topology/shape drift')
            require(binding['native']['full_config_sha256']==meta['G_config_sha256'],'G configuration drift')
            require(binding['config']['sha256']==meta['G_config_sha256'],'complete config reference drift')
        operations.append(dict(phase=phase['phase_id'],seconds=seconds,ids=[x['id'] for x in steps]))
    return dict(status='VALID_REVIEW_ARTIFACTS_NOT_ADMITTED',plan=plan,operations=operations,
                formal_acceptance='NOT_EVALUATED',live_execution_available=False)


class OfflineBackend:
    """Only records simulated calls. No process, socket, token or ledger API exists."""
    def __init__(self,bundle,scenario='pass'):
        self.bundle=Path(bundle);self.plan=read(self.bundle/'PLAN.json');self.meta=read(self.bundle/'BUNDLE.json')
        self.scenario=scenario;self.trace=[];self.active=None;self.last=None;self.epoch=1_000_000_000
        self.nominal_legacy_fees=230;self.financial_provider=None
    def wall(self):self.epoch+=1_000_000;return self.epoch
    def event(self,name,**values):self.trace.append(dict(event=name,synthetic=True,**values))
    def bootstrap(self,packet):self.event('bootstrap',runtime_gates_satisfied=False)
    def prearm(self,item):
        phase=item['phase_id'];self.event('prearm',phase=phase)
        if self.scenario=='prearm:'+phase:raise RuntimeError('SIMULATED resource admission failure')
        p=next(x for x in self.plan['phases'] if x['phase_id']==phase)
        self.nominal_legacy_fees+=p['legacy_reference_fee_seconds']
        return read(self.bundle/p['binding']),dict(prearm_completed_unix_ns=self.wall(),budget_started_unix_ns=self.wall())
    def send(self,request):
        kind=request['type'];phase=request.get('phase');self.event(kind,phase=phase,seq=request['seq'])
        if self.scenario=='sequence' and kind=='phase_start':return dict(type='phase_started',phase=phase,next_seq=999)
        if kind=='phase_start':
            require(self.active is None,'overlapping phase');self.active=phase
            return dict(type='phase_started',phase=phase,next_seq=request['seq']+1)
        if kind=='phase_stop':
            require(self.active==phase,'wrong active phase');self.active=None
            return dict(type='phase_stopped' if request['phase_outcome']=='PASS' else 'phase_failed_cleaned',next_seq=request['seq']+1)
        require(kind=='end_session','unknown RPC');self.active=None
        return dict(type='session_ended',next_seq=request['seq']+1)
    def bind_phase(self,item,template,proof,started,start):
        phase=item['phase_id'];self.last=phase
        binding=copy.deepcopy(template);binding['deadline_unix_ns']=start+1400*10**9
        self.event('fresh_state',phase=phase,data=binding['data_root'],role=next(x['role'] for x in self.plan['phases'] if x['phase_id']==phase))
        return binding,dict(phase=phase),'a'*64
    def capture_diagnostic(self,binding):self.event('diagnostic101_simulated',phase=binding['phase_id'])
    def launch(self,request):
        phase=request['phase'];self.event('launch_simulated',phase=phase)
        if phase.startswith(('c32','c64')):
            self.event('four_primes_simulated',phase=phase,count=4,inside_measurement=False)
            self.event('native_profile_simulated',phase=phase)
        fail=self.scenario=='worker:'+phase
        att=dict(all_owned_closed=True,stdio_released=True,forced_job_cleanup=False,worker_pid=10001,
                 worker_creation_filetime_100ns=123456,synthetic=True)
        return dict(status='EXITED',exit_code=1 if fail else 0,launcher_attestation=att)
    def worker_finished(self,phase):self.event('worker_finished',phase=phase)
    def abort(self,binding,error):self.event('abort_simulated',phase=binding['phase_id'])
    def read_phase(self,binding):
        t=self.wall();bad=self.scenario=='pending:'+binding['phase_id']
        if 'gateway' in binding['roles']:
            record=dict(msg='semantic_shutdown_drained',http_drained=True,worker_joined=True,forced_cancel=False,
                pending_semantic_tasks=1 if bad else 0,active_work_after_join=0,profile_failures_during_drain=0,
                drain_budget_ms=8000,elapsed_ms=10)
            try:validate_drain_record(record)
            except ValueError:bad=True
        return dict(close_passed=not bad,last_api_end_ns=t,first_close_requested_unix_ns=t,
                    cleanup_deadline_unix_ns=t+40*10**9,all_business_closed=True,pending_semantic_tasks=1 if bad else 0),{}
    def wait_coverage(self,*args):self.event('coverage_simulated',phase=self.last)
    def finalize_phase(self,binding,closed,native,att,stop,outcome):
        self.event('finalize_simulated',phase=binding['phase_id'],outcome=outcome)
        return dict(state=outcome,synthetic=True)
    def finance_complete(self,phase,outcome,evidence):self.event('finance_complete_simulated',phase=phase,outcome=outcome)
    def finance_close(self,reason):self.event('finance_close_simulated',failure=reason is not None)
    def record(self,name,value):self.event(name,state=value.get('state'))


def simulate(bundle,scenario='pass'):
    inspected=inspect(bundle);host,_,_=load_legacy(bundle);meta=read(Path(bundle)/'BUNDLE.json')
    backend=OfflineBackend(bundle,scenario)
    packet=dict(session=dict(session_nonce=meta['review_nonce'],deadline_unix_ns=10**18),
                plan=dict(phase_inputs=[dict(phase_id=x['phase_id']) for x in inspected['plan']['phases']]))
    result=host.HostController(packet,backend,wall=backend.wall).run()
    return dict(scope='OFFLINE_SIMULATION_NOT_RUNTIME_PROOF',scenario=scenario,original_controller_result=result,
        trace=backend.trace,legacy_fee_counter_simulated=backend.nominal_legacy_fees,
        actual_charges=0,formal_admission='NO_GO',HTTP=0,native_processes=0)


def refuse_execute(bundle):
    if REVIEW_ONLY:raise PermissionError('REVIEW_ONLY: no official controller/group identity, actual approval or runtime gates; no activation path')


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['inspect','simulate','execute'])
    p.add_argument('--bundle',type=Path,required=True);p.add_argument('--scenario',default='pass');p.add_argument('--out',type=Path,required=True)
    args=p.parse_args();require(args.out.resolve().is_relative_to(ROOT),'output escaped review directory')
    try:
        if args.action=='execute':refuse_execute(args.bundle)
        value=inspect(args.bundle) if args.action=='inspect' else simulate(args.bundle,args.scenario)
        code=0
    except PermissionError as error:value=dict(status='REJECTED_REVIEW_ONLY',reason=str(error),HTTP=0,native_processes=0);code=2
    with args.out.open('x',encoding='utf8') as f:json.dump(value,f,ensure_ascii=False,indent=2)
    print(json.dumps(dict(output=str(args.out),status=value.get('status',value.get('scope')))))
    return code


if __name__=='__main__':raise SystemExit(main())
