"""Merge the reviewed routing overlay without starting any service."""
import argparse,json,pathlib
import yaml
p=argparse.ArgumentParser();p.add_argument('--base',type=pathlib.Path,required=True);p.add_argument('--overlay',type=pathlib.Path,required=True);p.add_argument('--output',type=pathlib.Path,required=True);a=p.parse_args()
assert a.base.resolve()!=a.output.resolve() and not a.output.exists(),'Preserve the base and existing outputs'
base=yaml.safe_load(a.base.read_text());overlay=json.loads(a.overlay.read_text())
joint=overlay['routing']['first_token_joint'];routing=base['routing']
ids={e['id'] for m in base['models'] for e in m['endpoints']}
assert ids==set(joint['shared_gpu']),'Overlay topology does not match the base'
assert routing['strategy']=='first_token' and routing.get('max_concurrency_per_instance',0)==0
assert routing['admission']['enabled'] and routing['admission']['fallback']=='off'
assert all(routing['admission']['overrides'][id]['max_inflight_requests']==32 for id in ids),'Revalidate actual native node limits first'
assert joint['mode'] in ['shadow','enforce']
routing['first_token_joint']=joint
with a.output.open('x',encoding='utf-8') as output:output.write(yaml.safe_dump(base,sort_keys=False,allow_unicode=True))
a.output.chmod(0o600)
print(json.dumps({'output':str(a.output),'mode':joint['mode'],'nodes':len(ids),'native_slots':128,'service_started':False,'GPU_identity_recheck_required':True}))
