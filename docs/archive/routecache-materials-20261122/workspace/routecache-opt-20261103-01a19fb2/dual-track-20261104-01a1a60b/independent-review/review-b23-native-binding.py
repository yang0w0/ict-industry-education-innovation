"""Runtime23 b3 source-readiness only; no live admission or dispatch."""
from pathlib import Path
import ast,copy,hashlib,importlib.util,json,sys
from types import SimpleNamespace
from unittest.mock import patch

BASE=Path(__file__).resolve().parents[2]
SEAL=BASE/'dual-track-20261104-01a1a60b/route-b23'
for p in (BASE,SEAL):sys.path.insert(0,str(p))
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
ledger=sha(BASE/'load-ledger.jsonl')
spec=importlib.util.spec_from_file_location('independent_runtime23_native',SEAL/'native_do_binding_v23.py')
adapter=importlib.util.module_from_spec(spec);spec.loader.exec_module(adapter)
module,c=adapter.module,adapter.c
protocol,g=c.verify_frozen(64,module.ROOT)
plan=json.loads((SEAL/'native-do-plan-v23.json').read_text('utf-8'))
checks={'actual_frozen_verify':True,'runtime23_identity':protocol['candidate']['revision']==23 and protocol['candidate']['diagnostic_binary']['sha256']=='a4f842a56472d3b62a9a2807ecc9f2f97445223a362ad03f13749b3231846c14',
    'current40262':module.INHERITED==g.bench.charged()==40262,
    'fresh_b3_D_O64':module.ROOT.name=='b3' and len(str(module.ROOT))==52 and protocol['new_native_arms']==['direct','gateway'] and protocol['tier']=={'C':64,'workers':8,'record_processors':4,'cap':6000,'duration':60,'grace':120},
    'only_modular_no_A_grace':plan['execution_core_by_role']=={'direct':None,'gateway':'modular'} and plan['overlap_upstream_by_role']=={'direct':None,'gateway':False},
    'original_resource_budget_limits':all(plan[k]==v for k,v in {'arm_prediction_bytes':450*1024**2,'pair_prediction_bytes':900*1024**2,'arm_charge_seconds':250,'pair_charge_seconds':500,'protected_hold_seconds':14640,'native_start_headroom_bytes':12*1024**3,'outer_seconds':240}.items()),
    'old_cost_gate_not_replaced':c._COST_GATE is module.cost.verify,
    'actual_execute_preflight_new_guard':c.execute.__globals__['preflight'] is adapter.preflight,
    'exact_stable_policy_reuse':plan['stable_prearm_headroom']==adapter.STABLE==adapter.prior.STABLE,
    'exact_AST_functions_reused':adapter.guard_source=='\n\n'.join(ast.get_source_segment(adapter.resource_source,n) for n in ast.parse(adapter.resource_source).body if isinstance(n,ast.FunctionDef) and n.name in ('stable_headroom','preflight')),
    'wrapper_and_borrowed_sources_bound':all(plan['script_sha256'].get(str(p.relative_to(BASE)).replace('\\','/'))==sha(p) for p in [SEAL/'native_do_binding_v23.py',adapter.BINDING,adapter.RESOURCES]),
    'native12GiB_prePopen_remains':module.HEADROOM==12*1024**3 and '_NATIVE_START_HEADROOM(root, out / "native-start-headroom.json")' in c.runner_source(64)}
tree=ast.parse(module.adapted_source());execute=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='execute');calls=[n for n in ast.walk(execute) if isinstance(n,ast.Call)];pre=[n for n in calls if isinstance(n.func,ast.Name) and n.func.id=='preflight'];charges=[n for n in calls if any(k.arg=='event' and isinstance(k.value,ast.Constant) and k.value.value=='LOAD_CHARGED_BEFORE_ACTIVATION' for k in n.keywords)]
checks['two_arm_checks_before_charge']=len(pre)==2 and len(charges)==1 and all(n.lineno<charges[0].lineno for n in pre)
receipts=[]
def capture(path,value):receipts.append((str(path),copy.deepcopy(value)))
floor=16*1024**3
for name,values,expected in [('seven_high',[floor]*7,True),('middle_dip',[floor,floor,floor-1],False)]:
    clock=[0.];memory=iter(values);error=None
    def sleep(delay):clock[0]+=delay
    with patch.object(module.parent,'write_new',capture):
        try:adapter.stable_headroom(module.ROOT,64,2,memory=lambda:next(memory),clock=lambda:clock[0],sleep=sleep)
        except RuntimeError:error='RuntimeError'
    receipt=receipts[-1][1]
    checks[name]=receipt['admitted'] is expected and ((error is None) is expected)
    if expected:checks['sample_span30']=len(receipt['samples'])==7 and receipt['samples'][-1]['elapsed_seconds']>=30
for remaining in (2,1):
    order=[];witness=module.ROOT/'fake-review-only.json';error=None
    def stable(*args):order.append('stable');return witness
    def original(*args):order.append('original');return {'remaining_arms':remaining}
    def memory():order.append('final');return SimpleNamespace(available=floor-1)
    with patch.dict(adapter.preflight.__globals__,{'stable_headroom':stable,'_preflight':original}),patch.object(c.psutil,'virtual_memory',memory),patch.object(module.parent,'write_new',capture),patch.object(module.parent,'sha',lambda path:'f'*64):
        try:adapter.preflight(64,module.ROOT,remaining)
        except RuntimeError:error='RuntimeError'
    checks['final_low_reject_remaining'+str(remaining)]=order==['stable','original','final'] and error=='RuntimeError' and receipts[-1][1]['admitted'] is False
checks['no_real_samples_dispatch_or_charge']=not list(module.ROOT.glob('stable-headroom-*.json')) and not (module.ROOT/('dispatch-'+c.tag(64)+'.json')).exists() and sha(BASE/'load-ledger.jsonl')==ledger
print(json.dumps({'accepted':all(checks.values()),'checks':checks,'fake_receipts':receipts,'fixture_scope':'Injected time/RAM and in-memory writer only; no live resource sampling, services, charge or pressure.','plan_sha256':sha(SEAL/'native-do-plan-v23.json'),'protocol_sha256':sha(module.ROOT/('protocol-'+c.tag(64)+'.json')),'wrapper_sha256':sha(SEAL/'native_do_binding_v23.py'),'ledger_sha256':ledger},ensure_ascii=True))
if not all(checks.values()):raise SystemExit(1)
