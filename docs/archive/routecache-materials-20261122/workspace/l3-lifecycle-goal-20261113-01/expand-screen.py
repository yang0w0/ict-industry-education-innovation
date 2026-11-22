"""Add missing tuning stressors without opening held-out outcomes."""
import copy
import json
from pathlib import Path
import random

root=Path(__file__).resolve().parent
out=root/'search/coarse-03'
out.mkdir(exist_ok=False)
spec=json.loads((root/'search/coarse-02/spec.json').read_text(encoding='utf-8'))
split=json.loads((root/'dataset-split.json').read_text(encoding='utf-8'))
keys=list(split['tuning_intents'])
random.Random(2026111303).shuffle(keys)
rotating=copy.deepcopy(spec['scenarios'][0])
rotating['name']='six-rotating-hotsets-over-capacity'
rotating['events']=[]
for pair in range(1152):
    rotating['events'].append(dict(at_seconds=pair*2,key=f'rotating-new/{pair}',cohort='NEW'))
    key=keys[(pair//96%6)*96+(pair%96)]
    rotating['events'].append(dict(at_seconds=pair*2+1,key=key,cohort='REPEAT'))
delayed=copy.deepcopy(spec['scenarios'][0])
delayed['name']='new-then-delayed-repeat'
delayed['events']=[]
for pair in range(900):
    delayed['events'].append(dict(at_seconds=pair*2,key=f'delayed/{pair}',cohort='NEW'))
    delay=[20,100,300][pair//300]
    key=f'delayed/{pair-delay}' if pair>=delay else keys[pair%64]
    delayed['events'].append(dict(at_seconds=pair*2+1,key=key,cohort='REPEAT'))
fresh=copy.deepcopy(spec['scenarios'][0])
fresh['name']='fresh-history-stable-hotset'
for seed in fresh['initial']:
    seed.update(frequency=0,last_hit_seconds=None)
spec['scenarios'].extend([rotating,delayed,fresh])
spec['phase']='expanded-tuning-coarse-03'
spec['expansion_reason']='Initial hotset count was below capacity and preheated history favored never-hit-only scoring. Added rotating 576 intents, delayed NEW-to-REPEAT reuse, and zero-history seeds.'
spec['parent_screen']='search/coarse-02'
with (out/'spec.json').open('x',encoding='utf-8') as stream:json.dump(spec,stream,indent=2,ensure_ascii=False)
state=json.loads((root/'search-state.json').read_text(encoding='utf-8'))
state.update(phase='EXPANDED_TUNING_AND_REAL_PREFLIGHT',completed=state['completed']+[
    'Full Go regression/build/structure checks-04 passed before paging change',
    '72 directed assertions/subtests passed after paging change',
    'Lifecycle/memo/paged warm race check passed',
    '540 weighted combinations + 4 controls screened; 154 distinct action traces',
    'Archived source 803 SHA bindings verified; missing historical review directory recorded without reconstruction'],
    pending=['Full regression after paged warming','Expanded coarse and joint refinement/boundary/convergence',
             'Private-bank runtime and lifecycle validation','Independent paired service and heldout validation','Final report/profile'],
    next_action='Finish expanded tuning and private-bank smoke before service candidate comparisons')
(root/'search-state.json').write_text(json.dumps(state,indent=2,ensure_ascii=False),encoding='utf-8')
print(json.dumps(dict(scenarios=len(spec['scenarios']),events=sum(len(s['events']) for s in spec['scenarios']))))
