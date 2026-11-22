"""Closed-data accounting regression; never starts services or sends HTTP."""
from pathlib import Path
import copy
import gzip
import importlib.util
import json

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('_factorial_cost_fixture',HERE/'run.py')
run = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run)


def read(path):
    if not path.exists():path=Path(str(path)+'.gz')
    with (gzip.open(path,'rt',encoding='utf-8') if path.suffix=='.gz' else path.open(encoding='utf-8')) as stream:
        return json.load(stream)


def rows(path):
    if not path.exists():path=Path(str(path)+'.gz')
    with (gzip.open(path,'rt',encoding='utf-8') if path.suffix=='.gz' else path.open(encoding='utf-8')) as stream:
        for line in stream:
            if line.startswith('{'):
                yield json.loads(line)


full_batch = run.BASE/'h30/a02/batches/c030-gateway'
full_cost = run.checks.FULL_COST.__globals__['cost']
old_cost = read(full_batch/'backend-cost-verification.json')
access = {r['request_id']:r for r in rows(full_batch/'native/gateway.stdout.log') if r.get('msg')=='request'}
primes = [r['request_id'] for r in old_cost['requests'] if r['is_prime']]
units = {r['request_id']:r['independent_delivered_units'] for r in old_cost['requests']}
stages = full_cost._READ_DUAL(full_batch,lambda p:p if p.exists() else Path(str(p)+'.gz'))
quiescence = run.parent.retained.v3.validate_receipt(read(full_batch/'dual-backend-quiescence.json'))
value = full_cost.analyze({k:v for k,v in access.items() if k not in primes},stages,units,primes,'treatment',
                          quiescence['passed'],{k:access[k] for k in primes})
assert value['passed'] and value['count_complete'],value['issues']
hits = [k for k,r in access.items() if r.get('cache_status')=='HIT']
assert len(hits)==496 and all(access[k]['semantic_overlap_do_calls']==0 and not stages.get(k) for k in hits)
bad = copy.deepcopy(access)
bad[hits[0]]['semantic_overlap_do_calls']=1
assert not full_cost.analyze({k:v for k,v in bad.items() if k not in primes},stages,units,primes,'treatment',True,
                            {k:bad[k] for k in primes})['passed']
# The exact new full-lineage checker accepts the full six-process population
# before correctly rejecting this older reference's nondeterministic Mock mode.
try:
    full_cost._ACTUAL_DUAL(full_batch,lambda p:p if p.exists() else Path(str(p)+'.gz'))
except ValueError as error:
    assert str(error)=='Deterministic workload mode missing',str(error)
    historical_lineage_boundary = str(error)
else:
    raise AssertionError('Old C30 seed mode must not be passed as new deterministic-mode proof')

off_batch = run.BASE/'dg30v2/a02/batches/c030-gateway'
off = run.checks.RETAINED.PARENT.gates.cost_verify(off_batch,read(off_batch/'matrix-integrity-verification.json'),'gateway')
assert off['passed'] and off['count_complete'],off['issues']
result = {'passed':True,'zero_load':True,'new_performance_evidence':False,
          'full_accounting':{'reference':str(full_batch),'requests_including_primes':len(access),
                            'HIT_Do0_count':len(hits),'Do_calls':value['total_known_Do_calls_including_four_primes'],
                            'full_dependency_population_accepted_before_seed_rejection':True,
                            'historical_reference_new_plan_boundary':historical_lineage_boundary},
          'off_accounting':{'reference':str(off_batch),'Do_calls':off['total_known_Do_calls_including_four_primes']},
          'negative_HIT_with_backend_Do_rejected':True,
          'limitation':'No new DG22/full native load or full service startup has been tested; historical full reference predates deterministic-request-seed mode.'}
run.run.save(HERE/'cost-adapter-regression.json',result)
print(json.dumps(result))
