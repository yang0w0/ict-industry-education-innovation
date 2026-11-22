"""Narrow fake-clock/RAM fixtures for b2's precharge-only resource guard."""
from pathlib import Path
import ast
import copy
import hashlib
import importlib.util
import json
import sys
from types import SimpleNamespace
from unittest.mock import patch

BASE = Path(__file__).resolve().parents[2]
SEAL = BASE/'dual-track-20261104-01a1a60b/route-b'
for p in (BASE, SEAL): sys.path.insert(0, str(p))
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
ledger = sha(BASE/'load-ledger.jsonl')
spec = importlib.util.spec_from_file_location('independent_b22_attempt2', SEAL/'native_do_binding_v22_attempt2.py')
adapter = importlib.util.module_from_spec(spec); spec.loader.exec_module(adapter)
module, c = adapter.module, adapter.c
protocol, graph = c.verify_frozen(64, module.ROOT)
plan_path = SEAL/'native-do-plan-v22-attempt2.json'
plan = json.loads(plan_path.read_text('utf-8'))
checks = {'actual_freeze_verify_passed': True,
    'same_parent_binding_pinned': sha(adapter.PINNED) == adapter.PINNED_SHA == 'fd96e2802af31b5b864bdb5b93e7a11367741c60b6fc7f4fa0a69f7e927e9650',
    'current40262_floor': module.INHERITED == graph.bench.charged() == 40262,
    'fresh_b2_no_b1_D_reuse': module.ROOT.name == 'b2' and protocol['new_native_arms'] == ['direct', 'gateway'] and adapter.STABLE['previous_attempt']['b1_direct_reused_in_this_pair'] is False,
    'policy_frozen_and_owner_script_bound': plan['stable_prearm_headroom'] == adapter.STABLE and plan['script_sha256'].get('dual-track-20261104-01a1a60b/route-b/native_do_binding_v22_attempt2.py') == sha(SEAL/'native_do_binding_v22_attempt2.py'),
    'guard_rebound_in_actual_execute_globals': c.execute.__globals__['preflight'] is adapter.preflight,
    'old_native12GiB_guard_preserved': module.HEADROOM == 12*1024**3 and '_NATIVE_START_HEADROOM(root, out / "native-start-headroom.json")' in c.runner_source(64),
    'all_original_budget_resource_and_workload_gates': all(plan[k] == v for k, v in {'arm_prediction_bytes':450*1024**2,'pair_prediction_bytes':900*1024**2,'arm_charge_seconds':250,'pair_charge_seconds':500,'protected_hold_seconds':14640,'outer_seconds':240,'native_start_headroom_bytes':12*1024**3}.items()) and protocol['tier'] == {'C':64,'workers':8,'record_processors':4,'cap':6000,'duration':60,'grace':120}}
tree = ast.parse(module.adapted_source())
execute = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'execute')
calls = [n for n in ast.walk(execute) if isinstance(n, ast.Call)]
preflights = [n for n in calls if isinstance(n.func, ast.Name) and n.func.id == 'preflight']
charges = [n for n in calls if any(k.arg == 'event' and isinstance(k.value, ast.Constant) and k.value.value == 'LOAD_CHARGED_BEFORE_ACTIVATION' for k in n.keywords)]
checks['initial_and_second_arm_guard_before_charge_source_order'] = len(preflights) == 2 and len(charges) == 1 and all(n.lineno < charges[0].lineno for n in preflights)

receipts = []
def capture(path, value): receipts.append((str(path), copy.deepcopy(value)))

class Clock:
    def __init__(self): self.value = 0
    def now(self): return self.value
    def sleep(self, delay): self.value += delay

floor = 16*1024**3
cases = []
for name, values, short, interrupt in [('all_high', [floor]*7, False, False), ('middle_dip', [floor, floor, floor-1, floor, floor, floor, floor], False, False), ('first15GiB', [15*1024**3], False, False), ('short_span', [floor]*7, True, False), ('interrupted', [floor]*7, False, True)]:
    clock = Clock(); sequence = iter(values); beginning = len(receipts)
    def memory(): return next(sequence)
    def sleep(delay):
        if interrupt: raise KeyboardInterrupt('independent fixture only')
        if not short: clock.sleep(delay)
    error = None
    with patch.object(module.parent, 'write_new', capture):
        try: adapter.stable_headroom(module.ROOT, 64, 2, memory=memory, clock=clock.now, sleep=sleep)
        except BaseException as failure: error = type(failure).__name__
    saved = receipts[-1][1]
    cases.append({'case':name,'error':error,'receipt':saved})
    expected = name == 'all_high'
    checks[name+'_accepted_or_rejected_with_saved_samples'] = len(receipts) == beginning+1 and saved['admitted'] is expected and ((error is None) is expected)
    if name == 'all_high': checks['seven_samples_span30s'] = len(saved['samples']) == 7 and saved['samples'][-1]['elapsed_seconds'] == 30
    if name == 'middle_dip': checks['single_observed_dip_fails_without_retry_to_pass'] = len(saved['samples']) == 3 and saved['samples'][-1]['available_memory_bytes'] == floor-1

# The actual composite preflight must call stable, then original checks, then
# recheck RAM before returning to execute's charge/start statement.
composite = []
real_sha = module.parent.sha
for remaining, final_available in [(2,floor),(1,floor),(1,floor-1)]:
    order = []; beginning = len(receipts)
    witness = module.ROOT/'fixture-only-stable-witness.json'
    def stable(root, concurrency, left): order.append(('stable',left)); return witness
    def original(concurrency, root, left): order.append(('original',left)); return {'remaining_arms':left}
    def memory(): order.append(('final_memory',remaining)); return SimpleNamespace(available=final_available)
    def digest(path):
        if Path(path) == witness: return 'f'*64
        for recorded, value in reversed(receipts):
            if Path(recorded) == Path(path): return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()
        return real_sha(path)
    error = None
    with patch.object(adapter, 'stable_headroom', stable), patch.object(adapter, '_preflight', original), patch.object(c.psutil, 'virtual_memory', memory), patch.object(module.parent, 'write_new', capture), patch.object(module.parent, 'sha', digest):
        try: result = adapter.preflight(64, module.ROOT, remaining)
        except RuntimeError: error = 'RuntimeError'
    saved = receipts[-1][1]; expected = final_available >= floor
    checks['composite_'+repr((remaining,final_available))] = order == [('stable',remaining),('original',remaining),('final_memory',remaining)] and len(receipts) == beginning+1 and saved['admitted'] is expected and ((error is None) is expected)
    composite.append({'remaining_arms':remaining,'order':order,'final_available':final_available,'error':error,'receipt':saved})

checks['fake_fixtures_did_not_create_runtime_RAM_receipts'] = not list(module.ROOT.glob('stable-headroom-*.json'))
checks['ledger_unchanged_no_dispatch'] = sha(BASE/'load-ledger.jsonl') == ledger and not (module.ROOT/('dispatch-'+c.tag(64)+'.json')).exists()
print(json.dumps({'accepted':all(checks.values()),'checks':checks,'stable_cases':cases,'composite_cases':composite,'plan_sha256':sha(plan_path),'protocol_sha256':sha(module.ROOT/('protocol-'+c.tag(64)+'.json')),'wrapper_sha256':sha(SEAL/'native_do_binding_v22_attempt2.py'),'ledger_sha256':ledger,'fake_fixture_scope':'Injected clock/RAM and in-memory receipt writer only; zero live admission, real wait, service, or charge.'},ensure_ascii=True))
if not all(checks.values()): raise SystemExit(1)
