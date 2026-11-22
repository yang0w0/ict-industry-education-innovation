"""Run actual four-branch start_arm/config validators with no processes/network.

Only process creation/readiness, network replies, port reservation and asset
rehashing are fixture stubs. Actual constructors/templates/YAML producers and
all original/new configuration validators run. Existing fake plans force the
PLAN.exists guards; missing/wrong identity bindings must fail each branch.
"""
from pathlib import Path
import copy
import hashlib
import importlib.util
import json
import subprocess
import sys
import tempfile
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('infra2_runtime_fixture',HERE/'run.py')
r=importlib.util.module_from_spec(spec);spec.loader.exec_module(r)


def sha_config(value):return hashlib.sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()


def normalizer(g,config):
    if config in ('B','D'):return g.acquire.normalized_config
    for cls in g.Stack.__mro__:
        f=cls.__dict__.get('start_arm')
        if f and hasattr(f,'__globals__') and 'normalized' in f.__code__.co_names:
            return f.__globals__['normalized']
    raise AssertionError('Actual disabled-cache normalizer not found')


def actual_start(config,directory,plan,derive=False,port_shift=0,change_threshold=False):
    g=r.core.graph(config)
    normalize=normalizer(g,config)
    root=directory/'a01';root.mkdir(parents=True)
    stackroot=root/'c030';stackroot.mkdir()
    out=root/'batches/c030-gateway';out.mkdir(parents=True)
    planfile=directory/'fake-existing-plan.json'
    planfile.write_text(json.dumps(plan),'utf-8')
    assert planfile.exists()
    saved=r.core.run.PLAN
    r.core.run.PLAN=planfile
    observed={'spawns':[],'readiness':[],'net_calls':[],'derived':None,'plan_existed':True,'plan_keys_read':[]}
    class Probe(dict):
        def __init__(self,value,prefix='plan'):super().__init__(value);self.prefix=prefix
        def __getitem__(self,key):
            observed['plan_keys_read'].append(self.prefix+'.'+str(key))
            value=super().__getitem__(key)
            return Probe(value,self.prefix+'.'+str(key)) if isinstance(value,dict) else value
    original_read=r.core.run.read
    def tracked_read(path):
        value=original_read(path)
        return Probe(value) if Path(path)==planfile else value
    r.core.run.read=tracked_read
    class FakePopen:
        returncode=None
        def poll(self):return None
    class Fixture(g.Stack):
        def _verify_assets(self):self._write(self.base/'asset-verification.json',{'fixture_only':True,'real_asset_rehash_skipped':True})
        def _reserve(self,name):
            self._ports[name]={'mock':41001,'mock-slow':41002,'gateway':41003,'qdrant_http':41004,'qdrant_grpc':41005,'embedding':41006,'reranker':41007}[name]+port_shift
            return self._ports[name]
        def _spawn(self,name,argv,directory,ports=(),scope='dependency'):
            observed['spawns'].append({'role':name,'argv':self._redact(list(argv)),'scope':scope})
            record={'name':name,'scope':scope,'stopped':False,'pid':None,'create_time':None,'popen':FakePopen(),'captures':[]}
            self.processes.append(record);return record
        def _wait(self,record,url,timeout=120):
            observed['readiness'].append(url)
            if url.endswith('/readyz') and derive:
                actual=self.yaml.load((self._arm['directory']/'private/gateway.yaml').read_text('utf-8'))
                normalized=normalize(actual,self._ports)
                digest=sha_config(normalized)
                observed['derived']={'normalized_sha256':digest,'normalized_config':normalized}
                value=json.loads(planfile.read_text('utf-8'))
                value['normalized_config_sha256']=digest
                value.setdefault('normalized_config_sha256_by_configuration',{})[config]=digest
                planfile.write_text(json.dumps(value),'utf-8')
        def _json(self,url,body=None,**kwargs):observed['net_calls'].append({'url':url,'method':kwargs.get('method')});return {'result':{'points_count':0},'status':'ok'}
        def stop_arm(self):self._arm=None
    try:
        # Any accidental real process or network use fails instead of escaping
        # this fixture; public run admission/budget are never invoked here.
        with patch.object(subprocess,'Popen',side_effect=AssertionError('real Popen forbidden')):
            stack=Fixture(stackroot,capacity=1024,base_name='nt',owner_root=root)
            stack.set_role('gateway')
            if change_threshold:stack.template['cache']['l3']['score']['threshold']=.54
            stack._dependencies_ready=True
            for name in ('qdrant_http','qdrant_grpc','embedding','reranker'):stack._reserve(name)
            stack.start_arm('l3',out,'c030-gateway')
            verification=json.loads((out/'configuration-verification.json').read_text('utf-8'))
            second=json.loads((out/'factorial-config-binding-verification.json').read_text('utf-8'))
            private=stack.yaml.load((out/'native/private/gateway.yaml').read_text('utf-8'))
            observed.update(passed=True,original_normalized_sha256=verification['normalized_sha256'],new_binding_passed=second['passed'],
                            cache_enabled=private['cache']['enabled'],L3_enabled=private['cache']['l3']['enabled'],
                            decode_guard_enabled=(private['routing'].get('decode_guard') or {}).get('enabled',False))
            assert [v['role'] for v in observed['spawns']]==['mock','mock-slow','gateway']
            assert observed['cache_enabled']==observed['L3_enabled']==(config in ('B','D'))
            assert observed['decode_guard_enabled']==(config in ('C','D'))
            assert all('-routing' in v['argv'] and v['argv'][v['argv'].index('-routing')+1]=='dynamic' for v in observed['spawns'] if v['role']=='gateway')
            return observed
    finally:r.core.run.PLAN=saved;r.core.run.read=original_read


def main():
    results={};bindings={};negatives=[]
    with tempfile.TemporaryDirectory(prefix='actual-start-fixture-',dir=HERE) as temp:
        parent=Path(temp)
        for config in ('A','B','C','D'):
            root=parent/('derive-'+config);root.mkdir()
            seed={'normalized_config_sha256':'DERIVATION_ONLY_NOT_VALIDATED',
                  'normalized_config_sha256_by_configuration':{k:'DERIVATION_ONLY_NOT_VALIDATED' for k in ('A','B','C','D')}}
            row=actual_start(config,root,seed,derive=True)
            bindings[config]=row['derived']['normalized_sha256']
            results[config]={'derivation':row}
        assert bindings['A']==bindings['C'],'Original off normalizer must exclude only the declared guard difference'
        frozen={'normalized_config_sha256':bindings['A'],'normalized_config_sha256_by_configuration':bindings}
        for config in ('A','B','C','D'):
            root=parent/('validate-'+config);root.mkdir()
            results[config]['validation']=actual_start(config,root,copy.deepcopy(frozen),port_shift=100)
            assert results[config]['validation']['original_normalized_sha256']==bindings[config]
            for failure in ('wrong_compatibility_hash','missing_compatibility_key','wrong_variant_hash','missing_variant_key','changed_score_threshold'):
                if config in ('B','D') and failure in ('wrong_compatibility_hash','missing_compatibility_key'):continue
                bad=copy.deepcopy(frozen)
                if failure=='wrong_compatibility_hash':bad['normalized_config_sha256']='0'*64
                elif failure=='missing_compatibility_key':del bad['normalized_config_sha256']
                elif failure=='wrong_variant_hash':bad['normalized_config_sha256_by_configuration'][config]='0'*64
                elif failure=='missing_variant_key':del bad['normalized_config_sha256_by_configuration'][config]
                root=parent/(failure+'-'+config);root.mkdir()
                try:actual_start(config,root,bad,port_shift=200,change_threshold=failure=='changed_score_threshold')
                except (KeyError,RuntimeError) as error:negatives.append({'configuration':config,'failure':failure,'rejected':True,'reason':str(error)})
                else:raise AssertionError('Wrong/missing normalization binding unexpectedly accepted')
    receipt={'schema':'C30_four_actual_start_arm_no_process_fixture_v1','passed':True,'branches':results,'negative_cases':negatives,
             'services_started':0,'network_calls_dispatched':0,'new_business_requests':0,
             'limits':'Real start_arm/template/normalization validators only; fake process/readiness/network/dependency availability do not prove live integration.'}
    binding={'schema':'C30_actual_four_configuration_normalization_bindings_v1',
             'normalized_config_sha256_by_configuration':bindings,'validated_all_four_actual_start_arm':True,
             'normalization':'A/C original scheduler projection excluding decode_guard as already contracted; B/D original full-cache projection retains every field, including guard when present',
             'fresh_identity_check':'second actual start_arm pass changes all ports/secrets/collection identity; identical normalized hashes required',
             'services_started':0,'new_business_requests':0}
    for name,value in [('start-arm-validation.json',receipt),('normalized-config-bindings.json',binding)]:
        path=HERE/name
        if path.exists():raise FileExistsError('Preserve prior fixture receipt')
        path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n','utf-8')
    print(json.dumps({'passed':True,'bindings':bindings,'negative_cases':len(negatives),'services_started':0}))


if __name__=='__main__':main()
