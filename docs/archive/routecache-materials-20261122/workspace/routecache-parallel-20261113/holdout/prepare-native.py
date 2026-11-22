"""Offline binding of already-frozen v7 controls to an isolated correctness workload."""
from copy import deepcopy
from pathlib import Path
import shutil
from types import SimpleNamespace
from common import ROOT, read, save, digest, verify_seal
from runner import bind

BASE=ROOT.parents[1]
CACHE=BASE/'l3-lifecycle-goal-20261113-01'

def differences(a,b,path=''):
    if isinstance(a,dict) and isinstance(b,dict):
        result=[]
        for key in sorted(set(a)|set(b)):
            if key not in a or key not in b:result.append(path+'/'+key)
            else:result.extend(differences(a[key],b[key],path+'/'+key))
        return result
    return [] if a==b else [path or '/']

def isolate(original,collection,readonly):
    cfg=deepcopy(original)
    cfg['server']['listen']='127.0.0.1:48090'
    cfg['auth'].update(api_keys=['sk-holdout-main','sk-holdout-other'],admin_api_keys=['sk-holdout-admin'],
        key_tenants={'sk-holdout-main':'holdout-main','sk-holdout-other':'holdout-other'})
    model=deepcopy(cfg['models'][0])
    model.update(name='holdout-eval',backend_model='holdout-eval',cache_revision='holdout-r1',
        endpoints=[dict(id='holdout-origin',url='http://127.0.0.1:48111',weight=1)])
    cfg['models']=[model]
    cfg['collector']['metrics_label_filters']=['model_name=holdout-eval']
    cfg['cache']['read_only']=readonly
    l3=cfg['cache']['l3'];l3['knowledge_revision']='holdout-kb-r1'
    l3['embedding']['endpoint']='http://127.0.0.1:48181/v1/embeddings'
    l3['reranker']['endpoint']='http://127.0.0.1:48182/rerank'
    l3['reuse_shadow']['endpoint']='http://127.0.0.1:48115/judge'
    l3['vector_store'].update(address='http://127.0.0.1:48333',collection=collection)
    assert l3['score']['threshold']==.7 and l3['score']['margin']==.06
    assert not l3['eviction']['enabled'] and not l3['query_memo']['enabled']
    return cfg

def main():
    verify_seal()
    dest=ROOT/'native/plan-v1';dest.mkdir(parents=True,exist_ok=False)
    frozen=read(CACHE/'control-profiles-v7/FROZEN.json')
    save(dest/'CONTROL-PROVENANCE.json',frozen)
    arms=[]
    for label,profile in [('G0','G0'),('guard','guard-only')]:
        info=frozen['profiles'][profile];p=CACHE/'control-profiles-v7'/info['path']
        assert digest(p.read_bytes())==info['sha256']
        original=read(p);save(dest/(label+'.original.json'),original)
        collection='holdout_v7_'+label.lower()+'_v1'
        seed=isolate(original,collection,False);query=isolate(original,collection,True)
        save(dest/(label+'.seed.json'),seed);save(dest/(label+'.readonly.json'),query)
        assert differences(seed,query)==['/cache/read_only']
        name='native-v7-'+label+'-v1'
        bind(SimpleNamespace(name=name,source=CACHE/frozen['source_export'],binary=CACHE/'qualified/v7-functional-gate/gateway.exe',
            config=dest/(label+'.readonly.json'),expected_source=frozen['source_zip_sha256'],expected_binary=frozen['binary_sha256'],
            kind='native_http',version='v7-functional-gate',nomination='Already-frozen v7 engineering control; correctness-only private namespace/origin topology; no performance adoption'))
        arms.append(dict(name=name,label=label,collection=collection,seed_config=(dest/(label+'.seed.json')).relative_to(ROOT).as_posix(),
            query_config=(dest/(label+'.readonly.json')).relative_to(ROOT).as_posix(),isolation_differences=differences(original,query),
            original_profile_sha256=info['sha256']))
    comparable=read(dest/'G0.readonly.json');other=read(dest/'guard.readonly.json')
    other['cache']['l3']['vector_store']['collection']=comparable['cache']['l3']['vector_store']['collection']
    assert differences(comparable,other)==['/cache/l3/answer_guard/enabled']
    vendor=dest/'vendor';vendor.mkdir()
    copies=[(CACHE/'service/guard-publication-wait-02/mock_judge.py','mock_judge.py'),
        (BASE/'l3-retrieval-opt-20261111-01/console_control_v5.py','console_control.py'),
        (BASE/'l3-retrieval-opt-20261111-01/dependencies/qdrant.yaml','qdrant-template.json')]
    provenance=[]
    for source,name in copies:
        shutil.copyfile(source,vendor/name)
        provenance.append(dict(source=str(source),copy=name,sha256=digest((vendor/name).read_bytes())))
    commands={}
    for role,port in [('embedding',48181),('reranker',48182)]:
        receipt=read(CACHE/('service/guard-publication-wait-02/'+role+'-started.json'))
        command=receipt['command'][:];command[command.index('--port')+1]=str(port)
        commands[role]=dict(command=command,executable_sha256=receipt['executable_sha256'])
    save(dest/'VENDOR.json',provenance)
    save(dest/'PLAN.json',dict(version=1,kind='NATIVE_CORRECTNESS_ENGINEERING_NOT_PERFORMANCE',arms=arms,dependencies=commands,
        qdrant=str(BASE/'tools/l3/qdrant/qdrant.exe'),origin_delay_ms=400,
        ports=[48090,48111,48115,48181,48182,48333,48334],
        input_seal_sha256=digest((ROOT/'public/SEAL.json').read_bytes()),
        input_reuse='Same frozen v7/G0 settings only; no change based on the source-probe results. Later feedback-developed candidates need a fresh blind set.',
        isolation='Private model/tenant/revision/collection and one closed synthetic origin replace exposed workload namespaces and four performance Mocks. Every change is listed; full configs retained. Score/margin/TTL/context/options remain frozen.',
        seed_protocol='Separate empty Qdrant directory per arm; 60 sequential origin seeds; strict zero-pending shutdown; restart same collection read_only=true; query MISS learning forbidden.',
        baseline='G0 all new features off; candidate answer_guard on. Same native build; both eviction/memo off.',
        reviewer='Unmodified inherited text-independent cyclic equivalent/different/unknown simulator. No GT, IDs or mappings used for its decision.',
        runtime_pinning='Hash actual dependency executables and GGUFs before any seed request; bind runtime receipt, then verify same hashes for both arms.'))
    print('Prepared native/plan-v1; no service, compilation or requests started.')

if __name__=='__main__':main()
