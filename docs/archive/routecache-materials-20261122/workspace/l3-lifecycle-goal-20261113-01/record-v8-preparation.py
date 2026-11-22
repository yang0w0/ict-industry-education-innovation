"""Lightweight handoff metadata; never starts a model, compiler or test."""
import ast
import hashlib
import json
from pathlib import Path
import time
import sys

ROOT=Path(__file__).resolve().parent
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def read(path):return json.loads(path.read_text(encoding='utf-8'))
def save(path,value):
    with path.open('x',encoding='utf-8') as f:json.dump(value,f,indent=2,ensure_ascii=False)
name=sys.argv[1] if len(sys.argv)>1 else 'single-instance-prepared-v8'
assert Path(name).name==name
out=ROOT/'handoff'/name
out.mkdir(exist_ok=False)
names=['run_partitioned_lifecycle.py','rectangle_oracle.py','qdrant_fault_proxy.py','run_service.py','benchlib.py']
for name in names:ast.parse((ROOT/name).read_text(encoding='utf-8'))
save(out/'PREPARED.json',dict(status='AST_ONLY_NATIVE_NOT_RUN',timestamp_unix=time.time(),
    qualified=read(ROOT/'qualified/v8-answer/QUALIFIED.json')['binary_sha256'],
    scripts={n:sha(ROOT/n) for n in names},
    planned_commands=[
        'python -B run_partitioned_lifecycle.py single-lifecycle-v8-01 --single-instance --qualified v8-answer',
        'python -B run_partitioned_lifecycle.py single-lifecycle-fault-v8-01 --single-instance --qualified v8-answer --inject-fault'],
    prerequisites='Actual routing final return, known child windows idle, live process/port check, native disk preflight.',
    dual_instance_handoff='Optional two-instance code is prepared only, never dispatched or executed. Replicas line owns native dual-instance and fencing verification; reuse scripts only with a new local binding and window.',
    external_profiles='control-profiles-v8/FROZEN.json contains six complete controls bound to v8; exact native configs not measured, no final adoption.',
    scope='Single-instance logical H-to-L, actual deletion, hot protection, deleted-item reaccess/relearn, restart, committed-PUT/503 and blocked-recovery fault. No physical reclamation, performance, lease or generalization claim.'))
public=ROOT.parent/'routecache-parallel-20261113/holdout/public'
delivery=read(public/'DELIVERY.json')
for name in ['SOURCE-RESULT-SUMMARY.json','SOURCE-RESULT-SUMMARY.md']:
    assert sha(public/name)==delivery['files']['public/'+name]
summary=read(public/'SOURCE-RESULT-SUMMARY.json')
save(out/'PUBLIC-UTILITY-REVIEW.json',dict(source_summary_sha256=sha(public/'SOURCE-RESULT-SUMMARY.json'),
    status=summary['status'],scope=summary['scope'],public_only=True,
    arms={n:dict(admitted=v['seed_admission_allowed'],seeds=v['seed_admission_denominator'],
        exact_hits=v['by_category']['exact_control']['correct_l3_hit'],exact_total=v['by_category']['exact_control']['total'],
        nonexact_hits=v['nonexact_correct_l3_hits'],nonexact_total=v['nonexact_denominator'],reasons=v['reasons']) for n,v in summary['arms'].items()},
    inference='Controlled source v7 utility fails. Guard seed admission rejection and common retrieval rejection need independent development fixtures and stage counts. Causes are not proven by summary alone. No private data/GT/generator was read; do not tune or regrade on this exposed terminal set.',
    next='Preserve wrong-response guard; use fresh development cases to count admission/store/index/candidates/final decision separately. Nominate a newly frozen final candidate only after fixes, with an unseen final set.'))
print('v8 prepared scripts and public-only utility review frozen; native NOT_RUN')
