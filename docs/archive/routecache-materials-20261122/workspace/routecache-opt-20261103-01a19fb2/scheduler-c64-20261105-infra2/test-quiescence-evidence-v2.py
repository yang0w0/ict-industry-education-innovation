"""Full actual-evidence positive case and isolated bind-mutation negatives."""
import copy
import importlib.util
import json
from pathlib import Path
import time

HERE=Path(__file__).resolve().parent;BASE=HERE.parent
spec=importlib.util.spec_from_file_location('_quiescence_full_fixtures',HERE/'quiescence-validator-v2.py')
gate=importlib.util.module_from_spec(spec);spec.loader.exec_module(gate)
batch=BASE/'sc64i2/a01/batches/c064-gateway'
out=HERE/'quiescence-evidence-fixtures'/str(time.time_ns());out.mkdir(parents=True)
actual=gate.validate_evidence(batch,lambda p:p)
assert actual['passed']
closed=json.loads((batch/'native/closed.json').read_text('utf-8'))
first_stop=min(x['unix_ns'] for x in closed['process_exits'])
cases=[]


def mutated_json(name,path,mutate):
    value=json.loads(path.read_text('utf-8'));mutate(value)
    target=out/(name+'.json');target.write_text(json.dumps(value),encoding='utf-8')
    try:gate.validate_evidence(batch,lambda p:target if p==path else p)
    except ValueError as error:
        cases.append({'case':name,'rejected':True,'reason':str(error)})
        return
    raise AssertionError('Invalid full evidence accepted: '+name)


mutated_json('after-at-first-stop',batch/'native-snapshots/after/snapshot.json',lambda x:x.update(unix_ns=first_stop))
mutated_json('after-beyond-first-stop',batch/'native-snapshots/after/snapshot.json',lambda x:x.update(unix_ns=first_stop+1))
mutated_json('drain-before-after-snapshot',batch/'dual-backend-quiescence.json',lambda x:x['polls'][0].update(arm_elapsed_seconds=1.0))
mutated_json('missing-node',batch/'dual-backend-quiescence.json',lambda x:x['polls'][0]['nodes'].pop('mock-slow'))
mutated_json('wrong-actual-port',batch/'native/ready.json',lambda x:x['ports'].update({'mock-slow':x['ports']['mock-slow']+1}))
mutated_json('wrong-actual-node',batch/'native-snapshots/after/mock-slow-status.txt',lambda x:x.update(node_id='mock-a'))
mutated_json('wrong-final-completion-count',batch/'dual-backend-quiescence.json',lambda x:x['polls'][0]['nodes']['mock'].update(completed=1))
receipt={'passed':True,'full_actual_evidence_positive':True,'negative_count':len(cases),'cases':cases,
    'source_batch':str(batch),'native_sources_modified':False,'fixture_directory':str(out),
    'precise_quiescence_unix_ns':actual['precise_quiescence_unix_ns'],'new_business_requests':0}
(HERE/'quiescence-full-evidence-fixtures-v2.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(receipt))
