"""Offline production-entry gate checks, stopping before plan/services creation."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'ict-industry-education-innovation-develop/tests/l3-acceptance'))
import extreme_load as E
import tempfile
import shutil
import json

root=Path(__file__).resolve().parents[1]
checks=[]
class AcceptedBeforePlan(Exception):
    pass
def no_service(*args,**kwargs):
    raise AcceptedBeforePlan('identity/resource setup gate reached; no plan/service/HTTP')
original=E.make_plan
E.make_plan=no_service
try:
    variants=[('exact-positive',{}),('wrong-arm',{'arm':'G'}),('wrong-duration',{'seconds':180}),
              ('wrong-seed',{'seed':2026110102}),('wrong-stage',{'stage':'formal'}),
              ('stop-injection',{'stop_after':2}),('changed-window',{'mutate_window':True}),
              ('old-C-protocol',{'old_C':True})]
    for label,overrides in variants:
        with tempfile.TemporaryDirectory(prefix='finite-activation-') as directory:
            fixture=Path(directory)
            names=list(E.read(root/'frozen-input-bindings.json')['files'])+[
                'frozen-input-bindings.json','c/protocol-review.json','c/finite-admission.json',
                'c/observer-budget-review.json','main/finite-windows/f1-l1-cap-02-r1-o.json']
            for name in names:
                target=fixture/name
                target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copy2(root/name,target)
            (fixture/'main/execution-ledger.jsonl').write_text('',encoding='utf-8')
            args=dict(name='f1-l1-cap-02-r1-o',arm='O',rps=18,seconds=60,scenario='mixed',
                      seed=2026110101,stage='screen',stop_after=None)
            if overrides.pop('mutate_window',False):
                window=fixture/'main/finite-windows/f1-l1-cap-02-r1-o.json'
                with window.open('ab') as stream: stream.write(b'\n')
            if overrides.pop('old_C',False):
                old=fixture/'c/protocol-review.json'
                value=E.read(old);value['protocol_sha256']='0'*64
                old.write_text(json.dumps(value),encoding='utf-8')
            args.update(overrides)
            try:
                E.run_cell(fixture,**args)
                result='unexpected-return'
            except AcceptedBeforePlan:
                result='accepted-before-plan'
            except ValueError as error:
                result='rejected'; reason=str(error)
            expected='accepted-before-plan' if label=='exact-positive' else 'rejected'
            checks.append(dict(name=label,result=result,expected=expected,passed=result==expected))
finally:
    E.make_plan=original
receipt=dict(schema='finite_activation_offline_qa_v1',checks=checks,
    all_passed=all(c['passed'] for c in checks),services_started=0,HTTP_started=0,
    raw_decompressed=0,real_load_ledger_touched=False,
    protocol_sha256=E.sha(root/'protocol.json'),entry_sha256=E.sha(E.__file__))
E.save(root/'validation/finite-activation-gate.json',receipt)
print(json.dumps(receipt))
raise SystemExit(0 if receipt['all_passed'] else 1)
