"""Cache-disabled slot observations are explicitly inapplicable, never zero."""
import importlib.util
import inspect
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('_disabled_validation_extension', HERE / 'execute.py')
extension = importlib.util.module_from_spec(spec)
spec.loader.exec_module(extension)
whole = extension.whole
source = inspect.getsource(whole.gateway_observations)
before = """        captures[tag],problems=observed.validate_slot_stats(audit.json_file(batch/f'native/cache-stats-{tag}.json'))
        for problem in problems:audit.bad('slot_schema:'+problem,tag)"""
after = """        payload=audit.json_file(batch/f'native/cache-stats-{tag}.json')
        if not isinstance(payload,dict) or payload.get('enabled') is not False or set(payload)!={'enabled','note'}:
            audit.bad('disabled_cache_actual_debug_schema',tag)
        captures[tag]={'applicable':False,'reason':'actual cache.enabled=false'}"""
if source.count(before) != 1:
    raise RuntimeError('Original slot observation gate changed')
source = source.replace(before, after)
before = "'slot_coverage':observed.slot_stats_coverage(captures)"
after = "'slot_coverage':{'applicable':False,'reason':'actual cache.enabled=false','population':None,'snapshots':captures}"
if source.count(before) != 1:
    raise RuntimeError('Original coverage gate changed')
source = source.replace(before, after)
namespace = dict(whole.__dict__)
exec(compile(source, str(__file__)+'::disabled-slot-NA-retain-transport-gates', 'exec'), namespace)
whole.gateway_observations = namespace['gateway_observations']

if __name__ == '__main__':
    path = HERE / 'disabled-slot-extension-freeze.json'
    if sys.argv[1] == 'freeze':
        extension.selftest()
        if path.exists():
            raise FileExistsError(path)
        extension.run.save(path, {'at_utc':extension.run.utc(),
            'parent_plan_sha256':extension.run.sha(extension.run.PLAN),
            'files':{str(p):extension.run.sha(p) for p in (Path(__file__),HERE/'execute.py')},
            'reason':'Disabled cache has no workflow slots; validate exact enabled=false response and retain all native/SSE/header/scalar/backend gates',
            'native_capture_changed':False})
        print(json.dumps({'disabled_slot_extension_frozen':True}))
    else:
        assert extension.kind == 'min'
        freeze=extension.run.read(path)
        for name,digest in freeze['files'].items():
            assert extension.run.sha(Path(name))==digest
        assert freeze['parent_plan_sha256']==extension.run.sha(extension.run.PLAN)
        index=int(sys.argv[1]);root=extension.run.CAMPAIGN/f'a{index:02d}'
        extension.run.save(root/'disabled-slot-extension-binding.json',freeze)
        extension.run.execute_one(index)
