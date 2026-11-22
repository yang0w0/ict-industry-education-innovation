"""Legal minimal-path dependency group; fresh namespace after rejected startup."""
import copy
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('_min_slot_v2', HERE / 'execute-min-v2.py')
v2 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v2)
extension = v2.extension
run = extension.run
old_graph = run.graph
NEW = run.BASE / 'ov05m3'


def graph(kind):
    g = old_graph(kind)
    if kind == 'min':
        prior = g.Stack
        class MinStack(prior):
            def set_role(self, role):
                super().set_role(role)
                self.template['cache']['l3']['enabled'] = False
        g.Stack = MinStack
    return g


run.graph = graph
run.CAMPAIGN = NEW


def prepare():
    if NEW.exists():
        raise FileExistsError(NEW)
    g = graph('min')
    identity = g.acquire.verify_identity(run.engine.ROOT, run.engine.SEAL)
    NEW.mkdir()
    (NEW/'data').mkdir()
    for name in ('requests.jsonl','labels.jsonl','workload-audit.json'):
        shutil.copyfile(run.BASE/'ov05/data'/name, NEW/'data'/name)
    configuration = g.acquire.YAML(typ='safe').load(g.native.ASSETS['business_template'][0].read_text('utf-8'))
    configuration['cache']['enabled'] = False
    configuration['cache']['l3'].update(enabled=False,execution_core='staged',overlap_upstream=False,acquire_timeout_ms=2)
    private = NEW/'check-config.yaml'
    with private.open('x',encoding='utf-8') as f:
        g.acquire.YAML().dump(configuration,f)
    argv=[identity['diagnostic_binary']['path'],'-config',str(private),'-check-config']
    check=subprocess.run(argv,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW,
                         env={**os.environ,'MAAS_GATEWAY_PROJECT_ROOT':identity['source_root']},timeout=20)
    (NEW/'check-config.log').write_bytes(check.stdout)
    if check.returncode:
        raise RuntimeError('Legal minimal config rejected; no native load')
    for index in (6,7):
        root=NEW/f'a{index:02d}';root.mkdir()
        protocol=run.read(run.BASE/f'ov05/a{index:02d}/protocol.json')
        protocol.update(input_file=str(NEW/'data/requests.jsonl'),labels_file=str(NEW/'data/labels.jsonl'),
                        minimal_dependency_group={'cache.enabled':False,'cache.l3.enabled':False},
                        supersedes_only_unexecuted_or_startup_invalid_minimal_config=True)
        run.save(root/'protocol.json',protocol)
    binding={'at_utc':run.utc(),'parent_plan_sha256':run.sha(run.PLAN),
             'files':{str(p):run.sha(p) for p in (Path(__file__),HERE/'execute-min-v2.py',HERE/'execute.py')},
             'configuration_check':{'argv':argv,'exit_code':check.returncode,'log_sha256':run.sha(NEW/'check-config.log')},
             'failed_arm_retained':str(run.BASE/'ov05/a06'),'failed_native_started':False,'additional_charge_max_seconds':250,
             'original_charge_and_protected_hold_not_refunded':True,'new_expected_total_charge_seconds':44512,
             'original_gateway_and_native_capture_unchanged':True,
             'matrix_change':'Only replace failed and unexecuted min slots with legal dependent-off config; AB/BA and all other slots retained'}
    run.save(HERE/'minimal-dependency-amendment.json',binding)
    print(json.dumps({'prepared':True,'check_config_exit':0,'new_root':str(NEW)}))


if __name__=='__main__':
    if sys.argv[1]=='prepare':
        prepare()
    else:
        index=int(sys.argv[1]);assert index in (6,7) and extension.kind=='min'
        binding=run.read(HERE/'minimal-dependency-amendment.json')
        for name,digest in binding['files'].items():
            assert run.sha(Path(name))==digest
        assert binding['parent_plan_sha256']==run.sha(run.PLAN)
        run.save(NEW/f'a{index:02d}/minimal-dependency-amendment.json',binding)
        run.execute_one(index)
