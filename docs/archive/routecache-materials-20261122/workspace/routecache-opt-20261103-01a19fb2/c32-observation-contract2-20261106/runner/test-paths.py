"""No filesystem mutation: compare all new physical paths to retained success."""
from pathlib import Path
import hashlib,json,sys,importlib.util
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
_spec=importlib.util.spec_from_file_location('_contract2_path_regression',HERE.parent/'paths.py')
paths=importlib.util.module_from_spec(_spec);_spec.loader.exec_module(paths)

def units(value):return len(str(value).encode('utf-16-le'))//2

def check():
    base=paths.EXPERIMENT_ROOT
    evidence=base/'c32-online-epochs-execution-20261106/postrun/startup-failure-evidence.json'
    prior=json.loads(evidence.read_text(encoding='utf-8'))['path_inference']
    oldroot=base/'l32fx/a02/c032/nt/dependencies/qdrant-storage'
    collection='jm_c032_gateway_baf67a7e3c48'
    segment='67bb56a8-d7ba-42c3-9db2-e3892ad1d80b'
    relative={
        'collection':Path('collections')/collection,
        'segment':Path('collections')/collection/'0/segments'/segment,
        'payload_config':Path('collections')/collection/'0/segments'/segment/'payload_storage/config.json',
        'atomic_temp':Path('collections')/collection/'0/segments'/segment/'payload_storage/.atomicwriteXXXXXX/tmpfile.tmp'}
    for index,row in enumerate(prior['legacy_equivalent_longest_paths']):
        relative[f'actual_success_deep_index_{index+1}']=Path(row['old_path']).relative_to(oldroot)
    cases=[]
    for owner in [*(paths.formal_arm(i) for i in range(1,5)),paths.diagnostic_case()]:
        conf=paths.qdrant_config(owner,41004,41005)
        storage=Path(conf['storage']['storage_path']);rows=[]
        for name,tail in relative.items():
            old=oldroot/tail;new=storage/tail
            assert units(new)<=units(old) and units(new)+1<=260,(name,new)
            assert units(new)==units(old)-1,(name,units(new),units(old))
            rows.append({'kind':name,'old_path':str(old),'new_path':str(new),
                'old_characters':len(str(old)),'new_characters':len(str(new)),
                'old_utf16_units':units(old),'new_utf16_units':units(new),'new_including_NUL':units(new)+1})
        assert all(Path(value).parent==paths.stack_base(owner)/'dependencies' for value in paths.qdrant_paths(owner).values())
        cases.append({'owner':str(owner),'qdrant_paths':paths.qdrant_paths(owner),'comparisons':rows})
    assert len(str(paths.formal_arm(1)))==len(str(paths.diagnostic_case()))
    return {'passed':True,'actual_IO_or_services':False,'all_formal_and_diagnostic_paths_same_depth':True,
        'factory_sha256':hashlib.sha256((paths.DELIVERY_ROOT/'paths.py').read_bytes()).hexdigest(),
        'prior_failure_evidence_sha256':hashlib.sha256(evidence.read_bytes()).hexdigest(),
        'basis':'actual successful l32fx deep index paths + source-derived fixed-width atomic temporary suffix; no universal arbitrary Qdrant path bound claimed',
        'cases':cases}

if __name__=='__main__':
    value=check();(HERE/'path-regression.json').write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'passed':True,'owners':len(value['cases']),'checks':sum(len(row['comparisons']) for row in value['cases'])}))
